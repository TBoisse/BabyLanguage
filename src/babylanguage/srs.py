"""Spaced repetition. All the spacing logic lives here so the formula can change without
touching anything else.

Chosen formula: exponential interval on the degree (simplified SM-2 variant with a fixed
factor, no per-card "ease"). The degree is a bounded integer [0, MAX_DEGREE]:
  degree 0 -> 1 d, 1 -> 1 d, 2 -> 3 d, 3 -> 6 d, 4 -> 16 d, 5+ -> 30 d (cap).
"""

from datetime import date, timedelta
from enum import StrEnum

MAX_DEGREE = 10
GROWTH = 2.5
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
    if degree <= 1:
        return 1
    return min(MAX_INTERVAL_DAYS, int(GROWTH ** (degree - 1) + 0.5))


def next_due(today: date, degree: int) -> date:
    return today + timedelta(days=interval_days(degree))
