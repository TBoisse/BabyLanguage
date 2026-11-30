"""Agenda: number of words "en cours" to review per day, and a profile summary."""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import AccountLemma, Profile, ProfileWord, WordStatus


@dataclass(frozen=True, slots=True)
class AgendaDay:
    day: date
    due: int


async def agenda(
    db: AsyncSession, profile: Profile, today: date, days: int = 28
) -> list[AgendaDay]:
    """Overdue reviews are counted on today."""
    end = today + timedelta(days=days - 1)
    day_col = func.greatest(ProfileWord.due_on, today)
    rows = await db.execute(
        select(day_col, func.count())
        .where(
            ProfileWord.profile_id == profile.id,
            ProfileWord.status == WordStatus.LEARNING,
            ProfileWord.hidden.is_(False),
            ProfileWord.due_on <= end,
        )
        .group_by(day_col)
    )
    counts = dict(rows.tuples().all())
    return [AgendaDay(d, counts.get(d, 0)) for d in (today + timedelta(i) for i in range(days))]


async def status_counts(db: AsyncSession, profile: Profile) -> dict[WordStatus, int]:
    rows = await db.execute(
        select(ProfileWord.status, func.count())
        .where(ProfileWord.profile_id == profile.id, ProfileWord.hidden.is_(False))
        .group_by(ProfileWord.status)
    )
    counts = {s: 0 for s in WordStatus}
    counts.update(dict(rows.tuples().all()))
    return counts


@dataclass(frozen=True, slots=True)
class AccountSummary:
    profiles: int
    known: int
    learning: int
    encountered: int


async def account_summary(db: AsyncSession, account_id: int) -> AccountSummary:
    profiles = await db.scalar(select(func.count()).where(Profile.account_id == account_id))
    known, learning = (
        await db.execute(
            select(
                func.count().filter(ProfileWord.status == WordStatus.KNOWN),
                func.count().filter(
                    ProfileWord.status.in_((WordStatus.TO_LEARN, WordStatus.LEARNING))
                ),
            )
            .join(Profile, Profile.id == ProfileWord.profile_id)
            .where(Profile.account_id == account_id)
        )
    ).one()
    encountered = await db.scalar(select(func.count()).where(AccountLemma.account_id == account_id))
    return AccountSummary(profiles or 0, known, learning, encountered or 0)
