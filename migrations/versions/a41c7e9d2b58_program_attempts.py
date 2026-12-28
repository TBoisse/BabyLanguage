"""training program: limited attempts and listens

Revision ID: a41c7e9d2b58
Revises: 8d2f4b6a1c3e
Create Date: 2026-12-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a41c7e9d2b58"
down_revision: str | Sequence[str] | None = "8d2f4b6a1c3e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    for column in ("attempts", "listens"):
        op.add_column(
            "program_items", sa.Column(column, sa.Integer(), server_default="0", nullable=False)
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("program_items", "listens")
    op.drop_column("program_items", "attempts")
