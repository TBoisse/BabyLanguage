"""Words of a language known to the dictionary (Wiktionary), kept in memory for the NLP
pipeline: it tells a real word from a lemmatiser invention or a missing accent (campana is a
word, tambien is not)."""

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import DictionarySense, DictionaryTerm
from babylanguage.nlp.lexicon import Lexicon

# Reloaded periodically: the `dictionary` command runs in another process.
_TTL_SECONDS = 600
_cache: dict[str, tuple[float, Lexicon]] = {}


async def known_words(db: AsyncSession, language: str) -> Lexicon:
    """Normalised terms of `language` in the dictionary (proper names excluded), and those
    of verb and adjective senses."""
    cached = _cache.get(language)
    if cached and time.monotonic() - cached[0] < _TTL_SECONDS:
        return cached[1]
    rows = await db.execute(
        select(DictionaryTerm.term, DictionarySense.pos)
        .join(DictionarySense, DictionarySense.id == DictionaryTerm.sense_id)
        .where(DictionaryTerm.lang == language, DictionarySense.pos != "name")
        .distinct()
    )
    words: set[str] = set()
    by_pos: dict[str, set[str]] = {"verb": set(), "adj": set()}
    for term, pos in rows.tuples():
        words.add(term)
        if pos in by_pos:
            by_pos[pos].add(term)
    lexicon = Lexicon(frozenset(words), frozenset(by_pos["verb"]), frozenset(by_pos["adj"]))
    _cache[language] = (time.monotonic(), lexicon)
    return lexicon
