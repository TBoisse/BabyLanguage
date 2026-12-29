"""Re-lemmatisation of existing data after the segmentation rules changed.

Lemmas the current rules no longer produce are run through the corrections again
(`relemma`): a wrong lemma is merged into the right one ("buen" -> bueno, "hacer él" ->
hacer), a lemma that is not a vocabulary word any more is deleted ("través"). Everything
pointing to a lemma follows the merge: encounters, word states, extraction words and the
annotated text of extractions, today's study items, review history, blanks of the training
program.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import batched

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import (
    AccountLemma,
    Extraction,
    ExtractionWord,
    Lemma,
    ProfileWord,
    ProgramBlank,
    ReviewLog,
    StudyItem,
    Translation,
    WordStatus,
)
from babylanguage.nlp import spanish
from babylanguage.nlp.lexicon import Lexicon
from babylanguage.nlp.pipeline import get_nlp, zipf
from babylanguage.nlp.rules import RuleContext, Word, apply_rules
from babylanguage.services.lemmas import upsert_lemmas

# Kept when two states of the same word must become one: the most advanced.
_STATUS_RANK = {
    WordStatus.UNKNOWN: 0,
    WordStatus.SEEN: 1,
    WordStatus.TO_LEARN: 2,
    WordStatus.LEARNING: 3,
    WordStatus.KNOWN: 4,
}


def relemma(lemma: str, pos: str, code: str, lexicon: Lexicon | None = None) -> str | None:
    """Lemma `lemma` would get from the current rules, None when it is not a vocabulary word
    any more. The stored lemma is analysed like an isolated form (no context)."""
    fixed: str | None = lemma
    if code == "es":
        nlp = get_nlp(code)
        fixed = spanish.corrected_lemma(
            lemma, lemma, pos, nlp, lambda w: zipf(w, code), isolated=True, lexicon=lexicon
        )
    if fixed is None:
        return None
    word = apply_rules(Word(text=lemma, lemma=fixed, pos=pos), RuleContext(code, ""))
    return word.lemma if word else None


@dataclass
class Plan:
    merges: dict[int, str] = field(default_factory=dict)  # lemma id -> right lemma text
    deletions: set[int] = field(default_factory=set)  # not a vocabulary word any more
    stale: set[int] = field(default_factory=set)  # wrong lemma used by nothing: deleted
    labels: dict[int, str] = field(default_factory=dict)  # lemma id -> text (reports)


async def _referenced(db: AsyncSession, ids: Iterable[int]) -> set[int]:
    ids = list(ids)
    used: set[int] = set()
    for model in (AccountLemma, ProfileWord, ExtractionWord, StudyItem, ReviewLog, ProgramBlank):
        for chunk in batched(ids, 5000):
            used |= set(await db.scalars(select(model.lemma_id).where(model.lemma_id.in_(chunk))))
    return used


async def plan(
    db: AsyncSession, code: str, produced: set[str], lexicon: Lexicon | None = None
) -> Plan:
    """Lemmas of `code` that the current rules (seed result `produced`) do not give. Unused
    ones are deleted: leftovers of older rules (dio, from dios), recreated by the current
    rules if they are met again. Used ones are corrected (merged or deleted) or kept (a rare
    word met in an extraction, outside the frequency list)."""
    rows = (
        await db.execute(
            select(Lemma.id, Lemma.text, Lemma.pos).where(
                Lemma.language_code == code,
                Lemma.pos != "PROPN",  # places: gazetteer
            )
        )
    ).tuples()
    candidates = {lid: (t, pos) for lid, t, pos in rows if t not in produced}
    used = await _referenced(db, candidates)
    result = Plan(labels={lid: t for lid, (t, _) in candidates.items()})
    for lemma_id, (lemma_text, pos) in candidates.items():
        if lemma_id not in used:
            result.stale.add(lemma_id)
            continue
        target = relemma(lemma_text, pos, code, lexicon)
        if target is None:
            result.deletions.add(lemma_id)
        elif target != lemma_text:
            result.merges[lemma_id] = target
    return result


async def _merge_counts(db: AsyncSession, table: str, key: str, old: int, new: int, col: str):
    """Moves rows (key, lemma_id) of `old` onto `new`, adding `col` when both exist."""
    await db.execute(
        text(
            f"INSERT INTO {table} ({key}, lemma_id, {col}) "  # noqa: S608 (fixed names)
            f"SELECT {key}, :new, {col} FROM {table} WHERE lemma_id = :old "
            f"ON CONFLICT ({key}, lemma_id) DO UPDATE "
            f"SET {col} = {table}.{col} + EXCLUDED.{col}"
        ),
        {"old": old, "new": new},
    )
    await db.execute(text(f"DELETE FROM {table} WHERE lemma_id = :old"), {"old": old})  # noqa: S608


async def _merge_states(db: AsyncSession, old: int, new: int) -> None:
    """One state per profile: the most advanced one (a learned word stays learned)."""
    old_rows = (await db.scalars(select(ProfileWord).where(ProfileWord.lemma_id == old))).all()
    for row in old_rows:
        current = await db.get(ProfileWord, (row.profile_id, new))
        if current is None:
            table = ProfileWord.__table__  # primary key change: Core, not the ORM
            await db.execute(
                update(table)
                .where(table.c.profile_id == row.profile_id, table.c.lemma_id == old)
                .values(lemma_id=new)
            )
            db.expunge(row)
            continue
        if _STATUS_RANK[row.status] > _STATUS_RANK[current.status]:
            for attr in (
                "status",
                "hidden",
                "interval_days",
                "ease",
                "steps_left",
                "due_on",
                "last_reviewed_at",
            ):
                setattr(current, attr, getattr(row, attr))
        await db.delete(row)
    await db.flush()


async def apply(db: AsyncSession, code: str, result: Plan, pos_of: dict[str, str]) -> None:
    targets = set(result.merges.values())
    words = [Word(text=t, lemma=t, pos=pos_of.get(t, "NOUN")) for t in targets]
    ids = await upsert_lemmas(db, code, words)
    mapping: dict[int, int | None] = {old: ids[t] for old, t in result.merges.items()}
    mapping |= dict.fromkeys(result.deletions)

    # Extractions whose annotated text and word count change.
    touched = set(
        await db.scalars(
            select(ExtractionWord.extraction_id).where(ExtractionWord.lemma_id.in_(list(mapping)))
        )
    )
    for old, new in mapping.items():
        if new is None:
            continue
        await _merge_counts(db, "account_lemmas", "account_id", old, new, "encounter_count")
        await _merge_counts(db, "extraction_words", "extraction_id", old, new, "count")
        await _merge_states(db, old, new)
        for model in (StudyItem, ReviewLog, ProgramBlank):
            await db.execute(update(model).where(model.lemma_id == old).values(lemma_id=new))
    await db.execute(
        delete(ExtractionWord).where(ExtractionWord.lemma_id.in_(list(result.deletions)))
    )
    for extraction in (
        await db.scalars(select(Extraction).where(Extraction.id.in_(list(touched))))
    ).all():
        extraction.segments = [
            [segment, mapping.get(lid, lid) if lid is not None else None]
            for segment, lid in extraction.segments or []
        ]
        extraction.word_count = await db.scalar(
            select(func.count())
            .select_from(ExtractionWord)
            .where(ExtractionWord.extraction_id == extraction.id)
        )
    gone = [*mapping, *result.stale]
    for chunk in batched(gone, 5000):
        await db.execute(delete(Translation).where(Translation.lemma_id.in_(chunk)))
        # Remaining references (deleted words) go with the lemma (ON DELETE CASCADE).
        await db.execute(delete(Lemma).where(Lemma.id.in_(chunk)))
