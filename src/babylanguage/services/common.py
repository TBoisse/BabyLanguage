from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import Account, Profile


def today_for(account: Account) -> date:
    """The review "day" follows the account's time zone."""
    return datetime.now(ZoneInfo(account.timezone)).date()


async def get_owned_profile(db: AsyncSession, account: Account, profile_id: int) -> Profile:
    profile = await db.get(Profile, profile_id)
    if profile is None or profile.account_id != account.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    return profile
