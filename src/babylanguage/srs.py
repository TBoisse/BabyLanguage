"""Spaced repetition: Anki's default scheduler (SM-2, default deck options). All the spacing
logic lives here. This is a reimplementation of its rules, with Anki's default values.

Learning steps, within the day: a new word is shown again after 1 min then 10 min. "Correct"
moves to the next step, "Encore" goes back to the first one, "Difficile" repeats the step (on
the first one: halfway to the next). After the last step the word graduates (1 day); "Facile"
graduates it at once (4 days).

Reviews, in days: each word has its own interval and its own ease (multiplier, 250 % at first):
  "Difficile" -> interval x 1.2, ease - 15 points
  "Correct"   -> (interval + half the days late) x ease
  "Facile"    -> (interval + the days late) x ease x 1.3, ease + 15 points
  "Encore"    -> ease - 20 points, relearning step (10 min), then the next day
Intervals always grow, and get a small random variation ("fuzz") so that words learned together
do not stay together.
"""

import math
from dataclasses import dataclass, replace
from datetime import timedelta
from enum import StrEnum

LEARNING_STEPS = (timedelta(minutes=1), timedelta(minutes=10))
RELEARNING_STEPS = (timedelta(minutes=10),)
GRADUATING_INTERVAL = 1
EASY_INTERVAL = 4
LAPSE_INTERVAL = 1  # "new interval" 0 % with a minimum of 1 day
MAX_INTERVAL = 36_500

# Ease in thousandths, as Anki stores it.
INITIAL_EASE = 2500
MIN_EASE = 1300
AGAIN_EASE_DELTA = -200
HARD_EASE_DELTA = -150
EASY_EASE_DELTA = 150
HARD_MULTIPLIER = 1.2
EASY_MULTIPLIER = 1.3

# (start, end, factor): the variation is 1 day + factor x the days within each range.
_FUZZ_RANGES = ((2.5, 7.0, 0.15), (7.0, 20.0, 0.1), (20.0, math.inf, 0.05))
_MAX_STEP_FUZZ = timedelta(minutes=5)


class Rating(StrEnum):
    AGAIN = "again"  # "Encore" (again)
    HARD = "hard"  # "Difficile" (hard)
    GOOD = "good"  # "Correct" (good)
    EASY = "easy"  # "Facile" (easy)


@dataclass(frozen=True, slots=True)
class Card:
    interval: int = 0  # days between two reviews; 0 = has not graduated yet
    ease: int = INITIAL_EASE
    steps_left: int = 0  # (re)learning steps to go through; 0 = review phase


NEW_CARD = Card(steps_left=len(LEARNING_STEPS))


def schedule(
    card: Card, rating: Rating, days_late: int = 0, fuzz: float | None = None
) -> tuple[Card, timedelta | None]:
    """The card after an answer, and the delay before showing it again today (None = done for
    today, next review in `interval` days). `fuzz`: position within the random range, in
    [0, 1[; None = no variation."""
    if card.steps_left == 0:
        after, delay = _review(card, rating, days_late, fuzz)
    else:
        after, delay = _learn(card, rating, fuzz)
    if delay is not None and fuzz is not None:
        delay += min(delay / 4, _MAX_STEP_FUZZ) * fuzz
    return after, delay


def _learn(card: Card, rating: Rating, fuzz: float | None) -> tuple[Card, timedelta | None]:
    relearning = card.interval > 0
    steps = RELEARNING_STEPS if relearning else LEARNING_STEPS
    index = max(0, len(steps) - card.steps_left)
    match rating:
        case Rating.AGAIN:
            return replace(card, steps_left=len(steps)), steps[0]
        case Rating.HARD:
            return card, _hard_delay(steps, index)
        case Rating.GOOD if index + 1 < len(steps):
            return replace(card, steps_left=len(steps) - index - 1), steps[index + 1]
        case Rating.GOOD:
            interval = card.interval if relearning else GRADUATING_INTERVAL
        case Rating.EASY:
            interval = card.interval + 1 if relearning else _fuzzed(EASY_INTERVAL, 1, fuzz)
    return replace(card, interval=interval, steps_left=0), None


def _hard_delay(steps: tuple[timedelta, ...], index: int) -> timedelta:
    if index > 0:
        return steps[index]
    return (steps[0] + steps[1]) / 2 if len(steps) > 1 else steps[0] * 1.5


def _review(
    card: Card, rating: Rating, days_late: int, fuzz: float | None
) -> tuple[Card, timedelta | None]:
    if rating == Rating.AGAIN:
        ease = max(MIN_EASE, card.ease + AGAIN_EASE_DELTA)
        return Card(LAPSE_INTERVAL, ease, len(RELEARNING_STEPS)), RELEARNING_STEPS[0]
    current, late, factor = max(1, card.interval), max(0, days_late), card.ease / 1000
    # Each button gives at least one day more than the previous one.
    hard = _fuzzed(current * HARD_MULTIPLIER, card.interval + 1, fuzz)
    if rating == Rating.HARD:
        return Card(hard, max(MIN_EASE, card.ease + HARD_EASE_DELTA)), None
    good = _fuzzed((current + late / 2) * factor, hard + 1, fuzz)
    if rating == Rating.GOOD:
        return Card(good, card.ease), None
    easy = _fuzzed((current + late) * factor * EASY_MULTIPLIER, good + 1, fuzz)
    return Card(easy, card.ease + EASY_EASE_DELTA), None


def _round(value: float) -> int:
    """Half up: Python's `round` goes to the nearest even number."""
    return math.floor(value + 0.5)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _fuzzed(interval: float, minimum: int, fuzz: float | None) -> int:
    """Whole number of days, between `minimum` and `MAX_INTERVAL`."""
    minimum = min(minimum, MAX_INTERVAL)
    interval = _clamp(interval, minimum, MAX_INTERVAL)
    if fuzz is None:
        return _round(interval)
    delta = 0.0
    if interval >= 2.5:
        delta = 1 + sum(f * max(0.0, min(interval, end) - start) for start, end, f in _FUZZ_RANGES)
    lower = int(_clamp(_round(interval - delta), minimum, MAX_INTERVAL))
    upper = int(_clamp(_round(interval + delta), minimum, MAX_INTERVAL))
    if lower == upper and 2 < upper < MAX_INTERVAL:
        upper += 1
    return lower + math.floor(fuzz * (upper - lower + 1))
