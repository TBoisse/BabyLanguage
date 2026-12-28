"""Text -> annotated segments -> counted base forms.

`analyze` splits a text into segments that, joined back together, give exactly the original
text: each segment is either a vocabulary word (with its base form) or neutral text
(punctuation, particles, passages in another language…). Words made of several tokens form
a single segment ("a mangé" -> manger, 飲んでいる -> 飲む).

Synchronous and expensive functions: call them through `asyncio.to_thread` from async code.
"""

import math
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from functools import cache

import spacy
from spacy.language import Language as SpacyLanguage
from wordfreq import get_frequency_dict, word_frequency

from babylanguage.languages import get_language
from babylanguage.nlp import japanese, spanish
from babylanguage.nlp.detection import language_spans
from babylanguage.nlp.lexicon import Lexicon
from babylanguage.nlp.normalize import normalize
from babylanguage.nlp.rules import RuleContext, Word, apply_rules

_CHUNK_CHARS = 4000
# Longest place name looked up: 4 words and the spaces/hyphens between them.
_MAX_PLACE_UNITS = 7
_SENTENCE_END = re.compile(r"(?<=[.!?。！？\n])")


@dataclass(frozen=True, slots=True)
class Unit:
    """Raw lexical unit, before rules are applied."""

    text: str
    lemma: str | None
    pos: str


@dataclass(frozen=True, slots=True)
class Segment:
    text: str
    lemma: str | None = None  # None: not a vocabulary word
    pos: str | None = None
    reading: str | None = None


@dataclass
class ExtractionResult:
    segments: list[Segment] = field(default_factory=list)
    counts: Counter[str] = field(default_factory=Counter)  # lemma -> occurrences in the source
    words: dict[str, Word] = field(default_factory=dict)  # lemma -> first Word encountered


@cache
def get_nlp(code: str) -> SpacyLanguage:
    model = get_language(code).spacy_model
    if model is None:
        raise ValueError(f"Pas de modèle spaCy pour {code}")
    return spacy.load(model, exclude=["ner", "parser"])


@cache
def _frequencies(code: str) -> dict[str, float]:
    return get_frequency_dict(code)


_FINAL_SIGMA = re.compile(r"ς")
_MEDIAL_SIGMA_AT_END = re.compile(r"σ\b")


def wordfreq_key(word: str, code: str) -> str:
    """wordfreq writes Greek without final sigma ("τουσ"): matching lookup key."""
    return _FINAL_SIGMA.sub("σ", word) if code == "el" else word


def from_wordfreq(form: str, code: str) -> str:
    """wordfreq form -> actual spelling (final sigma in Greek)."""
    return _MEDIAL_SIGMA_AT_END.sub("ς", form) if code == "el" else form


def zipf(lemma: str, code: str) -> float:
    """Frequency of the word in the language (Zipf scale, 0 when unknown). wordfreq keys are
    lowercase ("París" -> "parís"); multi-word place names ("Nueva York", "États-Unis") are combined by
    wordfreq itself (not for Japanese: it would need MeCab-unidic)."""
    key = wordfreq_key(lemma.lower(), code)
    freq = _frequencies(code).get(key, 0.0)
    if not freq and code != "ja" and not key.isalpha():
        freq = word_frequency(key, code)
    return round(math.log10(freq) + 9, 3) if freq > 0 else 0.0


def lemma_reading(lemma: str, code: str) -> str | None:
    return japanese.reading(lemma) if code == "ja" else None


def _chunks(text: str) -> Iterator[str]:
    """Reasonably sized chunks for spaCy, without losing a single character."""
    buffer = ""
    for piece in _SENTENCE_END.split(text):
        while len(piece) > _CHUNK_CHARS:
            if buffer:
                yield buffer
                buffer = ""
            yield piece[:_CHUNK_CHARS]
            piece = piece[_CHUNK_CHARS:]
        if len(buffer) + len(piece) > _CHUNK_CHARS and buffer:
            yield buffer
            buffer = ""
        buffer += piece
    if buffer:
        yield buffer


def _token_analyses(
    tokens: list, code: str, nlp: SpacyLanguage, lexicon: Lexicon | None = None
) -> list[tuple[str, str]]:
    """(lemma, part of speech) of each token, with the per-language corrections that must
    happen before grouping (a corrected auxiliary must still be grouped with its verb)."""
    analyses = [(t.lemma_ or t.text, t.pos_) for t in tokens]
    if code == "es":
        frequency = lambda w: zipf(w, code)  # noqa: E731
        # A single word (frequency list): no context, the tagger guesses.
        isolated = sum(not t.is_space and not t.is_punct for t in tokens) == 1
        for i, token in enumerate(tokens):
            lemma = spanish.vosotros_lemma(token, nlp, frequency)
            if lemma is not None:
                pos = "AUX" if lemma in spanish.AUXILIARIES else "VERB"
                analyses[i] = (lemma, pos)
            lemma, pos = analyses[i]
            fixed = spanish.corrected_lemma(
                token.text, lemma, pos, nlp, frequency, isolated=isolated, lexicon=lexicon
            )
            # No valid lemma: not a vocabulary word (dropped by `keep_content_words`).
            analyses[i] = (fixed, pos) if fixed is not None else (lemma, "X")
    return analyses


