"""One-month training program of a profile: exercises drawn from 5 texts chosen at the start."""

import asyncio
import random
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from itertools import chain, zip_longest

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import (
    Extraction,
    ExtractionStatus,
    Profile,
    Program,
    ProgramItem,
    ProgramPass,
)
from babylanguage.nlp.exercises import Sentence, pick_sentences
from babylanguage.training import (
    MAX_ATTEMPTS,
    MAX_LISTENS,
    SENTENCE_KINDS,
    SENTENCES_PER_KIND,
    TARGETS,
    TEXT_COUNT,
    ExerciseKind,
    daily_quota,
)


class ProgramError(ValueError):
    """The program cannot be started (message shown to the user)."""


@dataclass(frozen=True, slots=True)
class Candidate:
    id: int
    title: str
    word_count: int
    sentences: int  # sentences usable as exercises


@dataclass(frozen=True, slots=True)
class KindProgress:
    done: int
    total: int
    done_today: int
    quota: int  # passes planned today, done or not

    @property
    def left_today(self) -> int:
        return max(0, self.quota - self.done_today)


@dataclass(frozen=True, slots=True)
class Exercise:
    item: ProgramItem
    number: int  # which pass over this item is next (1 = first)


def enabled_kinds(profile: Profile) -> list[ExerciseKind]:
    return [kind for kind in ExerciseKind if getattr(profile, f"train_{kind.value}")]


def needs_program(profile: Profile, program: Program | None) -> bool:
    """No training at all, vocabulary included, before the texts are chosen (user's decision);
    nothing to choose when only vocabulary is switched on."""
    return program is None and bool(enabled_kinds(profile))


async def get_program(db: AsyncSession, profile: Profile) -> Program | None:
    return await db.scalar(select(Program).where(Program.profile_id == profile.id))


def _usable_texts(profile: Profile):
    return (
        select(Extraction)
        .where(
            Extraction.profile_id == profile.id,
            Extraction.status == ExtractionStatus.DONE,
            Extraction.segments.is_not(None),
        )
        .order_by(Extraction.created_at.desc())
    )


async def candidates(db: AsyncSession, profile: Profile) -> list[Candidate]:
    """Analysed texts the user can choose from."""
    texts = (await db.scalars(_usable_texts(profile))).all()

    def count() -> list[Candidate]:
        return [
            Candidate(
                e.id,
                e.display_title,
                e.word_count,
                len(pick_sentences(e.segments or [], profile.source_lang)),
            )
            for e in texts
        ]

    return await asyncio.to_thread(count)


def draw_sentences(per_text: list[list[Sentence]]) -> list[Sentence]:
    """Random sentences for one kind of exercise, evenly drawn from the texts."""
    shuffled = [random.sample(found, len(found)) for found in per_text]
    rounds = chain.from_iterable(zip_longest(*shuffled))
    # The same sentence may be in several texts.
    pool = list({s.text.casefold(): s for s in rounds if s is not None}.values())
    if len(pool) < SENTENCES_PER_KIND:
        raise ProgramError(
            f"Ces textes ne contiennent que {len(pool)} phrases utilisables, "
            f"il en faut au moins {SENTENCES_PER_KIND}."
        )
    return pool[:SENTENCES_PER_KIND]


def _sentence_item(kind: ExerciseKind, position: int, sentence: Sentence) -> ProgramItem:
    item = ProgramItem(kind=kind, position=position, sentence=sentence.text)
    if kind == ExerciseKind.WRITING:
        gap = random.choice(sentence.gaps)
        item.gap_start, item.gap_end, item.lemma_id = gap.start, gap.end, gap.lemma_id
    return item


async def create_program(
    db: AsyncSession, profile: Profile, extraction_ids: Iterable[int], today: date
) -> Program:
    """Every exercise is drawn now, for the whole program, even for the parts switched off
    (they can be switched on later)."""
    ids = set(extraction_ids)
    texts = (await db.scalars(_usable_texts(profile).where(Extraction.id.in_(ids)))).all()
    if len(ids) != TEXT_COUNT or len(texts) != TEXT_COUNT:
        raise ProgramError(f"Choisir {TEXT_COUNT} textes analysés.")
    code = profile.source_lang
    per_text = await asyncio.to_thread(
        lambda: [pick_sentences(e.segments or [], code) for e in texts]
    )
    # Independent draws (user's decision): a sentence may be used by several kinds.
    drawn = {kind: draw_sentences(per_text) for kind in SENTENCE_KINDS}

    program_id = await db.scalar(
        insert(Program)
        .values(profile_id=profile.id, started_on=today)
        .on_conflict_do_nothing(index_elements=["profile_id"])
        .returning(Program.id)
    )
    if program_id is None:
        raise ProgramError("Un programme est déjà en cours.")
    items = [
        ProgramItem(kind=ExerciseKind.READING, position=i, extraction_id=e.id)
        for i, e in enumerate(texts)
    ]
    for kind, chosen in drawn.items():
        items += [_sentence_item(kind, i, s) for i, s in enumerate(chosen)]
    for item in items:
        item.program_id = program_id
    db.add_all(items)
    await db.commit()
    return await db.get_one(Program, program_id)


