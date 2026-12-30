"""Agenda (words "en cours" to review per day), calendar of the training done, and summaries."""

from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import Account, AccountLemma, Profile, ProfileWord, TrainingDay, WordStatus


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


CALENDAR_WEEKS = 5  # shown at a time


@dataclass(frozen=True, slots=True)
class CalendarDay:
    day: date
    due: int  # reviews planned; 0 in the past
    streak: int  # days in a row with at least one part of the training finished; 0 = none
    complete: bool  # every part of the training was finished


@dataclass(frozen=True, slots=True)
class Calendar:
    days: list[CalendarDay]  # whole weeks, from a Monday
    back: int  # pages before the one of today
    has_previous: bool
    streak: int  # going on: it is not lost while today can still be done


def streaks(days: list[date]) -> dict[date, int]:
    """Length of the streak reached on each day (`days` sorted, distinct)."""
    result: dict[date, int] = {}
    for day in days:
        result[day] = result.get(day - timedelta(days=1), 0) + 1
    return result


def calendar_start(today: date, back: int) -> date:
    monday = today - timedelta(days=today.weekday())
    return monday - timedelta(weeks=CALENDAR_WEEKS * back)


async def training_days(db: AsyncSession, profile: Profile) -> dict[date, bool]:
    """Days with at least one part of the training finished -> whether all of them were."""
    rows = await db.execute(
        select(TrainingDay.day, TrainingDay.complete)
        .where(TrainingDay.profile_id == profile.id)
        .order_by(TrainingDay.day)
    )
    return dict(rows.tuples().all())


async def calendar(
    db: AsyncSession,
    account: Account,
    profile: Profile,
    today: date,
    back: int = 0,
) -> Calendar:
    """Weeks around today, or `back` pages before; not further than the start of the profile."""
    done = await training_days(db, profile)
    reached = streaks(list(done))
    created = profile.created_at.astimezone(ZoneInfo(account.timezone)).date()
    oldest = min([created, *done])
    while back > 0 and calendar_start(today, back - 1) <= oldest:
        back -= 1
    start = calendar_start(today, back)
    dates = [start + timedelta(days=i) for i in range(7 * CALENDAR_WEEKS)]
    due = {}
    if dates[-1] >= today:
        planned = await agenda(db, profile, today, (dates[-1] - today).days + 1)
        due = {d.day: d.due for d in planned}
    return Calendar(
        days=[CalendarDay(d, due.get(d, 0), reached.get(d, 0), done.get(d, False)) for d in dates],
        back=back,
        has_previous=start > oldest,
        streak=reached.get(today) or reached.get(today - timedelta(days=1), 0),
    )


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
