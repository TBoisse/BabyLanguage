"""place names

Revision ID: c64d6cc3bc75
Revises: 3b7e1f2a9c4d
Create Date: 2026-12-01 22:32:13.182079

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c64d6cc3bc75'
down_revision: Union[str, Sequence[str], None] = '3b7e1f2a9c4d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "place_names",
        sa.Column("language_code", sa.String(length=8), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("lemma", sa.String(length=128), nullable=False),
        sa.PrimaryKeyConstraint("language_code", "key"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("place_names")
