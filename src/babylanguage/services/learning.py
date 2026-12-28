"""Daily learning session (Anki style)."""

import random
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import Select, func, select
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
            stmt = (
                _eligible(profile, kind, today, session.id).order_by(func.random()).limit(missing)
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
    return await db.scalar(
        select(StudyItem)
        .where(StudyItem.session_id == session.id, StudyItem.done.is_(False))
        .order_by(StudyItem.position)
        .limit(1)
    )


async def answer(
    db: AsyncSession, profile: Profile, item: StudyItem, rating: srs.Rating, today: date
) -> None:
    pw = await db.get_one(ProfileWord, (profile.id, item.lemma_id))
    before = pw.degree
    studied = pw.status in (WordStatus.TO_LEARN, WordStatus.LEARNING)
    if studied:
        # The first review turns "à apprendre" into "en cours", whatever the rating.
        pw.status = WordStatus.LEARNING
        pw.degree = srs.next_degree(before, rating)
        # Encore: due today, so an unfinished stack brings the word back tomorrow.
        pw.due_on = today if rating == srs.Rating.AGAIN else srs.next_due(today, pw.degree)
    if studied and rating == srs.Rating.AGAIN:
        # Back to the end of today's stack.
        max_position = await db.scalar(
            select(func.max(StudyItem.position)).where(StudyItem.session_id == item.session_id)
        )
        item.position = (max_position or 0) + 1
    else:
        # Done (or the word left the learning cycle since it was drawn, e.g. set to learned).
        item.done = True
    pw.last_reviewed_at = datetime.now(UTC)
    db.add(
        ReviewLog(
            profile_id=profile.id,
            lemma_id=item.lemma_id,
            rating=rating,
            degree_before=before,
            degree_after=pw.degree,
        )
    )
    await db.commit()