def _spacy_units(text: str, code: str, lexicon: Lexicon | None = None) -> Iterator[Unit]:
    """Same idea as for Japanese: auxiliaries right before a verb form a single unit with
    the verb ("a mangé", "has been eating", "έχω φάει")."""
    nlp = get_nlp(code)
    for doc in nlp.pipe(_chunks(text), batch_size=16):
        tokens = list(doc)
        analyses = _token_analyses(tokens, code, nlp, lexicon)
        pos = [p for _lemma, p in analyses]
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if token.is_space:
                yield Unit(token.text_with_ws, None, "SPACE")
                i += 1
                continue
            end = i
            if pos[i] == "AUX":
                j = i
                while j + 1 < len(tokens) and pos[j] == "AUX":
                    j += 1
                if pos[j] == "VERB" and j > i:
                    end = j
            head = tokens[end]
            text_ = "".join(t.text_with_ws for t in tokens[i:end]) + head.text
            if token.is_punct or head.is_punct:
                yield Unit(text_, None, "PUNCT")
            else:
                yield Unit(text_, *analyses[end])
            if head.whitespace_:
                yield Unit(head.whitespace_, None, "SPACE")
            i = end + 1


def units(text: str, code: str, lexicon: Lexicon | None = None) -> Iterator[Unit]:
    if code == "ja":
        for u in japanese.units(text):
            yield Unit(u.text, u.lemma, u.pos)
    else:
        yield from _spacy_units(text, code, lexicon)


def _capitalised(text: str) -> bool:
    """Starts with a capital letter, or with a character without case (Japanese)."""
    return bool(text) and not text[0].islower()


def _match_place(
    found: list[Unit], i: int, places: Mapping[str, str], code: str
) -> tuple[int, str] | None:
    """Longest city/country name starting at `found[i]`: (index of its last unit, stored
    lemma). Compared on the surface form ("San Petersburgo") and on the lemmas (Москве ->
    москва). The name must start and end with a capital ("Río de Janeiro") and contain a
    proper noun, so "Nice to meet you" or a capitalised common noun is not a place."""
    if found[i].lemma is None or not _capitalised(found[i].text):
        return None
    best = None
    surface = lemmas = ""
    has_proper_noun = False
    for j in range(i, min(len(found), i + _MAX_PLACE_UNITS)):
        unit = found[j]
        if "\n" in unit.text:
            break
        surface += unit.text
        lemmas += unit.text if unit.lemma is None else unit.lemma
        if unit.lemma is None:  # space or hyphen: cannot end a name
            continue
        has_proper_noun |= unit.pos == "PROPN"
        if not has_proper_noun or not _capitalised(unit.text):
            continue
        lemma = places.get(normalize(surface, code)) or places.get(normalize(lemmas, code))
        if lemma is not None:
            best = (j, lemma)
    return best


def analyze(
    text: str,
    source: str,
    target: str,
    places: Mapping[str, str] | None = None,
    lexicon: Lexicon | None = None,
) -> ExtractionResult:
    """Raises WrongLanguageError when the text is not mostly in the source language.
    Passages in another language become neutral segments. `places` ({normalised key:
    lemma}, see `services.places`): cities and countries counted as words. `lexicon`: words
    of the dictionary (see `services.lexicon`), used by the lemma corrections."""
    ctx = RuleContext(source, target)
    result = ExtractionResult()
    prev: Unit | None = None
    for start, end, in_source in language_spans(text, source):
        part = text[start:end]
        if not in_source:
            result.segments.append(Segment(part))
            continue
        found = list(units(part, source, lexicon))
        i = 0
        while i < len(found):
            unit = found[i]
            i += 1
            if unit.lemma is None:
                result.segments.append(Segment(unit.text, pos=unit.pos))
                continue
            place = _match_place(found, i - 1, places, source) if places else None
            if place is not None:
                last, lemma = place
                surface = "".join(u.text for u in found[i - 1 : last + 1])
                unit = Unit(surface, lemma, "PROPN")
                i = last + 1
            word = apply_rules(
                Word(
                    text=unit.text,
                    lemma=unit.lemma,
                    pos=unit.pos,
                    prev_lemma=prev.lemma if prev else None,
                    prev_pos=prev.pos if prev else None,
                    place=place is not None,
                ),
                ctx,
            )
            prev = unit
            if word is None:
                result.segments.append(Segment(unit.text, pos=unit.pos))
                continue
            if word.lemma not in result.words:
                word = word.with_(reading=word.reading or lemma_reading(word.lemma, source))
                result.words[word.lemma] = word
            result.counts[word.lemma] += 1
            result.segments.append(
                Segment(unit.text, word.lemma, word.pos, result.words[word.lemma].reading)
            )
    return result


def extract_words(
    text: str,
    source: str,
    target: str,
    places: Mapping[str, str] | None = None,
    lexicon: Lexicon | None = None,
) -> ExtractionResult:
    return analyze(text, source, target, places, lexicon)


def analyze_form(
    form: str, code: str, ctx: RuleContext, lexicon: Lexicon | None = None
) -> Word | None:
    """Analysis of an isolated form (frequency seed): a single word is expected."""
    found = [u for u in units(form, code, lexicon) if u.pos not in ("SPACE", "PUNCT")]
    if len(found) != 1 or found[0].lemma is None:
        return None
    unit = found[0]
    return apply_rules(Word(text=form, lemma=unit.lemma, pos=unit.pos), ctx)
