"""days on which the training was done (planning)

Revision ID: c4f8a2e6d9b1
Revises: b3e7d1c5f2a8
Create Date: 2026-12-30 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4f8a2e6d9b1"
down_revision: str | Sequence[str] | None = "b3e7d1c5f2a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "training_days",
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("complete", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("profile_id", "day"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("training_days")
