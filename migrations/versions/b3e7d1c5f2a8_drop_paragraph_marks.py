"""texts: remove the "+/-" at the start of the paragraphs (new texts: `drop_paragraph_marks`)

Revision ID: b3e7d1c5f2a8
Revises: a8d3f6b1c4e9
Create Date: 2026-12-30 11:00:00.000000

"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = "b3e7d1c5f2a8"
down_revision: str | Sequence[str] | None = "a8d3f6b1c4e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MARK = re.compile(r"^[^\S\n]*\+/-(?!\s*\d)[^\S\n]*", re.MULTILINE)


def _clean_segments(segments: list) -> list:
    """Same removal in the annotated text: the mark is found in the whole text, since it may be
    cut from its line break or from the next word by the segments."""
    text = "".join(part for part, _ in segments)
    dropped = {i for m in MARK.finditer(text) for i in range(*m.span())}
    result, start = [], 0
    for part, lemma_id in segments:
        kept = "".join(c for i, c in enumerate(part, start) if i not in dropped)
        start += len(part)
        if kept:
            result.append([kept, lemma_id])
    return result


def upgrade() -> None:
    """Upgrade data: texts, annotated texts and sentences of the running programs."""
    db = op.get_bind()
    extractions = sa.table(
        "extractions",
        sa.column("id", sa.Integer),
        sa.column("source_text", sa.Text),
        sa.column("segments", JSONB(none_as_null=True)),
    )
    query = sa.select(extractions).where(extractions.c.source_text.contains("+/-"))
    for row in db.execute(query).all():
        db.execute(
            extractions.update()
            .where(extractions.c.id == row.id)
            .values(
                source_text=MARK.sub("", row.source_text),
                segments=_clean_segments(row.segments) if row.segments else row.segments,
            )
        )
    items = sa.table("program_items", sa.column("id", sa.Integer), sa.column("sentence", sa.Text))
    for row in db.execute(sa.select(items).where(items.c.sentence.startswith("+/-"))).all():
        db.execute(
            items.update().where(items.c.id == row.id).values(sentence=MARK.sub("", row.sentence))
        )


def downgrade() -> None:
    """Nothing to restore: the marks carried no information."""
