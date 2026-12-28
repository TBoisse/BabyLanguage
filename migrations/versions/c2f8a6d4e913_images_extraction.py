"""extraction from images

Revision ID: c2f8a6d4e913
Revises: b7e3d5c1f0a2
Create Date: 2026-12-28 20:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2f8a6d4e913"
down_revision: str | Sequence[str] | None = "b7e3d5c1f0a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE source_type ADD VALUE 'images'")


def downgrade() -> None:
    """Downgrade schema (extractions from images become texts: only their text is stored)."""
    op.execute("ALTER TYPE source_type RENAME TO source_type_old")
    op.execute("CREATE TYPE source_type AS ENUM ('text', 'youtube', 'video')")
    op.execute(
        "ALTER TABLE extractions ALTER COLUMN source_type TYPE source_type USING "
        "(CASE source_type::text WHEN 'images' THEN 'text' ELSE source_type::text END)::source_type"
    )
    op.execute("DROP TYPE source_type_old")
