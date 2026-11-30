"""Translation of base forms through the English Wiktionary (kaikki.org extraction).

spaCy and MeCab do not translate. Every English Wiktionary word has, for each of its senses,
a translation table into dozens of languages; it is used as a pivot: `chien` (fr) and `犬`
(ja) both appear in the table of the "animal" sense of `dog`, hence chien -> 犬,
chien -> dog, 犬 -> chien… for all 72 pairs, offline and under a free licence (CC BY-SA).
Senses are ranked by popularity (frequency of the English word + table size, since common
senses are translated into many more languages).
"""

import gzip
import io
import logging
import math
import re
import unicodedata
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

import orjson
from sqlalchemy import and_, delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.languages import LANGUAGES
from babylanguage.models import DictionarySense, DictionaryTerm, Lemma, Translation
from babylanguage.nlp.pipeline import zipf

log = logging.getLogger(__name__)

KAIKKI_URL = "https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl.gz"
MAX_TRANSLATIONS = 3
_CODE_ALIASES = {"no": "nb"}  # old "Norwegian" tables without the bokmål distinction
_POS = {"NOUN": "noun", "VERB": "verb", "ADJ": "adj", "ADV": "adv"}
_STRESS = {"́", "̀"}  # stress marks used by Russian dictionaries
# Translations tagged like this in Wiktionary: not something to show a learner.
_EXCLUDED_TAGS = frozenset({"vulgar", "offensive", "derogatory", "slur", "obscene"})


def normalize(word: str, lang: str) -> str:
    """Lookup form: comparable with a lemma produced by spaCy/MeCab."""
    word = unicodedata.normalize("NFC", word.strip())
    if lang == "ru":
        word = "".join(c for c in unicodedata.normalize("NFD", word) if c not in _STRESS)
        word = unicodedata.normalize("NFC", word).replace("ё", "е").replace("Ё", "Е")
    return word if lang == "ja" else word.lower()


_MARKUP = re.compile(r"\[\d+\]|\^\(\([^)]*\)\)|\^\([^)]*\)|\(please verify\)")


def clean_display(word: str) -> str:
    """Strips Wiktionary annotations ("[6] ^((please verify)) œuvre")."""
    return " ".join(_MARKUP.sub(" ", word).split())


@dataclass(slots=True)
class ParsedSense:
    en_word: str
    pos: str
    gloss: str
    weight: float
    terms: list[tuple[str, str, str]]  # (language, normalised term, display form)


def _open(source: str) -> io.TextIOBase:
    if source.startswith(("http://", "https://")):
        request = urllib.request.Request(source, headers={"User-Agent": "babylanguage"})
        raw = urllib.request.urlopen(request)  # noqa: S310 (fixed URL or provided by the admin)
    else:
        raw = Path(source).open("rb")
    if source.endswith(".gz"):
        raw = gzip.GzipFile(fileobj=raw)
    return io.TextIOWrapper(raw, encoding="utf-8")


def parse_entry(entry: dict) -> Iterator[ParsedSense]:
    if entry.get("lang_code") != "en" or not entry.get("word"):
        return
    items = list(entry.get("translations") or [])
    for sense in entry.get("senses") or []:
        items.extend(sense.get("translations") or [])
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(item.get("sense") or "", []).append(item)

    en_word = entry["word"]
    en_freq = zipf(en_word.lower(), "en")
    for gloss, group in groups.items():
        if any(tag in gloss.lower() for tag in _EXCLUDED_TAGS):  # "obscene or vulgar"
            continue
        languages = {item.get("lang_code") or item.get("code") for item in group}
        terms: list[tuple[str, str, str]] = []
        seen: set[tuple[str, str]] = set()
        for item in group:
            code = item.get("lang_code") or item.get("code") or ""
            code = _CODE_ALIASES.get(code, code)
            word = (item.get("word") or "").strip()
            if code not in LANGUAGES or code == "en" or not word or len(word) > 120:
                continue
            if _EXCLUDED_TAGS.intersection(item.get("tags") or ()):
                continue
            # The kana reading (`alt`) is not indexed: too many homophones (そう -> 僧).
            word = clean_display(word)
            key = (code, normalize(word, code))
            if word and key[1] and key not in seen:
                seen.add(key)
                terms.append((code, key[1], word))
        if not terms:
            continue
        terms.insert(0, ("en", normalize(en_word, "en"), en_word))
        weight = en_freq + math.log2(1 + len(languages))
        yield ParsedSense(en_word[:128], (entry.get("pos") or "")[:16], gloss[:512], weight, terms)


def parse_dump(source: str) -> Iterator[ParsedSense]:
    with _open(source) as lines:
        for line in lines:
            if '"translations"' not in line:  # the vast majority of lines: fast path
                continue
            yield from parse_entry(orjson.loads(line))


