"""Spaced repetition. All the spacing logic lives here so the formula can change without
touching anything else.

Chosen formula (user's decision): the interval follows the Fibonacci sequence, shifted so
that degree 1 -> 1 d, 2 -> 2 d, 4 -> 5 d. No per-card "ease". The degree is a bounded
integer [0, MAX_DEGREE]:
  degree 0 -> 1 d, 1 -> 1 d, 2 -> 2 d, 3 -> 3 d, 4 -> 5 d, 5 -> 8 d, 6 -> 13 d, 7 -> 21 d,
  8+ -> 30 d (cap; Fibonacci would give 34).
"""

from datetime import date, timedelta
from enum import StrEnum

MAX_DEGREE = 10
MAX_INTERVAL_DAYS = 30  # maximum gap between two reviews
HARD_STEP = 1
GOOD_STEP = 2  # "Correct": "normal" increment (to be confirmed)


class Rating(StrEnum):
    AGAIN = "again"  # "Encore" (again)
    HARD = "hard"  # "Difficile" (hard)
    GOOD = "good"  # "Correct" (good)


def next_degree(degree: int, rating: Rating) -> int:
    match rating:
        case Rating.AGAIN:
            new = 0
        case Rating.HARD:
            new = degree + HARD_STEP
        case Rating.GOOD:
            new = degree + GOOD_STEP
    return max(0, min(MAX_DEGREE, new))


def interval_days(degree: int) -> int:
    """Shifted Fibonacci: 1, 1, 2, 3, 5, 8… for degrees 0, 1, 2, 3, 4, 5…, capped."""
    previous, current = 1, 1  # intervals of degrees 0 and 1
    for _ in range(1, degree):
        previous, current = current, previous + current
        if current >= MAX_INTERVAL_DAYS:
            break
    return min(MAX_INTERVAL_DAYS, current)


def next_due(today: date, degree: int) -> date:
    return today + timedelta(days=interval_days(degree))
