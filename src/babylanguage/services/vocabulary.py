"""Vocabulary list of a profile and word state changes."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from itertools import batched

from sqlalchemy import Select, and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage import srs
from babylanguage.models import (
    AccountLemma,
    ExtractionWord,
    Lemma,
    Profile,
    ProfileWord,
    Translation,
    WordStatus,
)


class WordAction(StrEnum):
    UNKNOWN = "unknown"
    TO_LEARN = "to_learn"  # "en cours" cannot be set: a word becomes it on its first review
    KNOWN = "known"
    HIDE = "hide"
    SHOW = "show"


@dataclass(frozen=True, slots=True)
class WordRow:
    lemma_id: int
    text: str
    reading: str | None
    translation: str | None
    status: WordStatus
    hidden: bool
    encounters: int
    rank: int | None = None  # frequency rank in the language (1 = most frequent word)
    in_source: int | None = None  # occurrences in the source (extraction result)


def _ranks(language: str):
    """Frequency rank computed over the whole language, before any filter (search, state);
    words missing from the frequency lists (zipf = 0) have no rank."""
    return (
        select(
            Lemma.id.label("lemma_id"),
            func.row_number().over(order_by=(Lemma.zipf.desc(), Lemma.id)).label("rank"),
        )
        .where(Lemma.language_code == language, Lemma.zipf > 0)
        .subquery()
    )


def _rows_query(profile: Profile) -> Select:
    """Query shared by the main list and the extraction results."""
    ranks = _ranks(profile.source_lang)
    return (
        select(
            Lemma.id,
            Lemma.text,
            Lemma.reading,
            Translation.text,
            func.coalesce(ProfileWord.status, WordStatus.UNKNOWN),
            func.coalesce(ProfileWord.hidden, False),
            func.coalesce(AccountLemma.encounter_count, 0),
            ranks.c.rank,
        )
        .where(Lemma.language_code == profile.source_lang)
        .outerjoin(ranks, ranks.c.lemma_id == Lemma.id)
        .outerjoin(
            Translation,
            and_(Translation.lemma_id == Lemma.id, Translation.target_lang == profile.target_lang),
        )
        .outerjoin(
            ProfileWord,
            and_(ProfileWord.lemma_id == Lemma.id, ProfileWord.profile_id == profile.id),
        )
        .outerjoin(
            AccountLemma,
            and_(AccountLemma.lemma_id == Lemma.id, AccountLemma.account_id == profile.account_id),
        )
    )


def _to_row(r, in_source: int | None = None) -> WordRow:
    return WordRow(r[0], r[1], r[2], r[3], WordStatus(r[4]), r[5], r[6], r[7], in_source)


async def list_words(
    db: AsyncSession,
    profile: Profile,
    *,
    status: WordStatus | None = None,
    query: str | None = None,
    include_hidden: bool = True,
    offset: int = 0,
    limit: int = 100,
) -> list[WordRow]:
    """Words of the source language, from most to least frequent."""
    stmt = _rows_query(profile)
    if status == WordStatus.UNKNOWN:
        stmt = stmt.where(
            func.coalesce(ProfileWord.status, WordStatus.UNKNOWN) == WordStatus.UNKNOWN
        )
    elif status is not None:
        stmt = stmt.where(ProfileWord.status == status)
    if not include_hidden:
        stmt = stmt.where(func.coalesce(ProfileWord.hidden, False).is_(False))
    if query:
        pattern = f"{query.strip().lower()}%"
        stmt = stmt.where(Lemma.text.like(pattern) | Translation.text.ilike(pattern))
    stmt = stmt.order_by(Lemma.zipf.desc(), Lemma.id).offset(offset).limit(limit)
    return [_to_row(r) for r in (await db.execute(stmt)).all()]


async def extraction_words(
    db: AsyncSession, profile: Profile, extraction_id: int, *, offset: int = 0, limit: int = 500
) -> list[WordRow]:
    """Words of an extraction: occurrences in the source, then frequency in the language."""
    stmt = (
        _rows_query(profile)
        .add_columns(ExtractionWord.count)
        .join(
            ExtractionWord,
            and_(
                ExtractionWord.lemma_id == Lemma.id, ExtractionWord.extraction_id == extraction_id
            ),
        )
        .order_by(ExtractionWord.count.desc(), Lemma.zipf.desc(), Lemma.id)
        .offset(offset)
        .limit(limit)
    )
    return [_to_row(r, r[8]) for r in (await db.execute(stmt)).all()]


async def get_words(
    db: AsyncSession, profile: Profile, lemma_ids: Iterable[int]
) -> dict[int, WordRow]:
    rows = await db.execute(_rows_query(profile).where(Lemma.id.in_(list(lemma_ids))))
    return {r[0]: _to_row(r) for r in rows}


async def get_word(db: AsyncSession, profile: Profile, lemma_id: int) -> WordRow | None:
    row = (await db.execute(_rows_query(profile).where(Lemma.id == lemma_id))).first()
    return _to_row(row) if row else None


def _reset_learning(pw: ProfileWord) -> None:
    pw.interval_days = 0
    pw.ease = srs.INITIAL_EASE
    pw.steps_left = 0
    pw.due_on = None


async def apply_action(
    db: AsyncSession, profile: Profile, lemma_id: int, action: WordAction
) -> None:
    pw = await db.get(ProfileWord, (profile.id, lemma_id))
    if pw is None:
        pw = ProfileWord(
            profile_id=profile.id,
            lemma_id=lemma_id,
            status=WordStatus.UNKNOWN,
            hidden=False,
        )
        db.add(pw)
    match action:
        case WordAction.HIDE:
            pw.hidden = True
        case WordAction.SHOW:
            pw.hidden = False
        case WordAction.KNOWN:
            if pw.status != WordStatus.KNOWN:
                pw.status = WordStatus.KNOWN
                pw.due_on = None  # learned words leave the review cycle
        case WordAction.TO_LEARN:
            pw.status = WordStatus.TO_LEARN
            _reset_learning(pw)
        case WordAction.UNKNOWN:
            pw.status = WordStatus.UNKNOWN
            _reset_learning(pw)
    await db.commit()


async def record_encounters(db: AsyncSession, profile: Profile, counts: dict[int, int]) -> None:
    """Increments encounters (account) and moves unknown words to "seen" (profile)."""
    for chunk in batched(counts.items(), 2000):
        encounters = insert(AccountLemma).values(
            [
                {"account_id": profile.account_id, "lemma_id": lid, "encounter_count": n}
                for lid, n in chunk
            ]
        )
        await db.execute(
            encounters.on_conflict_do_update(
                index_elements=[AccountLemma.account_id, AccountLemma.lemma_id],
                set_={
                    "encounter_count": AccountLemma.encounter_count
                    + encounters.excluded.encounter_count
                },
            )
        )
        seen = insert(ProfileWord).values(
            [
                {
                    "profile_id": profile.id,
                    "lemma_id": lid,
                    "status": WordStatus.SEEN,
                    "hidden": False,
                }
                for lid, _ in chunk
            ]
        )
        await db.execute(
            seen.on_conflict_do_update(
                index_elements=[ProfileWord.profile_id, ProfileWord.lemma_id],
                set_={"status": WordStatus.SEEN},
                where=ProfileWord.status == WordStatus.UNKNOWN,
            )
        )


COVERAGE_TOP = 1000


@dataclass(frozen=True, slots=True)
class Coverage:
    """States of the most frequent words of the language (top of the vocabulary list)."""

    total: int  # words considered (fewer than COVERAGE_TOP before the seed)
    seen: int
    to_learn: int
    learning: int
    known: int

    def percent(self, count: int) -> str:
        """French format with one decimal: "12,5"."""
        value = 100 * count / self.total if self.total else 0.0
        return f"{value:.1f}".replace(".", ",")


async def coverage(db: AsyncSession, profile: Profile, top: int = COVERAGE_TOP) -> Coverage:
    """Counts by state among the `top` first words by frequency (same order as the ranks of
    the list), hidden words included."""
    first = (
        select(Lemma.id)
        .where(Lemma.language_code == profile.source_lang, Lemma.zipf > 0)
        .order_by(Lemma.zipf.desc(), Lemma.id)
        .limit(top)
        .subquery()
    )
    total = await db.scalar(select(func.count()).select_from(first)) or 0
    rows = await db.execute(
        select(ProfileWord.status, func.count())
        .join(first, first.c.id == ProfileWord.lemma_id)
        .where(ProfileWord.profile_id == profile.id)
        .group_by(ProfileWord.status)
    )
    counts = dict(rows.tuples().all())
    return Coverage(
        total=total,
        seen=counts.get(WordStatus.SEEN, 0),
        to_learn=counts.get(WordStatus.TO_LEARN, 0),
        learning=counts.get(WordStatus.LEARNING, 0),
        known=counts.get(WordStatus.KNOWN, 0),
    )
