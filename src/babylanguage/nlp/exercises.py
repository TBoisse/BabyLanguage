"""Sentences of the training program: picking them in annotated texts, correcting answers."""

import random
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from babylanguage.nlp import japanese
from babylanguage.nlp.detection import sentences
from babylanguage.nlp.normalize import normalize
from babylanguage.training import (
    MAX_SENTENCE_WORDS,
    MIN_SENTENCE_WORDS,
    MIN_TILES,
    hint_limit,
)

_MAX_CHARS = 150  # cheap filter before counting words
_WORD = re.compile(r"\w+")
# A word without the punctuation around it; a final apostrophe is part of it ("un po'").
_TILE = re.compile(r"\w(?:.*\w)?['’]?")
_SPACES = re.compile(r"\s+")
# Not dictation material: sound descriptions, song marks, links, and digits (they can be
# written in several ways).
_UNSUITABLE = re.compile(r"[\d\[\]{}<>♪♫@#_]|https?:|www\.")
_LEADING_MARKS = re.compile(r"[\s\-–—―•*>]+")  # dialogue dashes, bullets


@dataclass(frozen=True, slots=True)
class Tile:
    """Word of a sentence to put in order (offsets in the sentence, without punctuation)."""

    start: int
    end: int
    text: str  # as shown


@dataclass(frozen=True, slots=True)
class Sentence:
    text: str
    tiles: int

    @property
    def orderable(self) -> bool:
        """Enough words for a word order exercise."""
        return self.tiles >= MIN_TILES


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


def split_tiles(sentence: str, code: str) -> list[Tile]:
    """Words to put in order. Japanese: a verb or adjective with its auxiliaries is one word
    (食べました). The first word loses its capital, which would give its place away."""
    if code == "ja":
        parts = [unit.text for unit in japanese.units(sentence)]
    else:
        parts = re.split(r"(\s+)", sentence)
    tiles: list[Tile] = []
    position = 0
    for part in parts:
        if found := _TILE.search(part):
            text = found.group()
            if not tiles and not (code == "en" and re.match(r"I\b", text)):
                text = text[0].lower() + text[1:]
            tiles.append(Tile(position + found.start(), position + found.end(), text))
        position += len(part)
    return tiles


def outer_punctuation(sentence: str, code: str) -> tuple[str, str]:
    """Punctuation before the first word and after the last one; a full stop when the source
    has nothing at the end (title, subtitle)."""
    words = _TILE.search(sentence)
    start, end = words.span() if words else (0, len(sentence))
    default = "。" if code == "ja" else "."
    return sentence[:start].strip(), sentence[end:].strip() or default


def shuffled(tiles: list[Tile]) -> list[str]:
    """Words in a random order, never the right one."""
    words = [tile.text for tile in tiles]
    result = words[:]
    while result == words and len(set(words)) > 1:
        random.shuffle(result)
    return result


def word_order(
    sentence: str, code: str, hints: int, seed: str
) -> tuple[list[str | None], list[str]]:
    """Word order exercise: one entry per place (the word when it is given as a hint), and the
    other words, shuffled. The same seed gives the same hints: reloading the exercise must not
    reveal more words."""
    tiles = split_tiles(sentence, code)
    count = min(hints, hint_limit(len(tiles)))
    given = set(random.Random(seed).sample(range(len(tiles)), count))
    places = [tile.text if i in given else None for i, tile in enumerate(tiles)]
    return places, shuffled([tile for i, tile in enumerate(tiles) if i not in given])


