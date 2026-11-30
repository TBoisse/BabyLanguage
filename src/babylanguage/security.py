from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from pwdlib import PasswordHash

from babylanguage.config import get_settings
from babylanguage.db import SessionDep
from babylanguage.models import Account

COOKIE_NAME = "access_token"
_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _hasher.verify(password, password_hash)


def create_token(account_id: int) -> str:
    settings = get_settings()
    payload = {
        "sub": str(account_id),
        "exp": datetime.now(UTC) + timedelta(days=settings.token_ttl_days),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _token_from_request(request: Request) -> str | None:
    """Bearer for the mobile app, cookie for the website."""
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:]
    return request.cookies.get(COOKIE_NAME)


async def get_optional_account(request: Request, session: SessionDep) -> Account | None:
    token = _token_from_request(request)
    account_id = decode_token(token) if token else None
    if account_id is None:
        return None
    return await session.get(Account, account_id)


async def get_current_account(
    account: Annotated[Account | None, Depends(get_optional_account)],
) -> Account:
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Non authentifié")
    return account


CurrentAccount = Annotated[Account, Depends(get_current_account)]
OptionalAccount = Annotated[Account | None, Depends(get_optional_account)]
