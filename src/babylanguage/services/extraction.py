"""Running an extraction (text, YouTube, uploaded video or images)."""

import asyncio
import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched
from math import ceil
from pathlib import Path

from sqlalchemy import bindparam, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from babylanguage.db import SessionLocal
from babylanguage.languages import get_language
from babylanguage.models import (
    AccountLemma,
    Extraction,
    ExtractionStatus,
    ExtractionWord,
    Profile,
    ProfileWord,
    SourceType,
    WordStatus,
)
from babylanguage.nlp import media, ocr
from babylanguage.nlp.detection import WrongLanguageError, drop_paragraph_marks, join_sentence_lines
from babylanguage.nlp.pipeline import ExtractionResult, extract_words
from babylanguage.services import dictionary, uploads
from babylanguage.services.lemmas import upsert_lemmas
from babylanguage.services.lexicon import known_words
from babylanguage.services.places import place_names
from babylanguage.services.program import usable_texts, uses_extractions
from babylanguage.services.vocabulary import record_encounters

log = logging.getLogger(__name__)

_IN_PROGRESS = frozenset({ExtractionStatus.PENDING, ExtractionStatus.PROCESSING})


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
        case SourceType.IMAGES:
            path = Path(extraction.temp_path or "")
            if not extraction.temp_path or not path.exists():
                raise media.MediaError("Images introuvables : les envoyer de nouveau")
            return ocr.images_text(uploads.saved_images(path), profile.source_lang)


def _process(
    extraction: Extraction, profile: Profile, places: dict[str, str], lexicon: frozenset[str]
) -> tuple[str, ExtractionResult]:
    text = _source_text(extraction, profile)
    if not text.strip():
        raise media.MediaError("Aucun texte trouvé dans la source")
    # Stored and displayed as analysed: sentences cut by a line break are put back together.
    text = join_sentence_lines(drop_paragraph_marks(text), profile.source_lang)
    return text, extract_words(text, profile.source_lang, profile.target_lang, places, lexicon)


async def run_extraction(extraction_id: int) -> None:
    """Self-contained task (opens its own session): called directly for a text, as a
    background task for a video or images."""
    async with SessionLocal() as db:
        extraction = await db.get(Extraction, extraction_id)
        if extraction is None:
            return
        profile = await db.get_one(Profile, extraction.profile_id)
        extraction.status = ExtractionStatus.PROCESSING
        await db.commit()

        try:
            places = await place_names(db, profile.source_lang)
            lexicon = await known_words(db, profile.source_lang)
            text, result = await asyncio.to_thread(_process, extraction, profile, places, lexicon)
            extraction.source_text = text  # transcript for videos, text read on images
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
        if extraction.temp_path:  # files are never kept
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


class ExtractionInProgress(Exception):
    """An extraction still being processed cannot be deleted (its task would still write)."""


class ExtractionInProgram(Exception):
    """A text read by the training program cannot be deleted until the program is stopped."""


LIBRARY_PAGE_SIZE = 6


@dataclass(frozen=True, slots=True)
class LibraryPage:
    items: Sequence[Extraction]  # latest first
    page: int  # from 1
    pages: int


async def library_page(
    db: AsyncSession,
    profile: Profile,
    source: SourceType | None,
    query: str,
    page: int,
    usable: bool = False,
) -> LibraryPage:
    """Extractions of a profile, optionally of one source or containing `query` (title, text,
    file name). A page out of range gives the closest one. `usable`: only the texts a training
    program can use, with their segments."""
    conditions = [Extraction.profile_id == profile.id]
    if usable:
        conditions += usable_texts(profile)
    if source:
        conditions.append(Extraction.source_type == source)
    if query := query.strip():
        fields = (Extraction.title, Extraction.source_text, Extraction.file_name)
        conditions.append(or_(*(f.icontains(query, autoescape=True) for f in fields)))
    total = await db.scalar(select(func.count()).select_from(Extraction).where(*conditions)) or 0
    pages = max(1, ceil(total / LIBRARY_PAGE_SIZE))
    page = min(max(1, page), pages)
    items = await db.scalars(
        select(Extraction)
        .options(*([] if usable else [defer(Extraction.segments)]))  # large, not displayed
        .where(*conditions)
        .order_by(Extraction.created_at.desc(), Extraction.id.desc())
        .limit(LIBRARY_PAGE_SIZE)
        .offset((page - 1) * LIBRARY_PAGE_SIZE)
    )
    return LibraryPage(items.all(), page, pages)


@dataclass(frozen=True, slots=True)
class LibraryTotals:
    texts: int
    words: int  # distinct


async def library_totals(db: AsyncSession, profile: Profile) -> LibraryTotals:
    """What was successfully extracted in a profile."""
    row = (
        await db.execute(
            select(
                func.count(Extraction.id.distinct()),
                func.count(ExtractionWord.lemma_id.distinct()),
            )
            .outerjoin(ExtractionWord, ExtractionWord.extraction_id == Extraction.id)
            .where(Extraction.profile_id == profile.id, Extraction.status == ExtractionStatus.DONE)
        )
    ).one()
    return LibraryTotals(*row)


async def delete_extractions(db: AsyncSession, profile: Profile, ids: Iterable[int]) -> int:
    """Deletes extractions of `profile` and undoes their effect on words (user's decision):
    their encounters are removed, and a word left without any encounter goes back from
    "seen" to unknown. Words set to "à apprendre", "en cours" or learned keep their status.
    Unknown ids or ids of another profile are ignored. Returns the number deleted."""
    extractions = (
        await db.scalars(
            select(Extraction).where(
                Extraction.profile_id == profile.id, Extraction.id.in_(set(ids))
            )
        )
    ).all()
    if any(e.status in _IN_PROGRESS for e in extractions):
        raise ExtractionInProgress
    if not extractions:
        return 0
    extraction_ids = [e.id for e in extractions]
    if await uses_extractions(db, extraction_ids):
        raise ExtractionInProgram

    counts = (
        (
            await db.execute(
                select(ExtractionWord.lemma_id, func.sum(ExtractionWord.count))
                .where(ExtractionWord.extraction_id.in_(extraction_ids))
                .group_by(ExtractionWord.lemma_id)
            )
        )
        .tuples()
        .all()
    )
    table = AccountLemma.__table__
    for chunk in batched(counts, 2000):
        await db.execute(
            update(table)
            .where(
                table.c.account_id == profile.account_id,
                table.c.lemma_id == bindparam("lid"),
            )
            .values(encounter_count=func.greatest(table.c.encounter_count - bindparam("n"), 0)),
            [{"lid": lid, "n": n} for lid, n in chunk],
        )
        lemma_ids = [lid for lid, _ in chunk]
        await db.execute(
            delete(AccountLemma).where(
                AccountLemma.account_id == profile.account_id,
                AccountLemma.lemma_id.in_(lemma_ids),
                AccountLemma.encounter_count <= 0,
            )
        )
        still_encountered = select(AccountLemma.lemma_id).where(
            AccountLemma.account_id == profile.account_id,
            AccountLemma.lemma_id == ProfileWord.lemma_id,
        )
        await db.execute(
            update(ProfileWord)
            .where(
                ProfileWord.profile_id == profile.id,
                ProfileWord.lemma_id.in_(lemma_ids),
                ProfileWord.status == WordStatus.SEEN,
                ~still_encountered.exists(),
            )
            .values(status=WordStatus.UNKNOWN)
        )

    await db.execute(delete(Extraction).where(Extraction.id.in_(extraction_ids)))
    await db.commit()
    return len(extraction_ids)
