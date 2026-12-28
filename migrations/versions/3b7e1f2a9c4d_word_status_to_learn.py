"""learning cycle: "to_learn" status, reviews of words "en cours", learned words left out

Revision ID: 3b7e1f2a9c4d
Revises: ca6914a8e18a
Create Date: 2026-11-30 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3b7e1f2a9c4d"
down_revision: Union[str, Sequence[str], None] = "ca6914a8e18a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # A new enum value cannot be used in the transaction that adds it.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE word_status ADD VALUE IF NOT EXISTS 'to_learn' BEFORE 'learning'")
    # Cards: reviews of words "en cours" (quota n) and new words "à apprendre" (quota m).
    op.execute("ALTER TYPE study_kind RENAME VALUE 'known' TO 'review'")
    op.execute("ALTER TYPE study_kind RENAME VALUE 'learning' TO 'new'")
    # "Learning" words never reviewed become "to learn"; the others are due for review.
    op.execute(
        "UPDATE profile_words SET status = 'to_learn', degree = 0, due_on = NULL "
        "WHERE status = 'learning' AND last_reviewed_at IS NULL"
    )
    op.execute(
        "UPDATE profile_words SET due_on = CURRENT_DATE "
        "WHERE status = 'learning' AND due_on IS NULL"
    )
    # Learned words leave the review cycle.
    op.execute("UPDATE profile_words SET due_on = NULL WHERE status = 'known'")


def downgrade() -> None:
    """Downgrade schema (PostgreSQL cannot drop an enum value: "to_learn" stays in the type)."""
    op.execute("UPDATE profile_words SET status = 'learning' WHERE status = 'to_learn'")
    op.execute("ALTER TYPE study_kind RENAME VALUE 'new' TO 'learning'")
    op.execute("ALTER TYPE study_kind RENAME VALUE 'review' TO 'known'")
