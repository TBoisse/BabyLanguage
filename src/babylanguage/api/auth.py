from zoneinfo import available_timezones

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import func, select

from babylanguage.api.schemas import AccountOut, LoginIn, RegisterIn, TokenOut
from babylanguage.db import SessionDep
from babylanguage.models import Account, Extraction, Profile
from babylanguage.security import CurrentAccount, create_token, hash_password, verify_password
from babylanguage.services import uploads

router = APIRouter(prefix="/auth", tags=["auth"])


async def register_account(db: SessionDep, data: RegisterIn) -> Account:
    email = data.email.lower()
    if await db.scalar(select(Account.id).where(func.lower(Account.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail")
    tz = data.timezone if data.timezone in available_timezones() else "Europe/Paris"
    account = Account(
        email=email,
        password_hash=hash_password(data.password),
        display_name=data.display_name.strip(),
        timezone=tz,
    )
    db.add(account)
    await db.commit()
    return account


async def authenticate(db: SessionDep, email: str, password: str) -> Account:
    account = await db.scalar(select(Account).where(func.lower(Account.email) == email.lower()))
    if account is None or not verify_password(password, account.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect")
    return account


async def remove_account(db: SessionDep, account: Account) -> None:
    """Deletes the account and everything it holds (cascade)."""
    pending = await db.scalars(
        select(Extraction.temp_path)
        .join(Profile, Profile.id == Extraction.profile_id)
        .where(Profile.account_id == account.id, Extraction.temp_path.is_not(None))
    )
    files = pending.all()
    await db.delete(account)
    await db.commit()
    for path in files:
        uploads.discard(path)


@router.post("/register", response_model=TokenOut, status_code=201)
async def register(data: RegisterIn, db: SessionDep):
    account = await register_account(db, data)
    return TokenOut(access_token=create_token(account.id))


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, db: SessionDep):
    account = await authenticate(db, data.email, data.password)
    return TokenOut(access_token=create_token(account.id))


@router.get("/me", response_model=AccountOut)
async def me(account: CurrentAccount):
    return account


@router.delete("/me", status_code=204)
async def delete_me(db: SessionDep, account: CurrentAccount):
    await remove_account(db, account)
    return Response(status_code=204)
