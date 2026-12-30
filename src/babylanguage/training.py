"""One-month training program: quantities and daily pace (user's decision). Everything that
sets the workload lives here.

Each exercise kind has a fixed set of items (texts or sentences) chosen when the program
starts, gone through in turn until the total of the month is reached. The level chosen at the
start sets the size of the set and the daily pace. Vocabulary is not listed: it is the
daily study stack (`services/learning.py`), trained every day.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from math import ceil

DURATION_DAYS = 30
MIN_SENTENCE_WORDS = 5
MAX_SENTENCE_WORDS = 12
MIN_TILES = 4  # words to put in order (writing); Japanese ones may group several tokens
MAX_HINTS = 4  # words already in place in a sentence to put in order (first pass)
MIN_FREE_TILES = 2  # words always left to place, however short the sentence
MAX_ATTEMPTS = 3  # answers per pass; after the last one the solution is shown
MAX_LISTENS = 3  # times a sentence can be played per pass


class Level(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class ExerciseKind(StrEnum):
    READING = "reading"  # read a section of a text
    LISTENING = "listening"  # hear a sentence, write it down
    SPEAKING = "speaking"  # read a sentence aloud
    WRITING = "writing"  # put the words of a sentence in order


SENTENCE_KINDS = (ExerciseKind.WRITING, ExerciseKind.LISTENING, ExerciseKind.SPEAKING)


@dataclass(frozen=True, slots=True)
class Target:
    items: int  # texts chosen by the user, or sentences drawn from them
    per_day: int

    @property
    def total(self) -> int:
        return self.per_day * DURATION_DAYS


TARGETS = {
    Level.EASY: {
        ExerciseKind.READING: Target(items=3, per_day=1),
        ExerciseKind.LISTENING: Target(items=10, per_day=3),
        ExerciseKind.SPEAKING: Target(items=15, per_day=5),
        ExerciseKind.WRITING: Target(items=40, per_day=10),
    },
    Level.MEDIUM: {
        ExerciseKind.READING: Target(items=5, per_day=2),
        ExerciseKind.LISTENING: Target(items=15, per_day=5),
        ExerciseKind.SPEAKING: Target(items=20, per_day=8),
        ExerciseKind.WRITING: Target(items=50, per_day=15),
    },
    Level.HARD: {
        ExerciseKind.READING: Target(items=6, per_day=3),
        ExerciseKind.LISTENING: Target(items=20, per_day=8),
        ExerciseKind.SPEAKING: Target(items=25, per_day=10),
        ExerciseKind.WRITING: Target(items=60, per_day=20),
    },
}


# Fewest words read of each text of the day (`nlp.exercises.reading_section`).
READING_WORDS = {Level.EASY: 100, Level.MEDIUM: 200, Level.HARD: 250}


def hint_limit(tiles: int) -> int:
    """Most words that can be given in a sentence of `tiles` words."""
    return max(0, min(MAX_HINTS, tiles - MIN_FREE_TILES))


def next_hints(hints: int, limit: int, correct: bool) -> int:
    """Hints of the next pass over a sentence: one less once found, one more once failed."""
    shown = min(hints, limit)
    return max(0, shown - 1) if correct else min(limit, shown + 1)


def last_day(started_on: date) -> date:
    return started_on + timedelta(days=DURATION_DAYS - 1)


def day_number(started_on: date, today: date) -> int:
    """1 on the first day; keeps growing after the last one."""
    return max(1, (today - started_on).days + 1)


def daily_quota(total: int, done: int, done_today: int, started_on: date, today: date) -> int:
    """Passes to do today: what was left this morning, spread evenly over the remaining days.
    A missed day is thus caught up progressively, and the total is reached on the last day
    (after it, everything left is due)."""
    days_left = max(1, DURATION_DAYS - day_number(started_on, today) + 1)
    return ceil((total - (done - done_today)) / days_left)
