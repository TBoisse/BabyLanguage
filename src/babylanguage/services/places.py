"""Place gazetteer (`place_names`) kept in memory, per language, for the NLP pipeline."""

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import PlaceName

# Reloaded periodically: the `dictionary` command runs in another process.
_TTL_SECONDS = 600
_cache: dict[str, tuple[float, dict[str, str]]] = {}


async def place_names(db: AsyncSession, language: str) -> dict[str, str]:
    """{normalised key: stored lemma} of the cities and countries of `language`."""
    cached = _cache.get(language)
    if cached and time.monotonic() - cached[0] < _TTL_SECONDS:
        return cached[1]
    rows = await db.execute(
        select(PlaceName.key, PlaceName.lemma).where(PlaceName.language_code == language)
    )
    names = dict(rows.tuples().all())
    _cache[language] = (time.monotonic(), names)
    return names
