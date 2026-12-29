"""Daily learning session (Anki style)."""

import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Select, case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage import srs
from babylanguage.models import (
    Profile,
    ProfileWord,
    ReviewLog,
    StudyItem,
    StudyKind,
    StudySession,
    WordStatus,
)


@dataclass(frozen=True, slots=True)
class Progress:
    done: int
    total: int


# Word status drawn for each kind of card. Learned words ("appris") are never drawn.
_STATUS = {StudyKind.REVIEW: WordStatus.LEARNING, StudyKind.NEW: WordStatus.TO_LEARN}


def _quota(profile: Profile, kind: StudyKind) -> int:
    return profile.daily_known if kind == StudyKind.REVIEW else profile.daily_learning


def _eligible(profile: Profile, kind: StudyKind, today: date, session_id: int | None) -> Select:
    """Words that may join today's stack: right status, not hidden, due (reviews of words
    "en cours") and not drawn yet today."""
    stmt = select(ProfileWord.lemma_id).where(
        ProfileWord.profile_id == profile.id,
        ProfileWord.status == _STATUS[kind],
        ProfileWord.hidden.is_(False),
    )
    if kind == StudyKind.REVIEW:
        stmt = stmt.where(ProfileWord.due_on <= today)
    if session_id is not None:
        drawn = select(StudyItem.lemma_id).where(StudyItem.session_id == session_id)
        stmt = stmt.where(ProfileWord.lemma_id.not_in(drawn))
    return stmt


async def _drawn_per_kind(db: AsyncSession, session_id: int | None) -> dict[StudyKind, int]:
    """Cards already drawn today per kind, done or not: they count towards the quotas."""
    counts = dict.fromkeys(StudyKind, 0)
    if session_id is not None:
        rows = await db.execute(
            select(StudyItem.kind, func.count())
            .where(StudyItem.session_id == session_id)
            .group_by(StudyItem.kind)
        )
        counts.update(dict(rows.tuples().all()))
    return counts


async def get_or_create_session(db: AsyncSession, profile: Profile, today: date) -> StudySession:
    """Today's stack, topped up to the quotas with words that became eligible since it was
    last opened (e.g. words just set to "à apprendre"). Already drawn words count towards
    the quotas, so the daily totals never exceed n and m."""
    await db.execute(
        insert(StudySession)
        .values(profile_id=profile.id, day=today)
        .on_conflict_do_nothing(index_elements=["profile_id", "day"])
    )
    # Row lock: two concurrent openings must not draw the same words twice.
    session = await db.scalar(
        select(StudySession)
        .where(StudySession.profile_id == profile.id, StudySession.day == today)
        .with_for_update()
    )
    drawn = await _drawn_per_kind(db, session.id)
    new: list[tuple[int, StudyKind]] = []
    for kind in StudyKind:
        missing = _quota(profile, kind) - drawn[kind]
        if missing > 0:
            # As in Anki: words left in the middle of their learning steps, then the oldest due
            # dates, at random within a day. New words have no due date: drawn uniformly.
            stmt = (
                _eligible(profile, kind, today, session.id)
                .order_by((ProfileWord.steps_left > 0).desc(), ProfileWord.due_on, func.random())
                .limit(missing)
            )
            new += [(lid, kind) for lid in (await db.scalars(stmt)).all()]
    if new:
        random.shuffle(new)
        last = await db.scalar(
            select(func.max(StudyItem.position)).where(StudyItem.session_id == session.id)
        )
        start = -1 if last is None else last
        db.add_all(
            StudyItem(session_id=session.id, lemma_id=lid, kind=kind, position=start + 1 + i)
            for i, (lid, kind) in enumerate(new)
        )
    await db.commit()
    return session


async def preview(db: AsyncSession, profile: Profile, today: date) -> Progress:
    """Today's progress as the stack would be after a top-up, without drawing anything
    (planning page: only the learning page draws the stack)."""
    session_id = await db.scalar(
        select(StudySession.id).where(
            StudySession.profile_id == profile.id, StudySession.day == today
        )
    )
    done, total = 0, 0
    if session_id is not None:
        prog = await progress(db, session_id)
        done, total = prog.done, prog.total
    drawn = await _drawn_per_kind(db, session_id)
    for kind in StudyKind:
        missing = _quota(profile, kind) - drawn[kind]
        if missing > 0:
            eligible = _eligible(profile, kind, today, session_id).subquery()
            total += min(missing, await db.scalar(select(func.count()).select_from(eligible)))
    return Progress(done, total)


async def progress(db: AsyncSession, session_id: int) -> Progress:
    done, total = (
        await db.execute(
            select(func.count().filter(StudyItem.done.is_(True)), func.count()).where(
                StudyItem.session_id == session_id
            )
        )
    ).one()
    return Progress(done, total)


async def current_item(db: AsyncSession, session: StudySession) -> StudyItem | None:
    """Next card, in Anki's order: learning steps that have elapsed, then the rest of the
    stack, then the steps still running (shown early rather than making the user wait)."""
    rank = case(
        (StudyItem.due_at <= datetime.now(UTC), 0),
        (StudyItem.due_at.is_(None), 1),
        else_=2,
    )
    return await db.scalar(
        select(StudyItem)
        .where(StudyItem.session_id == session.id, StudyItem.done.is_(False))
        .order_by(rank, StudyItem.due_at, StudyItem.position)
        .limit(1)
    )


async def _step_due_at(db: AsyncSession, item: StudyItem, delay: timedelta) -> datetime:
    """When to show a card again. Once only running steps are left, cards are shown early: the
    card just answered then goes after the next one, so it is not shown twice in a row."""
    due_at = datetime.now(UTC) + delay
    others = (
        await db.scalars(
            select(StudyItem.due_at).where(
                StudyItem.session_id == item.session_id,
                StudyItem.id != item.id,
                StudyItem.done.is_(False),
            )
        )
    ).all()
    if others and None not in others:
        due_at = max(due_at, min(others) + timedelta(seconds=1))
    return due_at


async def answer(
    db: AsyncSession, profile: Profile, item: StudyItem, rating: srs.Rating, today: date
) -> None:
    pw = await db.get_one(ProfileWord, (profile.id, item.lemma_id))
    before = pw.interval_days
    # Done, unless a learning step follows. A word may also have left the learning cycle
    # since it was drawn (e.g. set to learned).
    item.done = True
    if pw.status in (WordStatus.TO_LEARN, WordStatus.LEARNING):
        if pw.status == WordStatus.TO_LEARN:
            card = srs.NEW_CARD
        else:
            card = srs.Card(pw.interval_days, pw.ease, pw.steps_left)
        days_late = (today - pw.due_on).days if pw.due_on else 0
        card, delay = srs.schedule(card, rating, days_late, random.random())
        # The first review turns "à apprendre" into "en cours", whatever the rating.
        pw.status = WordStatus.LEARNING
        pw.interval_days, pw.ease, pw.steps_left = card.interval, card.ease, card.steps_left
        if delay is None:
            pw.due_on = today + timedelta(days=card.interval)
        else:
            # Due today, so an unfinished stack brings the word back tomorrow.
            pw.due_on = today
            item.done = False
            item.due_at = await _step_due_at(db, item, delay)
    pw.last_reviewed_at = datetime.now(UTC)
    db.add(
        ReviewLog(
            profile_id=profile.id,
            lemma_id=item.lemma_id,
            rating=rating,
            interval_before=before,
            interval_after=pw.interval_days,
        )
    )
    await db.commit()
