from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from babylanguage.api.schemas import CoverageOut, WordActionIn, WordOut
from babylanguage.db import SessionDep
from babylanguage.models import Lemma, WordStatus
from babylanguage.security import CurrentAccount
from babylanguage.services import vocabulary
from babylanguage.services.common import get_owned_profile

router = APIRouter(tags=["vocabulary"])


@router.get("/profiles/{profile_id}/words", response_model=list[WordOut])
async def list_words(
    profile_id: int,
    db: SessionDep,
    account: CurrentAccount,
    status_: Annotated[WordStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=64)] = None,
    include_hidden: bool = True,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    profile = await get_owned_profile(db, account, profile_id)
    return await vocabulary.list_words(
        db,
        profile,
        status=status_,
        query=q,
        include_hidden=include_hidden,
        offset=offset,
        limit=limit,
    )


@router.get("/profiles/{profile_id}/coverage", response_model=CoverageOut)
async def get_coverage(profile_id: int, db: SessionDep, account: CurrentAccount):
    """States of the 1000 most frequent words (top of the vocabulary)."""
    profile = await get_owned_profile(db, account, profile_id)
    return await vocabulary.coverage(db, profile)


@router.patch("/profiles/{profile_id}/words/{lemma_id}", response_model=WordOut)
async def word_action(
    profile_id: int, lemma_id: int, data: WordActionIn, db: SessionDep, account: CurrentAccount
):
    profile = await get_owned_profile(db, account, profile_id)
    lemma = await db.get(Lemma, lemma_id)
    if lemma is None or lemma.language_code != profile.source_lang:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mot introuvable")
    await vocabulary.apply_action(db, profile, lemma_id, data.action)
    return await vocabulary.get_word(db, profile, lemma_id)