async def delete_program(db: AsyncSession, profile: Profile) -> None:
    await db.execute(delete(Program).where(Program.profile_id == profile.id))
    await db.commit()


async def progress(
    db: AsyncSession, program: Program, today: date
) -> dict[ExerciseKind, KindProgress]:
    rows = await db.execute(
        select(ProgramItem.kind, func.count(), func.count().filter(ProgramPass.day == today))
        .join(ProgramPass, ProgramPass.item_id == ProgramItem.id)
        .where(ProgramItem.program_id == program.id)
        .group_by(ProgramItem.kind)
    )
    counts = {kind: (done, done_today) for kind, done, done_today in rows.tuples()}
    result = {}
    for kind, target in TARGETS.items():
        done, done_today = counts.get(kind, (0, 0))
        quota = daily_quota(target.total, done, done_today, program.started_on, today)
        result[kind] = KindProgress(done, target.total, done_today, quota)
    return result


async def next_exercise(db: AsyncSession, program: Program, kind: ExerciseKind) -> Exercise | None:
    """Least practised item: all of them are gone through once before any comes back."""
    passes = func.count(ProgramPass.id)
    row = (
        await db.execute(
            select(ProgramItem, passes)
            .outerjoin(ProgramPass, ProgramPass.item_id == ProgramItem.id)
            .where(ProgramItem.program_id == program.id, ProgramItem.kind == kind)
            .group_by(ProgramItem.id)
            .having(passes < TARGETS[kind].passes)
            .order_by(passes, ProgramItem.position)
            .limit(1)
        )
    ).first()
    return Exercise(row[0], row[1] + 1) if row else None


async def get_item(db: AsyncSession, profile: Profile, item_id: int) -> ProgramItem | None:
    return await db.scalar(
        select(ProgramItem)
        .join(Program, Program.id == ProgramItem.program_id)
        .where(ProgramItem.id == item_id, Program.profile_id == profile.id)
    )


async def _lock_pass(db: AsyncSession, item: ProgramItem, number: int) -> bool:
    """Locks the item; False when `number` is not its next pass (exercise sent twice, or
    already done in another tab)."""
    await db.refresh(item, with_for_update=True)
    done = await db.scalar(select(func.count()).where(ProgramPass.item_id == item.id))
    return number == done + 1 and number <= TARGETS[item.kind].passes


def _add_pass(db: AsyncSession, item: ProgramItem, number: int, today: date) -> None:
    db.add(ProgramPass(item_id=item.id, number=number, day=today))
    item.attempts = item.listens = 0


async def record_pass(db: AsyncSession, item: ProgramItem, number: int, today: date) -> bool:
    """Records pass `number` over a text; False when it is not the next one."""
    if not await _lock_pass(db, item, number):
        return False
    _add_pass(db, item, number, today)
    await db.commit()
    return True


async def record_attempt(
    db: AsyncSession, item: ProgramItem, number: int, correct: bool, today: date
) -> int | None:
    """Counts an answer and returns the attempts left: 0 once the pass is over (right answer
    or last attempt, the pass is then recorded). None when `number` is not the next pass."""
    if not await _lock_pass(db, item, number):
        return None
    item.attempts += 1
    left = 0 if correct else max(0, MAX_ATTEMPTS - item.attempts)
    if left == 0:
        _add_pass(db, item, number, today)
    await db.commit()
    return left


async def record_listen(db: AsyncSession, item: ProgramItem, number: int) -> int | None:
    """Counts a playback and returns how many are left; None when `number` is not the next
    pass."""
    if not await _lock_pass(db, item, number):
        return None
    item.listens = min(MAX_LISTENS, item.listens + 1)
    left = MAX_LISTENS - item.listens
    await db.commit()
    return left


async def uses_extractions(db: AsyncSession, extraction_ids: Iterable[int]) -> bool:
    """Whether a program reads one of these texts (it must not be deleted meanwhile)."""
    return bool(
        await db.scalar(
            select(func.count()).where(ProgramItem.extraction_id.in_(list(extraction_ids)))
        )
    )
