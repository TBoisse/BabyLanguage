"""Exercises of the one-month training program (vocabulary: see `api/learning.py`)."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile, status

from babylanguage.api.schemas import CheckIn, CorrectionOut, ListenOut, PassIn, SpeechOut
from babylanguage.db import SessionDep
from babylanguage.models import Account, Profile, ProgramItem
from babylanguage.nlp.exercises import Correction, correct, masked
from babylanguage.nlp.media import MediaError, transcribe_speech
from babylanguage.security import CurrentAccount
from babylanguage.services import program as programs
from babylanguage.services.common import get_owned_profile, today_for
from babylanguage.training import ExerciseKind

router = APIRouter(prefix="/profiles/{profile_id}/program/items/{item_id}", tags=["program"])

_MAX_SPEECH_BYTES = 10 * 1024 * 1024


async def _owned_item(
    db: SessionDep, account: Account, profile_id: int, item_id: int
) -> tuple[Profile, ProgramItem]:
    profile = await get_owned_profile(db, account, profile_id)
    item = await programs.get_item(db, profile, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Exercice introuvable")
    return profile, item


def _already_done() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "Exercice déjà fait")


async def _correction(
    db: SessionDep, account: Account, item: ProgramItem, number: int, result: Correction
) -> dict:
    """Counts the attempt; the solution is only given once the pass is over."""
    left = await programs.record_attempt(db, item, number, result.correct, today_for(account))
    if left is None:
        raise _already_done()
    pieces = result.pieces
    if left and item.kind == ExerciseKind.LISTENING:
        pieces = masked(pieces)
    elif left and item.kind == ExerciseKind.WRITING:
        pieces = []
    return {"correct": result.correct, "attempts_left": left, "pieces": pieces}


@router.post("/check", response_model=CorrectionOut)
async def check(
    profile_id: int, item_id: int, data: CheckIn, db: SessionDep, account: CurrentAccount
):
    """Corrects a dictation or a filled blank."""
    profile, item = await _owned_item(db, account, profile_id, item_id)
    if item.kind not in (ExerciseKind.LISTENING, ExerciseKind.WRITING):
        raise HTTPException(status.HTTP_409_CONFLICT, "Exercice sans réponse écrite")
    expected = item.sentence[item.gap_start : item.gap_end]  # whole sentence without a gap
    result = await asyncio.to_thread(correct, expected, data.answer, profile.source_lang)
    return await _correction(db, account, item, data.number, result)


@router.post("/speech", response_model=SpeechOut)
async def speech(
    profile_id: int,
    item_id: int,
    file: UploadFile,
    number: Annotated[int, Form(ge=1)],
    db: SessionDep,
    account: CurrentAccount,
):
    """Corrects a sentence read aloud. The recording is never stored. A recording that cannot
    be used (unreadable, silent) is not an attempt."""
    profile, item = await _owned_item(db, account, profile_id, item_id)
    if item.kind != ExerciseKind.SPEAKING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Exercice sans réponse orale")
    data = await file.read(_MAX_SPEECH_BYTES + 1)
    if len(data) > _MAX_SPEECH_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Enregistrement trop long")
    try:
        transcript = await asyncio.to_thread(transcribe_speech, data, profile.source_lang)
    except MediaError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if not transcript:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Aucune parole entendue")
    result = await asyncio.to_thread(correct, item.sentence, transcript, profile.source_lang)
    return {
        **await _correction(db, account, item, number, result),
        "transcript": transcript,
    }


@router.post("/listens", response_model=ListenOut)
async def post_listen(
    profile_id: int, item_id: int, data: PassIn, db: SessionDep, account: CurrentAccount
):
    _, item = await _owned_item(db, account, profile_id, item_id)
    if item.kind != ExerciseKind.LISTENING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Exercice sans écoute")
    left = await programs.record_listen(db, item, data.number)
    if left is None:
        raise _already_done()
    return {"listens_left": left}


@router.post("/passes", status_code=204)
async def post_pass(
    profile_id: int, item_id: int, data: PassIn, db: SessionDep, account: CurrentAccount
):
    """A text was read. Other exercises are recorded by their last answer."""
    _, item = await _owned_item(db, account, profile_id, item_id)
    if item.kind != ExerciseKind.READING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Exercice à corriger")
    if not await programs.record_pass(db, item, data.number, today_for(account)):
        raise _already_done()
    return Response(status_code=204)
