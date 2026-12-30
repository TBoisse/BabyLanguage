import pytest

from babylanguage.web.routes import LEARN_PARTS, _variant


@pytest.mark.parametrize(
    ("account_id", "preview", "testing", "expected"),
    [
        (1, "", False, "buttons"),
        (1, "gauges", False, "gauges"),
        (1, "unknown", False, "buttons"),
        (1, "", True, "gauges"),
        (2, "", True, "buttons"),
        (1, "buttons", True, "buttons"),
    ],
)
def test_variant(account_id, preview, testing, expected):
    assert _variant(LEARN_PARTS, account_id, preview, testing) == expected
