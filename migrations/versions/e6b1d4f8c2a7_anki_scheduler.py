"""Anki's scheduler: interval and ease instead of the Fibonacci degree, "easy" rating

Revision ID: e6b1d4f8c2a7
Revises: d5a9c3e7b1f4
Create Date: 2026-12-29 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e6b1d4f8c2a7"
down_revision: str | Sequence[str] | None = "d5a9c3e7b1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Interval in days of each degree of the former formula (from 8 on: 30).
_INTERVALS = (1, 1, 2, 3, 5, 8, 13, 21, 30)


def _to_interval(column: str) -> str:
    cases = " ".join(f"WHEN {degree} THEN {days}" for degree, days in enumerate(_INTERVALS))
    return f"CASE {column} {cases} ELSE {_INTERVALS[-1]} END"


def _to_degree(column: str) -> str:
    cases = " ".join(
        f"WHEN {column} >= {days} THEN {degree}"
        for degree, days in reversed(list(enumerate(_INTERVALS)))
        if degree > 0
    )
    return f"CASE {cases} ELSE 0 END"


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE review_rating ADD VALUE IF NOT EXISTS 'easy'")
    op.add_column(
        "profile_words",
        sa.Column("interval_days", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "profile_words", sa.Column("ease", sa.Integer(), server_default="2500", nullable=False)
    )
    # Words in the middle of their learning steps have not graduated: interval 0.
    op.execute(
        f"UPDATE profile_words SET interval_days = {_to_interval('degree')} "
        "WHERE status = 'learning' AND steps_left = 0"
    )
    op.drop_constraint("profile_word_degree_range", "profile_words", type_="check")
    op.drop_column("profile_words", "degree")
    op.create_check_constraint(
        "profile_word_interval_positive", "profile_words", "interval_days >= 0"
    )
    for suffix in ("before", "after"):
        op.alter_column("review_logs", f"degree_{suffix}", new_column_name=f"interval_{suffix}")
        op.execute(
            f"UPDATE review_logs SET interval_{suffix} = {_to_interval(f'interval_{suffix}')}"
        )


def downgrade() -> None:
    """Downgrade schema. PostgreSQL cannot remove an enum value: 'easy' stays, unused."""
    op.execute("UPDATE review_logs SET rating = 'good' WHERE rating = 'easy'")
    for suffix in ("before", "after"):
        op.execute(f"UPDATE review_logs SET interval_{suffix} = {_to_degree(f'interval_{suffix}')}")
        op.alter_column("review_logs", f"interval_{suffix}", new_column_name=f"degree_{suffix}")
    op.add_column(
        "profile_words", sa.Column("degree", sa.Integer(), server_default="0", nullable=False)
    )
    op.execute(f"UPDATE profile_words SET degree = {_to_degree('interval_days')}")
    op.alter_column("profile_words", "degree", server_default=None)
    op.drop_constraint("profile_word_interval_positive", "profile_words", type_="check")
    op.create_check_constraint(
        "profile_word_degree_range", "profile_words", "degree BETWEEN 0 AND 10"
    )
    op.drop_column("profile_words", "ease")
    op.drop_column("profile_words", "interval_days")
