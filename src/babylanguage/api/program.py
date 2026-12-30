"""One-month training program and its exercises (vocabulary: see `api/learning.py`)."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile, status

from babylanguage.api.extraction import readings
from babylanguage.api.schemas import (
    CheckIn,
    CorrectionOut,
    ExerciseOut,
    ListenOut,
    PassIn,
    ProgramIn,
    ProgramTextsOut,
    SpeechOut,
    TrainingOut,
)
from babylanguage.config import get_settings
from babylanguage.db import SessionDep
from babylanguage.models import Account, Extraction, Profile, ProgramItem, SourceType
from babylanguage.nlp.exercises import (
    Correction,
    correct,
    correct_order,
    masked,
    outer_punctuation,
    split_tiles,
)
from babylanguage.nlp.media import MediaError, transcribe_speech
from babylanguage.security import CurrentAccount
from babylanguage.services import program as programs
from babylanguage.services.common import get_owned_profile, today_for
from babylanguage.services.extraction import library_page
from babylanguage.training import (
    DURATION_DAYS,
    MAX_ATTEMPTS,
    MAX_LISTENS,
    READING_WORDS,
    TARGETS,
    ExerciseKind,
    Level,
    day_number,
    hint_limit,
)
from babylanguage.variants import LEARN_PARTS, variant

# Parts of the training, in the order they are done.
PART_LABELS = {
    "vocabulary": "Vocabulaire",
    ExerciseKind.READING.value: "Lire",
    ExerciseKind.LISTENING.value: "Écoute",
    ExerciseKind.SPEAKING.value: "Parler",
    ExerciseKind.WRITING.value: "Reconstruire",
}

# Levels of the training program, from the easiest to the hardest.
LEVEL_LABELS = {
    Level.EASY: "Curieux",
    Level.MEDIUM: "Mordu",
    Level.HARD: "Fanatique",
}

router = APIRouter(prefix="/profiles/{profile_id}/program", tags=["program"])

_MAX_SPEECH_BYTES = 10 * 1024 * 1024


async def _training(
    db: SessionDep, account: Account, profile: Profile, with_texts: bool = True
) -> dict:
    today = today_for(account)
    program = await programs.get_program(db, profile)
    state = {
        "program": None,
        "steps": await programs.training_steps(db, profile, today),
        "choosing": programs.needs_program(profile, program),
        "learn_parts": variant(LEARN_PARTS, account.id, get_settings().learn_parts_ab_test),
    }
    if program:
        state["program"] = {
            "level": program.level,
            "level_name": LEVEL_LABELS[program.level],
            "day": day_number(program.started_on, today),
            "duration": DURATION_DAYS,
        }
    if state["choosing"]:
        state["levels"] = [
            {
                "level": level,
                "name": name,
                "texts": TARGETS[level][ExerciseKind.READING].items,
                "per_day": {kind: target.per_day for kind, target in TARGETS[level].items()},
                "reading_words": READING_WORDS[level],
            }
            for level, name in LEVEL_LABELS.items()
        ]
        state["usable"] = await programs.count_usable(db, profile)
        if with_texts:
            state["texts"] = await programs.candidates(db, profile)
    return state


@router.get("", response_model=TrainingOut)
async def get_training(
    profile_id: int, db: SessionDep, account: CurrentAccount, texts: bool = True
):
    """Today's training, or what is needed to start a program. `texts=false`: without the texts
    to choose from, which `/texts` gives page by page."""
    profile = await get_owned_profile(db, account, profile_id)
    return await _training(db, account, profile, texts)


@router.get("/texts", response_model=ProgramTextsOut)
async def get_texts(
    profile_id: int,
    db: SessionDep,
    account: CurrentAccount,
    source: SourceType | None = None,
    q: Annotated[str, Query(max_length=255)] = "",
    page: int = 1,
):
    """Texts to choose from, with the pages, filter and search of the library."""
    profile = await get_owned_profile(db, account, profile_id)
    library = await library_page(db, profile, source, q, page, usable=True)
    items = await programs.as_candidates(profile, library.items)
    return {"items": items, "page": library.page, "pages": library.pages}


@router.post("", response_model=TrainingOut, status_code=201)
async def start_program(profile_id: int, data: ProgramIn, db: SessionDep, account: CurrentAccount):
    profile = await get_owned_profile(db, account, profile_id)
    try:
        await programs.create_program(
            db, profile, data.level, data.extraction_ids, today_for(account)
        )
    except programs.ProgramError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return await _training(db, account, profile)


@router.delete("", status_code=204)
async def stop_program(profile_id: int, db: SessionDep, account: CurrentAccount):
    """The progress of the program is lost."""
    profile = await get_owned_profile(db, account, profile_id)
    await programs.delete_program(db, profile)
    return Response(status_code=204)


@router.get("/exercises/{kind}", response_model=ExerciseOut | None)
async def get_exercise(
    profile_id: int, kind: ExerciseKind, db: SessionDep, account: CurrentAccount
):
    """Next exercise of a part; null when it is finished for today."""
    profile = await get_owned_profile(db, account, profile_id)
    program = await programs.get_program(db, profile)
    if program is None or kind not in programs.enabled_kinds(profile):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucun programme en cours")
    today = (await programs.progress(db, program, today_for(account)))[kind]
    exercise = await programs.next_exercise(db, program, kind) if today.left_today else None
    if exercise is None:
        return None
    item = exercise.item
    result = {
        "item_id": item.id,
        "kind": kind,
        "number": exercise.number,
        "done_today": today.done_today,
        "quota": today.quota,
        "attempts_left": MAX_ATTEMPTS - item.attempts,
        "listens_left": MAX_LISTENS - item.listens,
    }
    if kind == ExerciseKind.READING:
        extraction = await db.get_one(Extraction, item.extraction_id)
        segments = await programs.reading_segments(
            program, exercise, extraction, profile.source_lang
        )
        return result | {
            "extraction_id": extraction.id,
            "title": extraction.display_title,
            "segments": segments,
            "rubies": await readings(profile, segments),
        }
    if kind != ExerciseKind.WRITING:
        return result | {"sentence": item.sentence}
    # The solution is not sent: only the words given, and the others in another order.
    places, words = await programs.writing_words(exercise, profile.source_lang)
    # `parts` and `hints`: apps that only know the former exercise (blanks to fill) show the
    # words above a single field, in which the whole sentence is typed.
    every_word = sorted([*words, *filter(None, places)], key=str.casefold)
    opening, closing = outer_punctuation(item.sentence, profile.source_lang)
    return result | {
        "places": places,
        "words": words,
        "opening": opening,
        "closing": closing,
        "parts": ["", ""],
        "hints": every_word,
    }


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


def _incomplete() -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Réponse incomplète")


async def _correction(
    db: SessionDep,
    account: Account,
    profile: Profile,
    item: ProgramItem,
    number: int,
    result: Correction,
    max_hints: int = 0,
) -> dict:
    """Counts the attempt; the solution is only given once the pass is over."""
    today = today_for(account)
    left = await programs.record_attempt(db, item, number, result.correct, today, max_hints)
    if left is None:
        raise _already_done()
    if left == 0:
        await programs.record_day(db, profile, today)
    pieces = result.pieces
    if left and item.kind == ExerciseKind.LISTENING:
        pieces = masked(pieces)
    elif left and item.kind == ExerciseKind.WRITING:
        pieces = []
    return {"correct": result.correct, "attempts_left": left, "pieces": pieces}


@router.post("/items/{item_id}/check", response_model=CorrectionOut)
async def check(
    profile_id: int, item_id: int, data: CheckIn, db: SessionDep, account: CurrentAccount
):
    """Corrects a dictation or words put in order."""
    profile, item = await _owned_item(db, account, profile_id, item_id)
    if item.kind not in (ExerciseKind.LISTENING, ExerciseKind.WRITING):
        raise HTTPException(status.HTTP_409_CONFLICT, "Exercice sans réponse écrite")
    code = profile.source_lang
    placed: list[bool] = []
    if len(data.answers) == 1:  # typed sentence: dictation, or writing in the former apps
        result = await asyncio.to_thread(correct, item.sentence, data.answers[0], code)
    elif item.kind == ExerciseKind.WRITING:
        try:
            result, placed = await asyncio.to_thread(
                correct_order, item.sentence, data.answers, code
            )
        except ValueError:  # not as many words as in the sentence
            raise _incomplete() from None
    else:
        raise _incomplete()
    max_hints = 0
    if item.kind == ExerciseKind.WRITING:
        max_hints = hint_limit(len(await asyncio.to_thread(split_tiles, item.sentence, code)))
    correction = await _correction(db, account, profile, item, data.number, result, max_hints)
    return {**correction, "placed": placed}


@router.post("/items/{item_id}/speech", response_model=SpeechOut)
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
        **await _correction(db, account, profile, item, number, result),
        "transcript": transcript,
    }


@router.post("/items/{item_id}/listens", response_model=ListenOut)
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


@router.post("/items/{item_id}/passes", status_code=204)
async def post_pass(
    profile_id: int, item_id: int, data: PassIn, db: SessionDep, account: CurrentAccount
):
    """A section of a text was read. Other exercises are recorded by their last answer."""
    profile, item = await _owned_item(db, account, profile_id, item_id)
    if item.kind != ExerciseKind.READING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Exercice à corriger")
    today = today_for(account)
    if not await programs.record_pass(db, item, data.number, today):
        raise _already_done()
    await programs.record_day(db, profile, today)
    return Response(status_code=204)
