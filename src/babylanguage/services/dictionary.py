"""Translation of base forms through the English Wiktionary (kaikki.org extraction).

spaCy and MeCab do not translate. Every English Wiktionary word has, for each of its senses,
a translation table into dozens of languages; it is used as a pivot: `chien` (fr) and `犬`
(ja) both appear in the table of the "animal" sense of `dog`, hence chien -> 犬,
chien -> dog, 犬 -> chien… for all 72 pairs, offline and under a free licence (CC BY-SA).
Senses are ranked by popularity (frequency of the English word + table size, since common
senses are translated into many more languages).

The same dump gives the place gazetteer (`place_names`): English entries filed under city or
country categories ("Cities in Russia", "National capitals"…) and the capitalised names in
their translation tables (Moscow -> Moscou, Moscú, Москва, モスクワ…).
"""

import gzip
import io
import logging
import math
import re
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import batched, chain
from pathlib import Path

import orjson
from sqlalchemy import and_, delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from babylanguage.languages import LANGUAGES
from babylanguage.models import DictionarySense, DictionaryTerm, Lemma, PlaceName, Translation
from babylanguage.nlp.normalize import canonical, normalize
from babylanguage.nlp.pipeline import zipf

log = logging.getLogger(__name__)

KAIKKI_URL = "https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl.gz"
MAX_TRANSLATIONS = 3
# A word only translated inside a fixed phrase (acerca de, debido a, depender de): the phrase
# translation is used when no direct sense has one.
_PHRASE_PARTICLES = ("de", "a", "en", "con", "por", "que", "se")
_CODE_ALIASES = {"no": "nb"}  # old "Norwegian" tables without the bokmål distinction
_POS = {"NOUN": "noun", "VERB": "verb", "ADJ": "adj", "ADV": "adv", "PROPN": "name"}
# Translations tagged like this in Wiktionary: not something to show a learner.
_EXCLUDED_TAGS = frozenset({"vulgar", "offensive", "derogatory", "slur", "obscene"})


__all__ = ["normalize"]  # re-exported: historical import path

# Wiktionary categories of cities and countries ("Cities in Russia", "Countries in Europe",
# "National capitals", "Provincial capitals in Spain"…). Villages, rivers, regions are left out.
_PLACE_CATEGORY = re.compile(r"^(Countries|Cities|Towns|Megacities)\b|\bcapitals\b|^Capital cities")
# Translation tables are labelled by sense ("capital of France", "male given name"). kaikki
# often attaches a table to the wrong sense (Berlin's to the state, New York's to the state),
# so tables are judged by their label, not by the sense holding them.
_PLACE_GLOSS = re.compile(
    r"\b(country|countries|city|cities|capital|town|state|kingdom|republic|nation|"
    r"municipality|commune|port|metropolis)\b",
    re.I,
)
_NOT_PLACE_GLOSS = re.compile(
    r"\b(given|surname|names?|month|prophet|prophetess|prince|princess|queen|king|emperor|"
    r"gods?|goddess|deity|mythology|biblical|saint|person|character|asteroid|planet|"
    r"typeface|protocol|government|university|army|team|club|company|attributive|adjective|"
    r"demonym|inhabitants?|language|lake|river|mountain|island|archipelago|sea|ocean)\b",
    re.I,
)
_PERSON_CATEGORY = re.compile(r"given names|surnames")
# Leading article of some translations ("le Japon", "o Brasil").
_ARTICLE = re.compile(
    r"^(le|la|les|l'|el|los|las|il|lo|gli|i|o|a|os|as|η|ο|το|οι|τα)\s*(?=[^\W\d_])", re.I
)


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


@dataclass(slots=True, frozen=True)
class ParsedPlace:
    lang: str
    key: str  # normalised lookup form
    lemma: str  # stored base form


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


def _categories(sense: dict) -> Iterator[str]:
    for category in sense.get("categories") or ():
        yield category.get("name", "") if isinstance(category, dict) else category


def _is_place_gloss(gloss: str, person: bool) -> bool:
    if _PLACE_GLOSS.search(gloss):
        return True
    return not person and not _NOT_PLACE_GLOSS.search(gloss)


