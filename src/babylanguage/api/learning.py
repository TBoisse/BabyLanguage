from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from babylanguage import srs
from babylanguage.api.schemas import AnswerIn, CalendarOut, PlanningOut, StudyOut
from babylanguage.db import SessionDep
from babylanguage.models import Profile, StudyItem
from babylanguage.security import CurrentAccount
from babylanguage.services import learning, planning, vocabulary
from babylanguage.services import program as programs
from babylanguage.services.common import get_owned_profile, today_for

router = APIRouter(tags=["learning"])


async def study_state(db: SessionDep, profile: Profile, today) -> dict:
    session = await learning.get_or_create_session(db, profile, today)
    prog = await learning.progress(db, session.id)
    item = await learning.current_item(db, session)
    card = None
    if item is not None:
        word = await vocabulary.get_word(db, profile, item.lemma_id)
        card = {"item_id": item.id, "word": word, "kind": item.kind}
    return {"day": today, "done": prog.done, "total": prog.total, "card": card}


async def study_preview(db: SessionDep, profile: Profile, today) -> dict:
    """Today's progress without drawing the stack (only the learning screen draws it)."""
    prog = await learning.preview(db, profile, today)
    return {"day": today, "done": prog.done, "total": prog.total, "card": None}


@router.get("/profiles/{profile_id}/study", response_model=StudyOut)
async def get_study(profile_id: int, db: SessionDep, account: CurrentAccount):
    profile = await get_owned_profile(db, account, profile_id)
    return await study_state(db, profile, today_for(account))


@router.post("/profiles/{profile_id}/study/items/{item_id}", response_model=StudyOut)
async def answer(
    profile_id: int, item_id: int, data: AnswerIn, db: SessionDep, account: CurrentAccount
):
    profile = await get_owned_profile(db, account, profile_id)
    today = today_for(account)
    session = await learning.get_or_create_session(db, profile, today)
    item = await db.get(StudyItem, item_id)
    if item is None or item.session_id != session.id or item.done:
        raise HTTPException(status.HTTP_409_CONFLICT, "Carte déjà traitée ou périmée")
    await learning.answer(db, profile, item, srs.Rating(data.rating), today)
    if item.done:
        await programs.record_day(db, profile, today)
    return await study_state(db, profile, today)


@router.get("/profiles/{profile_id}/planning", response_model=PlanningOut)
async def get_planning(
    profile_id: int,
    db: SessionDep,
    account: CurrentAccount,
    days: Annotated[int, Query(ge=1, le=90)] = 28,
):
    profile = await get_owned_profile(db, account, profile_id)
    today = today_for(account)
    return {
        "today": await study_preview(db, profile, today),
        "training": await programs.training_steps(db, profile, today),
        "counts": await planning.status_counts(db, profile),
        "agenda": await planning.agenda(db, profile, today, days),
        "summary": await planning.account_summary(db, account.id),
    }


@router.get("/profiles/{profile_id}/calendar", response_model=CalendarOut)
async def get_calendar(
    profile_id: int,
    db: SessionDep,
    account: CurrentAccount,
    back: Annotated[int, Query(ge=0, le=10_000)] = 0,
):
    """Weeks of the planning of the website: reviews to come, days trained and streaks."""
    profile = await get_owned_profile(db, account, profile_id)
    today = today_for(account)
    calendar = await planning.calendar(db, account, profile, today, back)
    return {
        "today": today,
        "days": calendar.days,
        "back": calendar.back,
        "has_previous": calendar.has_previous,
        "streak": calendar.streak,
    }
