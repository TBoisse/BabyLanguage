"""learning steps: words seen several times within a day (Anki)

Revision ID: d5a9c3e7b1f4
Revises: c2f8a6d4e913
Create Date: 2026-12-29 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5a9c3e7b1f4"
down_revision: str | Sequence[str] | None = "c2f8a6d4e913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "profile_words", sa.Column("steps_left", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("study_items", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("study_items", "due_at")
    op.drop_column("profile_words", "steps_left")
