"""writing exercise: words to put in order instead of blanks to fill

Revision ID: f7c2e5a9d3b8
Revises: e6b1d4f8c2a7
Create Date: 2026-12-29 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f7c2e5a9d3b8"
down_revision: str | Sequence[str] | None = "e6b1d4f8c2a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Running programs keep their sentences and progress."""
    op.drop_table("program_blanks")


def downgrade() -> None:
    """Downgrade schema (the blanks are lost: the program has to be started again)."""
    op.create_table(
        "program_blanks",
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("start", sa.Integer(), nullable=False),
        sa.Column("end", sa.Integer(), nullable=False),
        sa.Column("lemma_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["item_id"], ["program_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lemma_id"], ["lemmas.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("item_id", "start"),
    )
    op.create_index("ix_program_blanks_lemma_id", "program_blanks", ["lemma_id"])
