"""HTML pages (Jinja2). Interactive actions go through the JSON API (auth cookie)."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select

from babylanguage.api import extraction as extraction_api
from babylanguage.api.auth import authenticate, register_account
from babylanguage.api.learning import study_preview
from babylanguage.api.profiles import create_profile
from babylanguage.api.schemas import ProfileIn, RegisterIn
from babylanguage.config import get_settings
from babylanguage.db import SessionDep
from babylanguage.languages import LANGUAGES
from babylanguage.models import Account, Extraction, Profile, WordStatus
from babylanguage.security import COOKIE_NAME, OptionalAccount, create_token
from babylanguage.services import planning, vocabulary
from babylanguage.services import program as programs
from babylanguage.services.common import get_owned_profile, today_for
from babylanguage.training import (
    DURATION_DAYS,
    MAX_ATTEMPTS,
    MAX_LISTENS,
    TARGETS,
    ExerciseKind,
    Level,
    day_number,
)

PROFILE_COOKIE = "profile_id"
templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
templates.env.globals["LANGUAGES"] = LANGUAGES

# Parts of the training, in the order they are done.
PART_LABELS = {
    "vocabulary": "Vocabulaire",
    ExerciseKind.READING.value: "Lecture",
    ExerciseKind.LISTENING.value: "Compréhension orale",
    ExerciseKind.SPEAKING.value: "Expression orale",
    ExerciseKind.WRITING.value: "Expression écrite",
}
templates.env.globals["PART_LABELS"] = PART_LABELS

# Levels of the training program, from the easiest to the hardest.
LEVEL_LABELS = {
    Level.EASY: "Curieux",
    Level.MEDIUM: "Mordu",
    Level.HARD: "Fanatique",
}
templates.env.globals["LEVEL_LABELS"] = LEVEL_LABELS

router = APIRouter(include_in_schema=False)


class LoginRequired(Exception):
    pass


class ProfileRequired(Exception):
    pass


async def require_account(account: OptionalAccount) -> Account:
    if account is None:
        raise LoginRequired
    return account


WebAccount = Annotated[Account, Depends(require_account)]


async def current_profile(request: Request, db: SessionDep, account: WebAccount) -> Profile:
    profiles = (
        await db.scalars(
            select(Profile).where(Profile.account_id == account.id).order_by(Profile.id)
        )
    ).all()
    if not profiles:
        raise ProfileRequired
    wanted = request.cookies.get(PROFILE_COOKIE, "")
    return next((p for p in profiles if str(p.id) == wanted), profiles[0])


WebProfile = Annotated[Profile, Depends(current_profile)]


def render(request: Request, name: str, status_code: int = 200, **context) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def _login_response(account_id: int) -> RedirectResponse:
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        create_token(account_id),
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        max_age=get_settings().token_ttl_days * 86400,
    )
    return response


# --- Authentication -----------------------------------------------------------------------


@router.get("/login")
async def login_page(request: Request, account: OptionalAccount):
    if account:
        return RedirectResponse("/", status_code=303)
    return render(request, "auth.html", mode="login")


@router.post("/login")
async def login_submit(
    request: Request,
    db: SessionDep,
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
):
    try:
        account = await authenticate(db, email, password)
    except HTTPException as exc:
        return render(request, "auth.html", 401, mode="login", error=exc.detail, email=email)
    return _login_response(account.id)


@router.get("/register")
async def register_page(request: Request):
    return render(request, "auth.html", mode="register")


@router.post("/register")
async def register_submit(
    request: Request,
    db: SessionDep,
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    display_name: Annotated[str, Form()],
    timezone: Annotated[str, Form()] = "Europe/Paris",
):
    try:
        data = RegisterIn(
            email=email, password=password, display_name=display_name, timezone=timezone
        )
        account = await register_account(db, data)
    except ValidationError:
        error = "E-mail invalide ou mot de passe trop court (8 caractères minimum)."
        return render(request, "auth.html", 422, mode="register", error=error, email=email)
    except HTTPException as exc:
        return render(request, "auth.html", exc.status_code, mode="register", error=exc.detail)
    return _login_response(account.id)


@router.post("/logout")
async def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE_NAME)
    return response


# --- Planning (home) ---------------------------------------------------------------------


@router.get("/")
async def planning_page(request: Request, db: SessionDep, account: WebAccount, profile: WebProfile):
    today = today_for(account)
    return render(
        request,
        "planning.html",
        nav="planning",
        account=account,
        profile=profile,
        summary=await planning.account_summary(db, account.id),
        counts=await planning.status_counts(db, profile),
        steps=await training_steps(db, profile, today),
        agenda=await planning.agenda(db, profile, today, 28),
        today=today,
    )


# --- Vocabulary --------------------------------------------------------------------------


def _status_filter(value: str | None) -> WordStatus | None:
    return WordStatus(value) if value in {s.value for s in WordStatus} else None


@router.get("/vocabulary")
async def vocabulary_page(
    request: Request,
    db: SessionDep,
    profile: WebProfile,
    status: str | None = None,
    q: str | None = None,
):
    words = await vocabulary.list_words(db, profile, status=_status_filter(status), query=q)
    return render(
        request,
        "vocabulary.html",
        nav="vocabulary",
        profile=profile,
        coverage=await vocabulary.coverage(db, profile),
        words=words,
        status=status or "",
        q=q or "",
        page_size=100,
    )


@router.get("/partials/words")
async def word_rows_partial(
    request: Request,
    db: SessionDep,
    profile: WebProfile,
    offset: int = 0,
    status: str | None = None,
    q: str | None = None,
):
    words = await vocabulary.list_words(
        db, profile, status=_status_filter(status), query=q, offset=max(0, offset)
    )
    return render(request, "partials/word_rows.html", words=words)


# --- Extraction --------------------------------------------------------------------------


@router.get("/extract")
async def extract_page(request: Request, db: SessionDep, profile: WebProfile, error: str = ""):
    history = (
        await db.scalars(
            select(Extraction)
            .where(Extraction.profile_id == profile.id)
            .order_by(Extraction.created_at.desc())
            .limit(20)
        )
    ).all()
    return render(
        request,
        "extract.html",
        nav="extract",
        profile=profile,
        history=history,
        max_images=extraction_api.MAX_IMAGES,
        error=error,
    )


@router.post("/extract/text")
async def extract_text(
    db: SessionDep,
    profile: WebProfile,
    text: Annotated[str, Form()],
    title: Annotated[str, Form()] = "",
):
    if not text.strip():
        return RedirectResponse("/extract", status_code=303)
    extraction = await extraction_api.create_text_extraction(db, profile, text[:500_000], title)
    return RedirectResponse(f"/extract/{extraction.id}", status_code=303)


@router.post("/extract/youtube")
async def extract_youtube(
    db: SessionDep,
    profile: WebProfile,
    background: BackgroundTasks,
    url: Annotated[str, Form()],
    title: Annotated[str, Form()] = "",
):
    try:
        extraction = await extraction_api.create_youtube_extraction(
            db, profile, url, background, title
        )
    except HTTPException as exc:
        return RedirectResponse(f"/extract?error={exc.detail}", status_code=303)
    return RedirectResponse(f"/extract/{extraction.id}", status_code=303)


@router.post("/extract/video")
async def extract_video(
    db: SessionDep,
    profile: WebProfile,
    background: BackgroundTasks,
    file: UploadFile,
    title: Annotated[str, Form()] = "",
):
    try:
        extraction = await extraction_api.create_video_extraction(
            db, profile, file, background, title
        )
    except HTTPException as exc:
        return RedirectResponse(f"/extract?error={exc.detail}", status_code=303)
    return RedirectResponse(f"/extract/{extraction.id}", status_code=303)


@router.post("/extract/images")
async def extract_images(
    db: SessionDep,
    profile: WebProfile,
    background: BackgroundTasks,
    files: list[UploadFile],
    title: Annotated[str, Form()] = "",
):
    try:
        extraction = await extraction_api.create_images_extraction(
            db, profile, files, background, title
        )
    except HTTPException as exc:
        return RedirectResponse(f"/extract?error={exc.detail}", status_code=303)
    return RedirectResponse(f"/extract/{extraction.id}", status_code=303)


@router.post("/extract/delete")
async def extract_delete(
    db: SessionDep,
    profile: WebProfile,
    ids: Annotated[list[int], Form()] = [],  # noqa: B006
):
    try:
        await extraction_api.remove_extractions(db, profile, ids)
    except HTTPException as exc:
        return RedirectResponse(f"/extract?error={exc.detail}", status_code=303)
    return RedirectResponse("/extract", status_code=303)


@router.get("/extract/{extraction_id}")
async def extraction_page(
    request: Request, db: SessionDep, account: WebAccount, extraction_id: int
):
    profile, extraction = await extraction_api.get_owned_extraction(db, account, extraction_id)
    detail = await extraction_api.extraction_detail(db, profile, extraction)
    return render(
        request,
        "extraction.html",
        nav="extract",
        profile=profile,
        extraction=extraction,
        words=detail["words"],
        segments=detail["segments"],
        by_id={w.lemma_id: w for w in detail["words"]},
    )


# --- Learning ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Step:
    """Part of today's training."""

    key: str  # "vocabulary" or an `ExerciseKind`, also the page: /learn/<key>
    done: int
    total: int
    overall: programs.KindProgress | None = None  # over the whole program

    @property
    def left(self) -> int:
        return max(0, self.total - self.done)