def pick_sentences(segments: list, code: str) -> list[Sentence]:
    """Sentences of an annotated text ([[text, lemma_id | None], …]) usable as exercises:
    right length, distinct, with at least one vocabulary word (passages in another language
    have none)."""
    text = "".join(segment for segment, _ in segments)
    words: list[tuple[int, int]] = []  # offsets
    position = 0
    for segment, lemma_id in segments:
        if lemma_id is not None:
            words.append((position, position + len(segment)))
        position += len(segment)

    found: dict[str, Sentence] = {}
    first = 0  # first word not before the current sentence
    for start, end in sentences(text):
        while first < len(words) and words[first][0] < start:
            first += 1
        if marks := _LEADING_MARKS.match(text, start, end):
            start = marks.end()
        raw = text[start:end].rstrip()
        end = start + len(raw)
        if len(raw) > _MAX_CHARS or _UNSUITABLE.search(raw):
            continue
        # Words are in order: only the first one of the sentence matters.
        if first == len(words) or words[first][1] > end:
            continue
        length = word_count(raw, code)
        if not MIN_SENTENCE_WORDS <= length <= MAX_SENTENCE_WORDS:
            continue
        sentence = _SPACES.sub(" ", raw)
        found.setdefault(sentence.casefold(), Sentence(sentence, len(split_tiles(sentence, code))))
    return list(found.values())


def _readable_parts(text: str, code: str, most: int) -> list[tuple[int, int, int]]:
    """Contiguous (start, end, words) sentences covering the text. A longer sentence than `most`
    words (transcript without punctuation) is cut every `most` words."""
    parts = []
    for start, end in sentences(text):
        count = word_count(text[start:end], code)
        while count > most:
            if code == "ja":
                pieces = (t.gap + t.surface for t in japanese.tokenize(text[start:end]))
            else:
                pieces = (m.group() for m in re.finditer(r"\s*\S+\s*", text[start:end]))
            cut, words = start, 0
            for piece in pieces:
                cut += len(piece)
                words += any(c.isalpha() for c in piece)
                if words == most:
                    break
            parts.append((start, cut, most))
            start, count = cut, count - most
        parts.append((start, end, count))
    return parts


def _section_bounds(counts: list[int], least: int) -> list[tuple[int, int]]:
    """Every possible section: from each sentence, the following ones are added until there are
    at least `least` words. Too close to the end, the section is completed with the sentences
    before it: all these starts give the same last section, listed once."""
    sections = []
    for first in range(len(counts)):
        words = 0
        for last in range(first, len(counts)):
            words += counts[last]
            if words >= least:
                sections.append((first, last + 1))
                break
        else:
            while words < least and first > 0:
                first -= 1
                words += counts[first]
            if (first, len(counts)) not in sections:
                sections.append((first, len(counts)))
            break
    return sections


def reading_section(segments: list, code: str, least: int, seed: str) -> list:
    """Random part of an annotated text: whole sentences, at least `least` words (the whole text
    when it is shorter). The same seed gives the same section: it must not change when the
    exercise is reloaded."""
    text = "".join(segment for segment, _ in segments)
    parts = _readable_parts(text, code, least)
    if not parts:
        return []
    sections = _section_bounds([words for _, _, words in parts], least)
    first, last = random.Random(seed).choice(sections)
    start, end = parts[first][0], parts[last - 1][1]
    raw = text[start:end]
    start += len(raw) - len(raw.lstrip())
    end -= len(raw) - len(raw.rstrip())
    result, position = [], 0
    for segment, lemma_id in segments:
        if kept := segment[max(0, start - position) : max(0, end - position)]:
            result.append([kept, lemma_id])
        position += len(segment)
    return result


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


def correct_order(sentence: str, answer: list[str], code: str) -> tuple[Correction, list[bool]]:
    """Correction of the whole sentence, and whether each word of the answer is at its place.
    Identical words are interchangeable."""
    tiles = split_tiles(sentence, code)
    placed = [
        tile.text.casefold() == word.casefold() for tile, word in zip(tiles, answer, strict=True)
    ]
    pieces: list[tuple[str, bool | None]] = []
    position = 0
    for tile, ok in zip(tiles, placed, strict=True):
        if tile.start > position:
            pieces.append((sentence[position : tile.start], None))
        pieces.append((sentence[tile.start : tile.end], ok))
        position = tile.end
    if position < len(sentence):
        pieces.append((sentence[position:], None))
    return Correction(all(placed), pieces), placed
