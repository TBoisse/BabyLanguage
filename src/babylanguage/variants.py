"""Variants of a page for the A/B tests, the same on the website and in the mobile app."""

EXTRACT_INTROS = ("steps", "numbers", "example")  # title and description of the extraction page
LEARN_PARTS = ("buttons", "gauges")  # parts of today's training


def variant(variants: tuple[str, ...], account_id: int, testing: bool, preview: str = "") -> str:
    """The first variant for everybody; during the test, always the same one for an account."""
    if preview in variants:
        return preview
    return variants[account_id % len(variants)] if testing else variants[0]