async def training_steps(db: SessionDep, profile: Profile, today: date) -> list[Step]:
    """Today's training, in order: parts switched on in the profile."""
    program = await programs.get_program(db, profile)
    if programs.needs_program(profile, program):
        return []
    steps = []
    if profile.train_vocabulary:
        study = await study_preview(db, profile, today)
        steps.append(Step("vocabulary", study["done"], study["total"]))
    if program:
        progress = await programs.progress(db, program, today)
        for kind in programs.enabled_kinds(profile):
            p = progress[kind]
            steps.append(Step(kind.value, min(p.done_today, p.quota), p.quota, p))
    return steps


@router.get("/learn")
async def learn_page(
    request: Request,
    db: SessionDep,
    account: WebAccount,
    profile: WebProfile,
    error: str = "",
    level: Level = Level.EASY,
):
    today = today_for(account)
    program = await programs.get_program(db, profile)
    choosing = programs.needs_program(profile, program)
    return render(
        request,
        "learn.html",
        nav="learn",
        profile=profile,
        program=program,
        day=day_number(program.started_on, today) if program else None,
        duration=DURATION_DAYS,
        steps=await training_steps(db, profile, today),
        choosing=choosing,
        texts=await programs.candidates(db, profile) if choosing else [],
        targets=TARGETS,
        level=level,
        error=error,
    )


