"""one-month training program

Revision ID: 8d2f4b6a1c3e
Revises: 430873cd21e3
Create Date: 2026-12-28 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8d2f4b6a1c3e"
down_revision: str | Sequence[str] | None = "430873cd21e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PARTS = ("vocabulary", "reading", "listening", "speaking", "writing")


def upgrade() -> None:
    """Upgrade schema."""
    for part in _PARTS:
        op.add_column(
            "profiles",
            sa.Column(f"train_{part}", sa.Boolean(), server_default=sa.true(), nullable=False),
        )
    op.create_table(
        "programs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id"),
    )
    op.create_table(
        "program_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("program_id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("reading", "listening", "speaking", "writing", name="exercise_kind"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("extraction_id", sa.Integer(), nullable=True),
        sa.Column("sentence", sa.Text(), nullable=True),
        sa.Column("gap_start", sa.Integer(), nullable=True),
        sa.Column("gap_end", sa.Integer(), nullable=True),
        sa.Column("lemma_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["extraction_id"], ["extractions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lemma_id"], ["lemmas.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("program_id", "kind", "position"),
    )
    op.create_index("ix_program_items_extraction_id", "program_items", ["extraction_id"])
    op.create_index("ix_program_items_lemma_id", "program_items", ["lemma_id"])
    op.create_table(
        "program_passes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["program_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "number"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("program_passes")
    op.drop_table("program_items")
    op.drop_table("programs")
    op.execute("DROP TYPE exercise_kind")
    for part in _PARTS:
        op.drop_column("profiles", f"train_{part}")
