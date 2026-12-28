"""extraction title chosen by the user

Revision ID: 430873cd21e3
Revises: c64d6cc3bc75
Create Date: 2026-12-02 07:46:57.216625

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '430873cd21e3'
down_revision: Union[str, Sequence[str], None] = 'c64d6cc3bc75'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("extractions", "title", existing_type=sa.String(length=255), nullable=True)
    # Existing titles were generated (excerpt, URL, file name): now computed on display.
    op.execute("UPDATE extractions SET title = NULL")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "UPDATE extractions SET title = COALESCE(title, file_name, source_url, "
        "LEFT(COALESCE(source_text, ''), 80))"
    )
    op.alter_column("extractions", "title", existing_type=sa.String(length=255), nullable=False)