@router.post("/learn/program")
async def program_start(
    db: SessionDep,
    account: WebAccount,
    profile: WebProfile,
    level: Annotated[Level, Form()],
    ids: Annotated[list[int], Form()] = [],  # noqa: B006
):
    try:
        await programs.create_program(db, profile, level, ids, today_for(account))
    except programs.ProgramError as exc:
        return RedirectResponse(f"/learn?level={level}&error={exc}", status_code=303)
    return RedirectResponse("/learn", status_code=303)


@router.post("/learn/program/delete")
async def program_stop(db: SessionDep, profile: WebProfile):
    await programs.delete_program(db, profile)
    return RedirectResponse("/learn", status_code=303)


@router.get("/learn/next")
async def learn_next(db: SessionDep, account: WebAccount, profile: WebProfile):
    """First unfinished part of today's training, or the summary once everything is done."""
    steps = await training_steps(db, profile, today_for(account))
    step = next((s for s in steps if s.left), None)
    return RedirectResponse(f"/learn/{step.key}" if step else "/learn", status_code=303)


@router.get("/learn/vocabulary")
async def study_page(request: Request, db: SessionDep, profile: WebProfile):
    if programs.needs_program(profile, await programs.get_program(db, profile)):
        return RedirectResponse("/learn", status_code=303)
    return render(request, "study.html", nav="learn", profile=profile)


