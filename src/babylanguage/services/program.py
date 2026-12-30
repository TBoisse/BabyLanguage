"""One-month training program of a profile: exercises drawn from the texts chosen at the
start, in quantities set by the level."""

import asyncio
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import chain, zip_longest

from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import (
    Extraction,
    ExtractionStatus,
    Profile,
    Program,
    ProgramItem,
    ProgramPass,
    TrainingDay,
)
from babylanguage.nlp.exercises import Sentence, pick_sentences, reading_section, word_order
from babylanguage.services import learning
from babylanguage.training import (
    MAX_ATTEMPTS,
    MAX_LISTENS,
    READING_WORDS,
    SENTENCE_KINDS,
    TARGETS,
    ExerciseKind,
    Level,
    daily_quota,
    next_hints,
)


class ProgramError(ValueError):
    """The program cannot be started (message shown to the user)."""


@dataclass(frozen=True, slots=True)
class Candidate:
    id: int
    title: str
    word_count: int
    sentences: int  # usable for every kind of exercise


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


@dataclass(frozen=True, slots=True)
class Step:
    """Part of today's training."""

    key: str  # "vocabulary" or an `ExerciseKind`
    done: int
    total: int
    overall: KindProgress | None = None  # over the whole program

    @property
    def left(self) -> int:
        return max(0, self.total - self.done)


def enabled_kinds(profile: Profile) -> list[ExerciseKind]:
    return [kind for kind in ExerciseKind if getattr(profile, f"train_{kind.value}")]


def needs_program(profile: Profile, program: Program | None) -> bool:
    """No training at all, vocabulary included, before the texts are chosen (user's decision);
    nothing to choose when only vocabulary is switched on."""
    return program is None and bool(enabled_kinds(profile))


async def get_program(db: AsyncSession, profile: Profile) -> Program | None:
    return await db.scalar(select(Program).where(Program.profile_id == profile.id))


def usable_texts(profile: Profile) -> tuple[ColumnElement[bool], ...]:
    """Conditions on the extractions a program can use."""
    return (
        Extraction.profile_id == profile.id,
        Extraction.status == ExtractionStatus.DONE,
        Extraction.segments.is_not(None),
    )


async def count_usable(db: AsyncSession, profile: Profile) -> int:
    return await db.scalar(select(func.count(Extraction.id)).where(*usable_texts(profile))) or 0


async def candidates(
    db: AsyncSession, profile: Profile, ids: Iterable[int] | None = None
) -> list[Candidate]:
    """Analysed texts the user can choose from, optionally only some of them."""
    query = select(Extraction).where(*usable_texts(profile)).order_by(Extraction.created_at.desc())
    if ids is not None:
        query = query.where(Extraction.id.in_(set(ids)))
    return await as_candidates(profile, (await db.scalars(query)).all())


async def as_candidates(profile: Profile, texts: Sequence[Extraction]) -> list[Candidate]:
    def count() -> list[Candidate]:
        return [
            Candidate(
                e.id,
                e.display_title,
                e.word_count,
                sum(s.orderable for s in pick_sentences(e.segments or [], profile.source_lang)),
            )
            for e in texts
        ]

    return await asyncio.to_thread(count)


def draw_sentences(per_text: list[list[Sentence]], count: int) -> list[Sentence]:
    """Random sentences for one kind of exercise, evenly drawn from the texts."""
    shuffled = [random.sample(found, len(found)) for found in per_text]
    rounds = chain.from_iterable(zip_longest(*shuffled))
    # The same sentence may be in several texts.
    pool = list({s.text.casefold(): s for s in rounds if s is not None}.values())
    if len(pool) < count:
        raise ProgramError(
            f"Ces textes ne contiennent que {len(pool)} phrases utilisables, "
            f"il en faut au moins {count}."
        )
    return pool[:count]


async def create_program(
    db: AsyncSession, profile: Profile, level: Level, extraction_ids: Iterable[int], today: date
) -> Program:
    """Every exercise is drawn now, for the whole program, even for the parts switched off
    (they can be switched on later)."""
    targets = TARGETS[level]
    text_count = targets[ExerciseKind.READING].items
    ids = set(extraction_ids)
    texts = (
        await db.scalars(
            select(Extraction)
            .where(*usable_texts(profile), Extraction.id.in_(ids))
            .order_by(Extraction.created_at.desc())
        )
    ).all()
    if len(ids) != text_count or len(texts) != text_count:
        raise ProgramError(f"Choisir {text_count} textes analysés.")
    code = profile.source_lang
    per_text = await asyncio.to_thread(
        lambda: [pick_sentences(e.segments or [], code) for e in texts]
    )
    # Independent draws (user's decision): a sentence may be used by several kinds.
    orderable = [[s for s in found if s.orderable] for found in per_text]
    drawn = {
        kind: draw_sentences(
            orderable if kind == ExerciseKind.WRITING else per_text, targets[kind].items
        )
        for kind in SENTENCE_KINDS
    }

    program_id = await db.scalar(
        insert(Program)
        .values(profile_id=profile.id, started_on=today, level=level)
        .on_conflict_do_nothing(index_elements=["profile_id"])
        .returning(Program.id)
    )
    if program_id is None:
        raise ProgramError("Un programme est déjà en cours.")
    db.add_all(
        ProgramItem(
            program_id=program_id, kind=ExerciseKind.READING, position=i, extraction_id=e.id
        )
        for i, e in enumerate(texts)
    )
    db.add_all(
        ProgramItem(program_id=program_id, kind=kind, position=i, sentence=s.text)
        for kind, chosen in drawn.items()
        for i, s in enumerate(chosen)
    )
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
    for kind, target in TARGETS[program.level].items():
        done, done_today = counts.get(kind, (0, 0))
        quota = daily_quota(target.total, done, done_today, program.started_on, today)
        result[kind] = KindProgress(done, target.total, done_today, quota)
    return result