def parse_places(entry: dict) -> Iterator[ParsedPlace]:
    """City/country names of an English entry filed under a city/country category, in every
    supported language. The same entry often mixes a given name and a small town ("Anna":
    Анна translates the given name, not Anna, Illinois): tables labelled as something else
    than a place are skipped, and only capitalised forms are kept ("impero romano" in the
    table of Rome), without a leading article ("le Japon")."""
    if entry.get("lang_code") != "en" or entry.get("pos") != "name" or not entry.get("word"):
        return
    senses = entry.get("senses") or []
    if not any(_PLACE_CATEGORY.search(c) for s in senses for c in _categories(s)):
        return
    # Entry that is also a given name or a surname: only tables explicitly about a place.
    person = any(_PERSON_CATEGORY.search(c) for s in senses for c in _categories(s))
    items = [
        item
        for item in chain(
            entry.get("translations") or [], *(s.get("translations") or [] for s in senses)
        )
        if _is_place_gloss(item.get("sense") or "", person)
    ]
    places: list[ParsedPlace] = []
    for item in items:
        code = item.get("lang_code") or item.get("code") or ""
        code = _CODE_ALIASES.get(code, code)
        word = canonical(clean_display(item.get("word") or ""), code)
        if word[:1].islower():
            word = _ARTICLE.sub("", word, count=1)
        if code not in LANGUAGES or code == "en" or not word or len(word) > 64:
            continue
        if len(word.split()) > 4 or (code != "ja" and not word[0].isupper()):
            continue
        places.append(ParsedPlace(code, normalize(word, code), word))
    # Untranslated places are minor ones, too often homonyms of a given name or a month.
    if places:
        yield ParsedPlace("en", normalize(entry["word"], "en"), entry["word"])
        yield from places


def parse_dump(source: str) -> Iterator[ParsedSense | ParsedPlace]:
    with _open(source) as lines:
        for line in lines:
            if '"translations"' not in line:  # the vast majority of lines: fast path
                continue
            entry = orjson.loads(line)
            yield from parse_entry(entry)
            yield from parse_places(entry)


async def import_dictionary(db: AsyncSession, items: Iterable[ParsedSense | ParsedPlace]) -> int:
    """Replaces the dictionary and the place gazetteer. `items` is consumed in batches (a
    separate thread is advised)."""
    await db.execute(delete(DictionaryTerm))
    await db.execute(delete(DictionarySense))
    await db.execute(delete(PlaceName))
    connection = await (await db.connection()).get_raw_connection()
    raw = connection.driver_connection  # asyncpg: COPY is much faster than INSERTs
    sense_id = 0
    places: dict[tuple[str, str], str] = {}  # first spelling wins (small: a few thousand)
    for chunk in batched(items, 5000):
        sense_rows, term_rows = [], []
        for sense in chunk:
            if isinstance(sense, ParsedPlace):
                places.setdefault((sense.lang, sense.key[:128]), sense.lemma[:128])
                continue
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
    await raw.copy_records_to_table(
        "place_names",
        records=[(lang, key, lemma) for (lang, key), lemma in places.items()],
        columns=["language_code", "key", "lemma"],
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
    phrases: dict[str, list[tuple[int, str]]] = {}
    for lemma_id, lemma_text, pos in lemmas:
        term = normalize(lemma_text, language)
        by_term.setdefault(term, []).append((lemma_id, pos))
        for particle in _PHRASE_PARTICLES:
            phrases.setdefault(f"{term} {particle}", []).append((lemma_id, pos))
    if not by_term:
        return {}

    rows = await db.execute(
        select(DictionaryTerm.term, DictionarySense.id, DictionarySense.weight)
        .add_columns(DictionarySense.pos, DictionarySense.en_word)
        .join(DictionarySense, DictionarySense.id == DictionaryTerm.sense_id)
        .where(
            DictionaryTerm.lang == language,
            DictionaryTerm.term.in_([*by_term, *phrases]),
        )
    )
    # lemma id -> ([direct senses], [phrase senses]), each (score, sense id, English word)
    candidates: dict[int, tuple[list, list]] = {}
    for term, sense_id, weight, sense_pos, en_word in rows.tuples():
        phrase = term not in by_term
        for lemma_id, pos in (phrases if phrase else by_term)[term]:
            score = weight + (3.0 if _POS.get(pos) == sense_pos else 0.0)
            candidates.setdefault(lemma_id, ([], []))[phrase].append((score, sense_id, en_word))
    for groups in candidates.values():
        for senses in groups:
            senses.sort(key=lambda s: -s[0])
            del senses[6:]

    displays: dict[int, list[str]] = {}
    if target == "en":
        for groups in candidates.values():
            for _, sense_id, en_word in chain(*groups):
                displays.setdefault(sense_id, [en_word])
    else:
        sense_ids = {s[1] for groups in candidates.values() for s in chain(*groups)}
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
    for lemma_id, groups in candidates.items():
        # Phrase senses only when no direct sense is translated (acerca -> "à propos de").
        for senses in groups:
            chosen: list[str] = []
            for _, sense_id, _ in senses:
                for display in displays.get(sense_id, []):
                    if display.casefold() not in {c.casefold() for c in chosen}:
                        chosen.append(display)
            if chosen:
                result[lemma_id] = ", ".join(chosen[:MAX_TRANSLATIONS])[:255]
                break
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
