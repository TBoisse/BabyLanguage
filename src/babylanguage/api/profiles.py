from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from babylanguage.api.schemas import LanguageOut, ProfileIn, ProfileOut, ProfileUpdate
from babylanguage.db import SessionDep
from babylanguage.languages import LANGUAGES
from babylanguage.models import Account, Language, Profile, WordStatus
from babylanguage.security import CurrentAccount
from babylanguage.services import planning
from babylanguage.services.common import get_owned_profile

router = APIRouter(tags=["profiles"])


@router.get("/languages", response_model=list[LanguageOut])
async def languages(db: SessionDep):
    return (await db.scalars(select(Language).order_by(Language.name))).all()


async def create_profile(db: SessionDep, account: Account, data: ProfileIn) -> Profile:
    if data.source_lang not in LANGUAGES or data.target_lang not in LANGUAGES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Langue non supportée")
    if data.source_lang == data.target_lang:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Les deux langues doivent être différentes"
        )
    profile = Profile(account_id=account.id, **data.model_dump())
    db.add(profile)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette session existe déjà") from None
    return profile


@router.get("/profiles", response_model=list[ProfileOut])
async def list_profiles(db: SessionDep, account: CurrentAccount):
    stmt = select(Profile).where(Profile.account_id == account.id).order_by(Profile.id)
    return (await db.scalars(stmt)).all()


@router.get("/profiles/counts", response_model=dict[int, dict[WordStatus, int]])
async def profile_counts(db: SessionDep, account: CurrentAccount):
    """Words of each profile by status (hidden ones excluded)."""
    profiles = await list_profiles(db, account)
    return {p.id: await planning.status_counts(db, p) for p in profiles}


@router.post("/profiles", response_model=ProfileOut, status_code=201)
async def post_profile(data: ProfileIn, db: SessionDep, account: CurrentAccount):
    return await create_profile(db, account, data)


@router.patch("/profiles/{profile_id}", response_model=ProfileOut)
async def update_profile(
    profile_id: int, data: ProfileUpdate, db: SessionDep, account: CurrentAccount
):
    profile = await get_owned_profile(db, account, profile_id)
    for key, value in data.model_dump(exclude_none=True).items():
        setattr(profile, key, value)
    await db.commit()
    return profile


@router.delete("/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: int, db: SessionDep, account: CurrentAccount):
    profile = await get_owned_profile(db, account, profile_id)
    await db.delete(profile)
    await db.commit()
    return Response(status_code=204)
