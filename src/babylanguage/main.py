import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from babylanguage.api import router as api_router
from babylanguage.config import get_settings
from babylanguage.db import SessionLocal
from babylanguage.languages import LANGUAGES
from babylanguage.models import Extraction, ExtractionStatus, Language, SourceType
from babylanguage.services import uploads
from babylanguage.web.routes import LoginRequired, ProfileRequired
from babylanguage.web.routes import router as web_router

log = logging.getLogger(__name__)


async def sync_languages() -> None:
    """The `languages` table mirrors `languages.LANGUAGES`."""
    async with SessionLocal() as db:
        stmt = insert(Language).values(
            [
                {"code": lang.code, "name": lang.name, "ideographic": lang.ideographic}
                for lang in LANGUAGES.values()
            ]
        )
        await db.execute(
            stmt.on_conflict_do_update(
                index_elements=[Language.code],
                set_={"name": stmt.excluded.name, "ideographic": stmt.excluded.ideographic},
            )
        )
        await db.commit()


async def fail_interrupted_extractions() -> None:
    """Extractions in progress during a restart will not resume (in-memory tasks): mark
    them as failed and delete orphaned temporary videos."""
    async with SessionLocal() as db:
        stale = (
            await db.scalars(
                select(Extraction).where(
                    Extraction.status.in_([ExtractionStatus.PENDING, ExtractionStatus.PROCESSING]),
                    Extraction.source_type != SourceType.TEXT,
                )
            )
        ).all()
        for extraction in stale:
            uploads.discard(extraction.temp_path)
            extraction.temp_path = None
            extraction.status = ExtractionStatus.FAILED
            extraction.error = "Extraction interrompue par un redémarrage du serveur : la relancer."
        await db.commit()
    for path in uploads.upload_dir().iterdir():
        if path.is_file():
            path.unlink(missing_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await sync_languages()
    await fail_interrupted_extractions()
    yield


app = FastAPI(title="BabyLanguage", lifespan=lifespan)
if origins := get_settings().cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(api_router)
app.include_router(web_router)


@app.exception_handler(LoginRequired)
async def _login_required(request: Request, exc: LoginRequired):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(ProfileRequired)
async def _profile_required(request: Request, exc: ProfileRequired):
    return RedirectResponse("/profile", status_code=303)


@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}
