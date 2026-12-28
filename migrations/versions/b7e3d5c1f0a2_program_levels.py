"""training program: levels, several blanks per sentence

Revision ID: b7e3d5c1f0a2
Revises: a41c7e9d2b58
Create Date: 2026-12-28 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e3d5c1f0a2"
down_revision: str | Sequence[str] | None = "a41c7e9d2b58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LEVEL = sa.Enum("easy", "medium", "hard", name="program_level")


def upgrade() -> None:
    """Upgrade schema."""
    _LEVEL.create(op.get_bind())
    # Programs already started keep their texts, sentences and progress, at the easy pace.
    op.add_column("programs", sa.Column("level", _LEVEL, server_default="easy", nullable=False))
    op.alter_column("programs", "level", server_default=None)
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
    op.execute(
        """INSERT INTO program_blanks (item_id, start, "end", lemma_id)
        SELECT id, gap_start, gap_end, lemma_id FROM program_items
        WHERE gap_start IS NOT NULL"""
    )
    op.drop_index("ix_program_items_lemma_id", table_name="program_items")
    for column in ("lemma_id", "gap_end", "gap_start"):
        op.drop_column("program_items", column)


def downgrade() -> None:
    """Downgrade schema (only the first blank of each sentence is kept)."""
    op.add_column("program_items", sa.Column("gap_start", sa.Integer(), nullable=True))
    op.add_column("program_items", sa.Column("gap_end", sa.Integer(), nullable=True))
    op.add_column("program_items", sa.Column("lemma_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "program_items_lemma_id_fkey",
        "program_items",
        "lemmas",
        ["lemma_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_program_items_lemma_id", "program_items", ["lemma_id"])
    op.execute(
        """UPDATE program_items SET gap_start = b.start, gap_end = b."end", lemma_id = b.lemma_id
        FROM (SELECT DISTINCT ON (item_id) * FROM program_blanks ORDER BY item_id, start) b
        WHERE b.item_id = program_items.id"""
    )
    op.drop_table("program_blanks")
    op.drop_column("programs", "level")
    _LEVEL.drop(op.get_bind())
