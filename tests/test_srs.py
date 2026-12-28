from datetime import date

import pytest

from babylanguage import srs
from babylanguage.srs import Rating


@pytest.mark.parametrize(
    ("degree", "rating", "expected"),
    [
        (5, Rating.AGAIN, 0),
        (0, Rating.HARD, 1),
        (0, Rating.GOOD, 2),
        (srs.MAX_DEGREE, Rating.GOOD, srs.MAX_DEGREE),
        (srs.MAX_DEGREE - 1, Rating.GOOD, srs.MAX_DEGREE),
    ],
)
def test_next_degree(degree, rating, expected):
    assert srs.next_degree(degree, rating) == expected


def test_intervals_grow_and_are_capped():
    intervals = [srs.interval_days(d) for d in range(srs.MAX_DEGREE + 1)]
    assert intervals == [1, 1, 2, 3, 5, 8, 13, 21, 30, 30, 30]  # shifted Fibonacci
    assert intervals == sorted(intervals)
    assert max(intervals) == srs.MAX_INTERVAL_DAYS


def test_next_due():
    assert srs.next_due(date(2026, 1, 30), 4) == date(2026, 2, 4)
