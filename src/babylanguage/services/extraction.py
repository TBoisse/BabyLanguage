"""Running an extraction (text, YouTube, uploaded video)."""

import asyncio
import logging
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.db import SessionLocal
from babylanguage.languages import get_language
from babylanguage.models import Extraction, ExtractionStatus, ExtractionWord, Profile, SourceType
from babylanguage.nlp import media
from babylanguage.nlp.detection import WrongLanguageError
from babylanguage.nlp.pipeline import ExtractionResult, extract_words
from babylanguage.services import dictionary, uploads
from babylanguage.services.lemmas import upsert_lemmas
from babylanguage.services.places import place_names
from babylanguage.services.vocabulary import record_encounters

log = logging.getLogger(__name__)


def _source_text(extraction: Extraction, profile: Profile) -> str:
    match extraction.source_type:
        case SourceType.TEXT:
            return extraction.source_text or ""
        case SourceType.YOUTUBE:
            return media.youtube_text(extraction.source_url or "", profile.source_lang)
        case SourceType.VIDEO:
            path = Path(extraction.temp_path or "")
            if not extraction.temp_path or not path.exists():
                raise media.MediaError("Vidéo introuvable : l'envoyer de nouveau")
            return media.transcribe(path)


def _process(
    extraction: Extraction, profile: Profile, places: dict[str, str]
) -> tuple[str, ExtractionResult]:
    text = _source_text(extraction, profile)
    if not text.strip():
        raise media.MediaError("Aucun texte trouvé dans la source")
    return text, extract_words(text, profile.source_lang, profile.target_lang, places)


async def run_extraction(extraction_id: int) -> None:
    """Self-contained task (opens its own session): called directly for a text, as a
    background task for a video."""
    async with SessionLocal() as db:
        extraction = await db.get(Extraction, extraction_id)
        if extraction is None:
            return
        profile = await db.get_one(Profile, extraction.profile_id)
        extraction.status = ExtractionStatus.PROCESSING
        await db.commit()

        try:
            places = await place_names(db, profile.source_lang)
            text, result = await asyncio.to_thread(_process, extraction, profile, places)
            extraction.source_text = text  # transcript for videos
            await _save_result(db, extraction, profile, result)
        except WrongLanguageError as exc:
            expected = get_language(exc.expected).name
            extraction.error = f"La source n'est pas en {expected.lower()}."
        except media.MediaError as exc:
            extraction.error = str(exc)
        except Exception:
            log.exception("Extraction %s échouée", extraction_id)
            await db.rollback()
            await db.refresh(extraction)
            extraction.error = "Erreur inattendue pendant l'extraction."

        extraction.status = ExtractionStatus.FAILED if extraction.error else ExtractionStatus.DONE
        extraction.finished_at = datetime.now(UTC)
        if extraction.temp_path:  # the video is never kept
            uploads.discard(extraction.temp_path)
            extraction.temp_path = None
        await db.commit()

        if extraction.status == ExtractionStatus.DONE:
            try:  # new words: translate into the profile's target language
                await dictionary.fill_translations(
                    db, profile.source_lang, profile.target_lang, _lemma_ids(extraction)
                )
            except Exception:
                log.exception("Traduction des mots de l'extraction %s échouée", extraction_id)


def _lemma_ids(extraction: Extraction) -> set[int]:
    return {lid for _, lid in extraction.segments or [] if lid is not None}


def compact_segments(result: ExtractionResult, ids: dict[str, int]) -> list[list]:
    """Stored annotated text: [[text, lemma_id | None], …], neutral segments merged."""
    out: list[list] = []
    for segment in result.segments:
        lemma_id = ids.get(segment.lemma) if segment.lemma else None
        if lemma_id is None and out and out[-1][1] is None:
            out[-1][0] += segment.text
        else:
            out.append([segment.text, lemma_id])
    return out


async def _save_result(
    db: AsyncSession, extraction: Extraction, profile: Profile, result: ExtractionResult
) -> None:
    ids = await upsert_lemmas(db, profile.source_lang, result.words.values())
    counts = {ids[lemma]: n for lemma, n in result.counts.items()}
    extraction.segments = compact_segments(result, ids)
    for chunk in batched(counts.items(), 5000):
        await db.execute(
            insert(ExtractionWord).values(
                [{"extraction_id": extraction.id, "lemma_id": lid, "count": n} for lid, n in chunk]
            )
        )
    await record_encounters(db, profile, counts)
    extraction.word_count = len(counts)