async def training_steps(db: AsyncSession, profile: Profile, today: date) -> list[Step]:
    """Today's training, in order: parts switched on in the profile."""
    program = await get_program(db, profile)
    if needs_program(profile, program):
        return []
    steps = []
    if profile.train_vocabulary:
        study = await learning.preview(db, profile, today)
        steps.append(Step("vocabulary", study.done, study.total))
    if program:
        by_kind = await progress(db, program, today)
        for kind in enabled_kinds(profile):
            p = by_kind[kind]
            steps.append(Step(kind.value, min(p.done_today, p.quota), p.quota, p))
    return steps


def day_result(steps: list[Step]) -> bool | None:
    """None when no part is finished, otherwise whether the whole day is. A single finished
    part is never a whole day (user's decision). A part with nothing to do today does not count
    as finished, and does not prevent the day from being complete."""
    finished = sum(1 for step in steps if step.total and not step.left)
    if not finished:
        return None
    return finished > 1 and not any(step.left for step in steps)


async def record_day(db: AsyncSession, profile: Profile, today: date) -> None:
    """To be called after each exercise done: marks today once a part is finished. A mark is
    never taken back (words added later in the day, parts switched on)."""
    complete = day_result(await training_steps(db, profile, today))
    if complete is None:
        return
    stmt = insert(TrainingDay).values(profile_id=profile.id, day=today, complete=complete)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["profile_id", "day"],
            set_={"complete": TrainingDay.complete | stmt.excluded.complete},
        )
    )
    await db.commit()


async def next_exercise(db: AsyncSession, program: Program, kind: ExerciseKind) -> Exercise | None:
    """Least practised item: all of them are gone through once before any comes back.
    The daily quota is what ends the program: the total is not always a multiple of the number
    of items, some of them then get one more pass."""
    passes = func.count(ProgramPass.id)
    row = (
        await db.execute(
            select(ProgramItem, passes)
            .outerjoin(ProgramPass, ProgramPass.item_id == ProgramItem.id)
            .where(ProgramItem.program_id == program.id, ProgramItem.kind == kind)
            .group_by(ProgramItem.id)
            .order_by(passes, ProgramItem.position)
            .limit(1)
        )
    ).first()
    return Exercise(row[0], row[1] + 1) if row else None


async def reading_segments(
    program: Program, exercise: Exercise, extraction: Extraction, code: str
) -> list:
    """Annotated section of the text to read at this pass."""
    return await asyncio.to_thread(
        reading_section,
        extraction.segments or [],
        code,
        READING_WORDS[program.level],
        f"{exercise.item.id}-{exercise.number}",  # another section at each pass
    )


async def writing_words(exercise: Exercise, code: str) -> tuple[list[str | None], list[str]]:
    """Places of the sentence (filled with the hints) and words to put in the others."""
    item = exercise.item
    seed = f"{item.id}-{exercise.number}"  # other hints at each pass
    return await asyncio.to_thread(word_order, item.sentence, code, item.hints, seed)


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
    return number == done + 1


def _add_pass(db: AsyncSession, item: ProgramItem, number: int, today: date) -> None:
    db.add(ProgramPass(item_id=item.id, number=number, day=today))
    item.attempts = item.listens = 0


async def record_pass(db: AsyncSession, item: ProgramItem, number: int, today: date) -> bool:
    """Records pass `number` over a text (one section read); False when it is not the next one."""
    if not await _lock_pass(db, item, number):
        return False
    _add_pass(db, item, number, today)
    await db.commit()
    return True


async def record_attempt(
    db: AsyncSession,
    item: ProgramItem,
    number: int,
    correct: bool,
    today: date,
    max_hints: int = 0,
) -> int | None:
    """Counts an answer and returns the attempts left: 0 once the pass is over (right answer
    or last attempt, the pass is then recorded). None when `number` is not the next pass.
    `max_hints` (writing): most hints this sentence can have."""
    if not await _lock_pass(db, item, number):
        return None
    item.attempts += 1
    left = 0 if correct else max(0, MAX_ATTEMPTS - item.attempts)
    if left == 0:
        _add_pass(db, item, number, today)
        if item.kind == ExerciseKind.WRITING:
            item.hints = next_hints(item.hints, max_hints, correct)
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
