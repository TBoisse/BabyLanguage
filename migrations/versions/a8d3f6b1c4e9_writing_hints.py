"""writing exercise: number of words already in place, per sentence

Revision ID: a8d3f6b1c4e9
Revises: f7c2e5a9d3b8
Create Date: 2026-12-29 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a8d3f6b1c4e9"
down_revision: str | Sequence[str] | None = "f7c2e5a9d3b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Sentences of the running programs start with every hint."""
    op.add_column(
        "program_items", sa.Column("hints", sa.Integer(), server_default="4", nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("program_items", "hints")