async def import_dictionary(db: AsyncSession, senses: Iterable[ParsedSense]) -> int:
    """Replaces the dictionary. `senses` is consumed in batches (a separate thread is advised)."""
    await db.execute(delete(DictionaryTerm))
    await db.execute(delete(DictionarySense))
    connection = await (await db.connection()).get_raw_connection()
    raw = connection.driver_connection  # asyncpg: COPY is much faster than INSERTs
    sense_id = 0
    for chunk in batched(senses, 5000):
        sense_rows, term_rows = [], []
        for sense in chunk:
            sense_id += 1
            sense_rows.append((sense_id, sense.en_word, sense.pos, sense.gloss, sense.weight))
            term_rows.extend(
                (sense_id, lang, term[:128], display[:128], position)
                for position, (lang, term, display) in enumerate(sense.terms)
            )
        await raw.copy_records_to_table(
            "dictionary_senses",
            records=sense_rows,
            columns=["id", "en_word", "pos", "gloss", "weight"],
        )
        await raw.copy_records_to_table(
            "dictionary_terms",
            records=term_rows,
            columns=["sense_id", "lang", "term", "display", "position"],
        )
    await db.execute(
        text("SELECT setval('dictionary_senses_id_seq', GREATEST(:n, 1))"), {"n": sense_id}
    )
    await db.commit()
    return sense_id


async def translate(
    db: AsyncSession, language: str, target: str, lemmas: list[tuple[int, str, str]]
) -> dict[int, str]:
    """Translations of lemmas (id, text, universal POS) from `language` into `target`."""
    by_term: dict[str, list[tuple[int, str]]] = {}
    for lemma_id, lemma_text, pos in lemmas:
        by_term.setdefault(normalize(lemma_text, language), []).append((lemma_id, pos))
    if not by_term:
        return {}

    rows = await db.execute(
        select(DictionaryTerm.term, DictionarySense.id, DictionarySense.weight)
        .add_columns(DictionarySense.pos, DictionarySense.en_word)
        .join(DictionarySense, DictionarySense.id == DictionaryTerm.sense_id)
        .where(DictionaryTerm.lang == language, DictionaryTerm.term.in_(list(by_term)))
    )
    candidates: dict[int, list[tuple[float, int, str]]] = {}
    for term, sense_id, weight, sense_pos, en_word in rows.tuples():
        for lemma_id, pos in by_term[term]:
            score = weight + (3.0 if _POS.get(pos) == sense_pos else 0.0)
            candidates.setdefault(lemma_id, []).append((score, sense_id, en_word))
    for senses in candidates.values():
        senses.sort(key=lambda s: -s[0])
        del senses[6:]

    displays: dict[int, list[str]] = {}
    if target == "en":
        for senses in candidates.values():
            for _, sense_id, en_word in senses:
                displays.setdefault(sense_id, [en_word])
    else:
        sense_ids = {s[1] for senses in candidates.values() for s in senses}
        for chunk in batched(sense_ids, 5000):
            rows = await db.execute(
                select(DictionaryTerm.sense_id, DictionaryTerm.display)
                .where(DictionaryTerm.lang == target, DictionaryTerm.sense_id.in_(chunk))
                .order_by(DictionaryTerm.sense_id, DictionaryTerm.position)
            )
            for sense_id, display in rows.tuples():
                if display not in displays.setdefault(sense_id, []):
                    displays[sense_id].append(display)

    result: dict[int, str] = {}
    for lemma_id, senses in candidates.items():
        chosen: list[str] = []
        for _, sense_id, _ in senses:
            for display in displays.get(sense_id, []):
                if display.casefold() not in {c.casefold() for c in chosen}:
                    chosen.append(display)
        if chosen:
            result[lemma_id] = ", ".join(chosen[:MAX_TRANSLATIONS])[:255]
    return result


async def fill_translations(
    db: AsyncSession,
    language: str,
    target: str,
    lemma_ids: Iterable[int] | None = None,
    *,
    overwrite: bool = False,
) -> int:
    """Computes and stores missing translations (or all of them with `overwrite`)."""
    stmt = select(Lemma.id, Lemma.text, Lemma.pos).where(Lemma.language_code == language)
    if lemma_ids is not None:
        stmt = stmt.where(Lemma.id.in_(list(lemma_ids)))
    if not overwrite:
        stmt = stmt.outerjoin(
            Translation,
            and_(Translation.lemma_id == Lemma.id, Translation.target_lang == target),
        ).where(Translation.id.is_(None))
    lemmas = (await db.execute(stmt)).tuples().all()
    written = 0
    for chunk in batched(lemmas, 2000):
        found = await translate(db, language, target, list(chunk))
        if not found:
            continue
        stmt = insert(Translation).values(
            [{"lemma_id": lid, "target_lang": target, "text": t} for lid, t in found.items()]
        )
        await db.execute(
            stmt.on_conflict_do_update(
                index_elements=[Translation.lemma_id, Translation.target_lang],
                set_={"text": stmt.excluded.text},
            )
        )
        written += len(found)
    await db.commit()
    return written


async def dictionary_available(db: AsyncSession) -> bool:
    return await db.scalar(select(DictionarySense.id).limit(1)) is not None
