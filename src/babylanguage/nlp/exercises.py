"""Sentences of the training program: picking them in annotated texts, correcting answers."""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from babylanguage.nlp import japanese
from babylanguage.nlp.detection import sentences
from babylanguage.nlp.normalize import normalize
from babylanguage.training import MAX_SENTENCE_WORDS, MIN_BLANKS, MIN_SENTENCE_WORDS

_MAX_CHARS = 150  # cheap filter before counting words
_WORD = re.compile(r"\w+")
_SPACES = re.compile(r"\s+")
# Not dictation material: sound descriptions, song marks, links, and digits (they can be
# written in several ways).
_UNSUITABLE = re.compile(r"[\d\[\]{}<>♪♫@#_]|https?:|www\.")
_LEADING_MARKS = re.compile(r"[\s\-–—―•*>]+")  # dialogue dashes, bullets


@dataclass(frozen=True, slots=True)
class Gap:
    """Vocabulary word of a sentence that can be blanked."""

    start: int
    end: int
    lemma_id: int


@dataclass(frozen=True, slots=True)
class Sentence:
    text: str
    gaps: tuple[Gap, ...]
    words: int

    @property
    def fillable(self) -> bool:
        """Enough vocabulary words for a fill-in-the-blanks exercise."""
        return len(self.gaps) >= MIN_BLANKS


@dataclass(frozen=True, slots=True)
class Correction:
    correct: bool
    # Expected text cut into pieces: (text, found in the answer | None for punctuation).
    pieces: list[tuple[str, bool | None]]


MASK = "____"


def masked(pieces: list[tuple[str, bool | None]]) -> list[tuple[str, bool | None]]:
    """Correction that does not give the solution away: missed words are blanked."""
    return [(MASK if ok is False else text, ok) for text, ok in pieces]


def word_count(sentence: str, code: str) -> int:
    """Words separated by spaces ("l'homme" is one); Japanese: MeCab tokens."""
    if code == "ja":
        parts = [t.surface for t in japanese.tokenize(sentence)]
    else:
        parts = sentence.split()
    return sum(any(c.isalpha() for c in part) for part in parts)


def pick_sentences(segments: list, code: str) -> list[Sentence]:
    """Sentences of an annotated text ([[text, lemma_id | None], …]) usable as exercises:
    right length, distinct, with at least one vocabulary word (passages in another language
    have none)."""
    text = "".join(segment for segment, _ in segments)
    words: list[Gap] = []
    position = 0
    for segment, lemma_id in segments:
        if lemma_id is not None:
            words.append(Gap(position, position + len(segment), lemma_id))
        position += len(segment)

    found: dict[str, Sentence] = {}
    first = 0  # first word not before the current sentence
    for start, end in sentences(text):
        while first < len(words) and words[first].start < start:
            first += 1
        if marks := _LEADING_MARKS.match(text, start, end):
            start = marks.end()
        raw = text[start:end].rstrip()
        end = start + len(raw)
        if len(raw) > _MAX_CHARS or _UNSUITABLE.search(raw):
            continue
        gaps = []
        for word in words[first:]:
            if word.start >= end:
                break
            if word.start >= start and word.end <= end:
                # Offsets in the sentence once its whitespace is collapsed.
                left = len(_SPACES.sub(" ", raw[: word.start - start]))
                size = len(_SPACES.sub(" ", text[word.start : word.end]))
                gaps.append(Gap(left, left + size, word.lemma_id))
        if not gaps:
            continue
        length = word_count(raw, code)
        if not MIN_SENTENCE_WORDS <= length <= MAX_SENTENCE_WORDS:
            continue
        sentence = _SPACES.sub(" ", raw)
        found.setdefault(sentence.casefold(), Sentence(sentence, tuple(gaps), length))
    return list(found.values())


def _units(text: str, code: str) -> list[tuple[int, int, str]]:
    """Compared units: (start, end, key). Case and punctuation do not matter, accents do.
    Japanese words are compared by reading: kanji and kana spellings are both right."""
    if code != "ja":
        return [
            (m.start(), m.end(), normalize(m.group(), code).casefold())
            for m in _WORD.finditer(text)
        ]
    units = []
    position = 0
    for token in japanese.tokenize(text):
        start = position + len(token.gap)
        position = start + len(token.surface)
        if _WORD.search(token.surface):
            reading = token.surface if token.reading == "*" else token.reading
            units.append((start, position, japanese.katakana_to_hiragana(reading)))
    return units


def correct(expected: str, answer: str, code: str) -> Correction:
    expected = unicodedata.normalize("NFC", expected)
    units = _units(expected, code)
    # Compared word by word; Japanese character by character, since the two texts may be cut
    # into words differently.
    split = list if code == "ja" else lambda key: [key]
    wanted = [(part, i) for i, (_, _, key) in enumerate(units) for part in split(key)]
    given = [
        part
        for _, _, key in _units(unicodedata.normalize("NFC", answer), code)
        for part in split(key)
    ]
    keys = [part for part, _ in wanted]
    matched = [False] * len(wanted)
    for block in SequenceMatcher(None, keys, given, autojunk=False).get_matching_blocks():
        matched[block.a : block.a + block.size] = [True] * block.size
    missed = {i for (_, i), ok in zip(wanted, matched, strict=True) if not ok}

    pieces: list[tuple[str, bool | None]] = []
    position = 0
    for i, (start, end, _) in enumerate(units):
        if start > position:
            pieces.append((expected[position:start], None))
        pieces.append((expected[start:end], i not in missed))
        position = end
    if position < len(expected):
        pieces.append((expected[position:], None))
    return Correction(keys == given, pieces)


def correct_blanks(
    sentence: str, blanks: list[tuple[int, int]], answers: list[str], code: str
) -> tuple[Correction, list[bool]]:
    """Correction of the whole sentence, and whether each blank (offsets, in order) is right."""
    pieces: list[tuple[str, bool | None]] = []
    found = []
    position = 0
    for (start, end), answer in zip(blanks, answers, strict=True):
        if start > position:
            pieces.append((sentence[position:start], None))
        result = correct(sentence[start:end], answer, code)
        pieces += result.pieces
        found.append(result.correct)
        position = end
    if position < len(sentence):
        pieces.append((sentence[position:], None))
    return Correction(all(found), pieces), found
