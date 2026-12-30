"""Texts offered in the library of a new learner (`samples/<language>.txt`): three per language,
level A2, about 200 words. They are not extracted until the user asks, and are stored nowhere
before that: a profile only keeps the ones it is done with (extracted or deleted)."""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.models import Profile
from babylanguage.nlp.exercises import word_count

LEVEL = "A2"
_DIRECTORY = Path(__file__).parent.parent / "samples"
_HEADER = re.compile(r"^# (\w+): (.+)$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Sample:
    key: str  # stored in `Profile.samples_done`: never renamed
    title: str
    text: str
    words: int


@cache
def samples(code: str) -> tuple[Sample, ...]:
    _, *parts = _HEADER.split((_DIRECTORY / f"{code}.txt").read_text(encoding="utf-8"))
    return tuple(
        Sample(key, title, text.strip(), word_count(text, code))
        for key, title, text in zip(parts[::3], parts[1::3], parts[2::3], strict=True)
    )


def offered(profile: Profile) -> list[Sample]:
    """Neither extracted nor deleted yet in this profile."""
    return [s for s in samples(profile.source_lang) if s.key not in profile.samples_done]


async def mark_done(db: AsyncSession, profile: Profile, key: str) -> None:
    if key not in profile.samples_done:
        profile.samples_done = [*profile.samples_done, key]
        await db.commit()
