"""Expected values: Anki's scheduler with the default deck options."""

from datetime import timedelta

import pytest

from babylanguage import srs
from babylanguage.srs import NEW_CARD, Card, Rating

AGAIN, HARD, GOOD, EASY = Rating


def _min(n):
    return timedelta(minutes=n)


@pytest.mark.parametrize(
    ("card", "rating", "expected"),
    [
        # New word: 1 min, 10 min, then the next day.
        (NEW_CARD, AGAIN, (NEW_CARD, _min(1))),
        (NEW_CARD, HARD, (NEW_CARD, _min(5.5))),
        (NEW_CARD, GOOD, (Card(steps_left=1), _min(10))),
        (NEW_CARD, EASY, (Card(4), None)),
        (Card(steps_left=1), AGAIN, (NEW_CARD, _min(1))),
        (Card(steps_left=1), HARD, (Card(steps_left=1), _min(10))),
        (Card(steps_left=1), GOOD, (Card(1), None)),
        (Card(steps_left=1), EASY, (Card(4), None)),
        # Review.
        (Card(10), AGAIN, (Card(1, 2300, steps_left=1), _min(10))),
        (Card(10), HARD, (Card(12, 2350), None)),
        (Card(10), GOOD, (Card(25), None)),
        (Card(10), EASY, (Card(33, 2650), None)),  # 32.5 rounded half up
        (Card(1, 1300), HARD, (Card(2, 1300), None)),  # ease never under 130 %
        (Card(1, 1300), GOOD, (Card(3, 1300), None)),  # one day more than "hard"
        (Card(1, 1300), AGAIN, (Card(1, 1300, steps_left=1), _min(10))),
        # Relearning: the ease does not change any more.
        (Card(1, 2300, 1), AGAIN, (Card(1, 2300, 1), _min(10))),
        (Card(1, 2300, 1), HARD, (Card(1, 2300, 1), _min(15))),
        (Card(1, 2300, 1), GOOD, (Card(1, 2300), None)),
        (Card(1, 2300, 1), EASY, (Card(2, 2300), None)),
    ],
)
def test_schedule(card, rating, expected):
    assert srs.schedule(card, rating) == expected


@pytest.mark.parametrize(("rating", "interval"), [(HARD, 12), (GOOD, 35), (EASY, 59)])
def test_late_review(rating, interval):
    # 8 days late: ignored by "hard", half counted by "good", fully by "easy" (58.5).
    assert srs.schedule(Card(10), rating, days_late=8)[0].interval == interval


def test_maximum_interval():
    assert srs.schedule(Card(30_000), GOOD)[0].interval == srs.MAX_INTERVAL


@pytest.mark.parametrize(
    ("fuzz", "expected"),
    # Expected values of Anki's own test (`extreme_multiplier_fuzz`).
    [(0.0, (2, 3, 4)), (0.99, (2, 4, 6))],
)
def test_fuzz_short_interval(fuzz, expected):
    card = Card(1, 1300)
    assert tuple(srs.schedule(card, r, 0, fuzz)[0].interval for r in (HARD, GOOD, EASY)) == expected


def test_fuzz_range():
    # 25 days: 1 + 4.5 x 0.15 + 13 x 0.1 + 5 x 0.05 = 3.225 days either way.
    days = {srs.schedule(Card(10), GOOD, 0, i / 100)[0].interval for i in range(100)}
    assert days == set(range(22, 29))
    assert srs.schedule(NEW_CARD, GOOD, 0, 0.5)[1] == _min(11.25)  # up to 25 % longer
