from collections.abc import Iterable
from itertools import batched

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import Lemma
from babylanguage.nlp.pipeline import zipf
from babylanguage.nlp.rules import Word


async def upsert_lemmas(
    db: AsyncSession,
    language: str,
    words: Iterable[Word],
    *,
    frequencies: dict[str, float] | None = None,
) -> dict[str, int]:
    """Creates missing lemmas and returns {text: id}. `frequencies` (zipf) overrides the
    wordfreq frequency of the lemma itself (used by the seed, which sums inflected forms)."""
    words = list(words)
    ids: dict[str, int] = {}
    for chunk in batched(words, 2000):
        stmt = insert(Lemma).values(
            [
                {
                    "language_code": language,
                    "text": w.lemma,
                    "pos": w.pos,
                    "reading": w.reading,
                    "zipf": (frequencies or {}).get(w.lemma, zipf(w.lemma, language)),
                }
                for w in chunk
            ]
        )
        if frequencies is not None:
            stmt = stmt.on_conflict_do_update(
                index_elements=[Lemma.language_code, Lemma.text],
                set_={"zipf": stmt.excluded.zipf},
            )
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=[Lemma.language_code, Lemma.text])
        await db.execute(stmt)
        rows = await db.execute(
            select(Lemma.text, Lemma.id).where(
                Lemma.language_code == language, Lemma.text.in_([w.lemma for w in chunk])
            )
        )
        ids.update(dict(rows.tuples().all()))
    return ids
