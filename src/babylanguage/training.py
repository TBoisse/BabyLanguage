"""One-month training program: quantities and daily pace (user's decision). Everything that
sets the workload lives here.

Each exercise kind has a fixed set of items (texts or sentences) chosen when the program
starts, every one of them gone through several times. Vocabulary is not listed: it is the
daily study stack (`services/learning.py`), trained every day.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from math import ceil

DURATION_DAYS = 30
TEXT_COUNT = 5  # texts chosen by the user at the start
SENTENCES_PER_KIND = 20
MIN_SENTENCE_WORDS = 5
MAX_SENTENCE_WORDS = 12
MAX_ATTEMPTS = 3  # answers per pass; after the last one the solution is shown
MAX_LISTENS = 3  # times a sentence can be played per pass


class ExerciseKind(StrEnum):
    READING = "reading"  # read a text
    LISTENING = "listening"  # hear a sentence, write it down
    SPEAKING = "speaking"  # read a sentence aloud
    WRITING = "writing"  # fill in the blank of a sentence


SENTENCE_KINDS = (ExerciseKind.WRITING, ExerciseKind.LISTENING, ExerciseKind.SPEAKING)


@dataclass(frozen=True, slots=True)
class Target:
    items: int
    passes: int  # times each item is gone through

    @property
    def total(self) -> int:
        return self.items * self.passes


TARGETS = {
    ExerciseKind.READING: Target(TEXT_COUNT, 10),
    ExerciseKind.LISTENING: Target(SENTENCES_PER_KIND, 5),
    ExerciseKind.SPEAKING: Target(SENTENCES_PER_KIND, 5),
    ExerciseKind.WRITING: Target(SENTENCES_PER_KIND, 5),
}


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
