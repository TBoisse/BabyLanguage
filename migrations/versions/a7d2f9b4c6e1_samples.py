"""texts offered in the library: the ones a profile is done with

Revision ID: a7d2f9b4c6e1
Revises: c4f8a2e6d9b1
Create Date: 2026-12-30 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a7d2f9b4c6e1"
down_revision: str | Sequence[str] | None = "c4f8a2e6d9b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "profiles",
        sa.Column("samples_done", postgresql.JSONB(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("profiles", "samples_done")
