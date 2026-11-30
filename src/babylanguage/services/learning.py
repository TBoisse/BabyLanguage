"""Daily learning session (Anki style)."""

import random
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import func, select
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


async def _random_lemmas(
    db: AsyncSession, profile: Profile, status: WordStatus, limit: int, today: date
) -> list[int]:
    """Uniform draw among eligible words."""
    if limit <= 0:
        return []
    stmt = select(ProfileWord.lemma_id).where(
        ProfileWord.profile_id == profile.id,
        ProfileWord.status == status,
        ProfileWord.hidden.is_(False),
    )
    if status == WordStatus.KNOWN:
        stmt = stmt.where(ProfileWord.due_on <= today)
    return list((await db.scalars(stmt.order_by(func.random()).limit(limit))).all())


async def get_or_create_session(db: AsyncSession, profile: Profile, today: date) -> StudySession:
    """Today's stack is drawn only once, the first time it is opened during the day."""
    session = await db.scalar(
        select(StudySession).where(StudySession.profile_id == profile.id, StudySession.day == today)
    )
    if session is not None:
        return session
    session = StudySession(profile_id=profile.id, day=today)
    db.add(session)
    await db.flush()
    known = await _random_lemmas(db, profile, WordStatus.KNOWN, profile.daily_known, today)
    learning = await _random_lemmas(db, profile, WordStatus.LEARNING, profile.daily_learning, today)
    items = [(lid, StudyKind.KNOWN) for lid in known] + [
        (lid, StudyKind.LEARNING) for lid in learning
    ]
    random.shuffle(items)
    db.add_all(
        StudyItem(session_id=session.id, lemma_id=lid, kind=kind, position=i)
        for i, (lid, kind) in enumerate(items)
    )
    await db.commit()
    return session


async def progress(db: AsyncSession, session: StudySession) -> Progress:
    done, total = (
        await db.execute(
            select(func.count().filter(StudyItem.done.is_(True)), func.count()).where(
                StudyItem.session_id == session.id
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
    if pw.status == WordStatus.KNOWN:
        pw.degree = srs.next_degree(before, rating)
    if rating == srs.Rating.AGAIN:
        # Back to the end of today's stack.
        max_position = await db.scalar(
            select(func.max(StudyItem.position)).where(StudyItem.session_id == item.session_id)
        )
        item.position = (max_position or 0) + 1
    else:
        item.done = True
        if pw.status == WordStatus.KNOWN:
            pw.due_on = srs.next_due(today, pw.degree)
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