@router.get("/learn/{kind}")
async def exercise_page(
    request: Request, db: SessionDep, account: WebAccount, profile: WebProfile, kind: ExerciseKind
):
    program = await programs.get_program(db, profile)
    if program is None or kind not in programs.enabled_kinds(profile):
        return RedirectResponse("/learn", status_code=303)
    today = (await programs.progress(db, program, today_for(account)))[kind]
    exercise = await programs.next_exercise(db, program, kind) if today.left_today else None
    if exercise is None:  # part finished for today: go on with the others
        return RedirectResponse("/learn/next", status_code=303)
    item = exercise.item
    context = {}
    if kind == ExerciseKind.READING:
        extraction = await db.get_one(Extraction, item.extraction_id)
        detail = await extraction_api.extraction_detail(db, profile, extraction)
        context = {
            "title": extraction.display_title,
            "segments": detail["segments"] or [],
            "by_id": {w.lemma_id: w for w in detail["words"]},
        }
    elif kind == ExerciseKind.WRITING:
        blanks = await programs.get_blanks(db, item)
        words = await vocabulary.get_words(db, profile, [b.lemma_id for b in blanks if b.lemma_id])
        translations = [w.translation if (w := words.get(b.lemma_id)) else None for b in blanks]
        context = {"blanks": blanks, "translations": translations}
    return render(
        request,
        "exercise.html",
        nav="learn",
        profile=profile,
        kind=kind.value,
        item=item,
        number=exercise.number,
        attempts_left=MAX_ATTEMPTS - item.attempts,
        listens_left=MAX_LISTENS - item.listens,
        today=today,
        **context,
    )


# --- Profile -----------------------------------------------------------------------------


@router.get("/profile")
async def profile_page(request: Request, db: SessionDep, account: WebAccount, error: str = ""):
    profiles = (
        await db.scalars(
            select(Profile).where(Profile.account_id == account.id).order_by(Profile.id)
        )
    ).all()
    wanted = request.cookies.get(PROFILE_COOKIE, "")
    active = next((p for p in profiles if str(p.id) == wanted), profiles[0] if profiles else None)
    return render(
        request,
        "profile.html",
        nav="profile",
        account=account,
        profiles=profiles,
        profile=active,
        error=error,
    )


@router.post("/profile/new")
async def profile_new(
    db: SessionDep,
    account: WebAccount,
    source_lang: Annotated[str, Form()],
    target_lang: Annotated[str, Form()],
):
    try:
        profile = await create_profile(
            db, account, ProfileIn(source_lang=source_lang, target_lang=target_lang)
        )
    except HTTPException as exc:
        return RedirectResponse(f"/profile?error={exc.detail}", status_code=303)
    response = RedirectResponse("/profile", status_code=303)
    response.set_cookie(PROFILE_COOKIE, str(profile.id), samesite="lax", max_age=365 * 86400)
    return response


@router.post("/profile/{profile_id}/select")
async def profile_select(db: SessionDep, account: WebAccount, profile_id: int):
    profile = await get_owned_profile(db, account, profile_id)
    response = RedirectResponse("/profile", status_code=303)  # stay on the Profile tab
    response.set_cookie(PROFILE_COOKIE, str(profile.id), samesite="lax", max_age=365 * 86400)
    return response


@router.post("/profile/{profile_id}/settings")
async def profile_settings(
    db: SessionDep,
    account: WebAccount,
    profile_id: int,
    daily_known: Annotated[int, Form(ge=0, le=1000)],
    daily_learning: Annotated[int, Form(ge=0, le=1000)],
    train: Annotated[list[str], Form()] = [],  # noqa: B006  (checked parts)
):
    profile = await get_owned_profile(db, account, profile_id)
    for part in PART_LABELS:
        setattr(profile, f"train_{part}", part in train)
    profile.daily_known = daily_known
    profile.daily_learning = daily_learning
    await db.commit()
    return RedirectResponse("/profile", status_code=303)


@router.post("/profile/{profile_id}/delete")
async def profile_delete(db: SessionDep, account: WebAccount, profile_id: int):
    profile = await get_owned_profile(db, account, profile_id)
    await db.delete(profile)
    await db.commit()
    return RedirectResponse("/profile", status_code=303)
