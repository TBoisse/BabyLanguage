"""Language detection: the source must be in the source language, and passages in another
language are ignored."""

import re
from functools import lru_cache

from lingua import Language, LanguageDetector, LanguageDetectorBuilder

from babylanguage.languages import LANGUAGES

_LINGUA: dict[str, Language] = {
    "fr": Language.FRENCH,
    "en": Language.ENGLISH,
    "es": Language.SPANISH,
    "it": Language.ITALIAN,
    "el": Language.GREEK,
    "ru": Language.RUSSIAN,
    "ja": Language.JAPANESE,
    "pt": Language.PORTUGUESE,
    "nb": Language.BOKMAL,
}
# Common unsupported languages, so their passages are not attributed to a supported one.
_EXTRA = (
    Language.GERMAN,
    Language.DUTCH,
    Language.DANISH,
    Language.SWEDISH,
    Language.NYNORSK,
    Language.POLISH,
    Language.UKRAINIAN,
    Language.CHINESE,
    Language.KOREAN,
    Language.ARABIC,
    Language.TURKISH,
)
assert set(_LINGUA) == set(LANGUAGES)


class WrongLanguageError(ValueError):
    def __init__(self, expected: str, detected: str | None):
        self.expected = expected
        self.detected = detected
        super().__init__(f"Langue détectée : {detected or 'inconnue'}, attendue : {expected}")


@lru_cache
def _detector() -> LanguageDetector:
    return LanguageDetectorBuilder.from_languages(*_LINGUA.values(), *_EXTRA).build()


def _code(language: Language | None) -> str | None:
    return language.iso_code_639_1.name.lower() if language else None


# Frequent confusions on short passages: counted as the source language.
_ALIASES: dict[str, frozenset[Language]] = {
    "ja": frozenset({Language.CHINESE}),  # all-kanji passages
    "nb": frozenset({Language.DANISH, Language.NYNORSK}),
}


# End of a sentence: final punctuation (plus closing quotes/brackets, possibly after a space)
# followed by whitespace or the end of the text, or a blank line. A single line break does not
# end a sentence: subtitles are cut in the middle of sentences.
_SENTENCE_END = re.compile(
    r"[.!?…]+(?:[^\S\n]*[\"'»”’)\]])*(?:\s+|$)|[。！？]+[」』）]*\s*|\n[^\S\n]*\n\s*"
)


# Sentences with fewer letters are not judged on their own.
_MIN_LETTERS = 15


# A run of line breaks with the horizontal whitespace around it.
_LINE_BREAKS = re.compile(r"[^\S\n]*\n(?:[^\S\n]*\n)*[^\S\n]*")
# Text ending a sentence: final punctuation, possibly followed by closing quotes/brackets
# (French typography puts a space before "»").
_ENDS_SENTENCE = re.compile(r"(?:[.!?…]+(?:[^\S\n]*[\"'»”’)\]])*|[。！？]+[」』）]*)$")
# Languages written without spaces between words: lines are joined without a space.
_NO_SPACE_LANGUAGES = frozenset({"ja"})


# "+/-" before a paragraph (mark left by some websites when a text is copied), not before a number.
_PARAGRAPH_MARK = re.compile(r"^[^\S\n]*\+/-(?!\s*\d)[^\S\n]*", re.MULTILINE)


def drop_paragraph_marks(text: str) -> str:
    """Removes the "+/-" found at the start of the lines of a copied text."""
    return _PARAGRAPH_MARK.sub("", text)


def join_sentence_lines(text: str, code: str) -> str:
    """Joins the lines of a sentence cut by a line break (subtitles, transcripts): a single
    line break not preceded by final punctuation becomes a space. Line breaks after the end
    of a sentence ("Bonjour.\nComment ça va ?") and blank lines (paragraphs) are kept."""
    joiner = "" if code in _NO_SPACE_LANGUAGES else " "

    def replace(m: re.Match[str]) -> str:
        if m.start() == 0 or m.end() == len(text) or m.group().count("\n") > 1:
            return m.group()
        if _ENDS_SENTENCE.search(text, 0, m.start()):
            return m.group()
        return joiner

    return _LINE_BREAKS.sub(replace, text)


def sentences(text: str) -> list[tuple[int, int]]:
    """Splits `text` into contiguous (start, end) sentences covering the whole text; the
    whitespace following a sentence belongs to it."""
    bounds: list[tuple[int, int]] = []
    start = 0
    for m in _SENTENCE_END.finditer(text):
        if m.end() > start:
            bounds.append((start, m.end()))
            start = m.end()
    if start < len(text):
        bounds.append((start, len(text)))
    return bounds


def language_spans(text: str, source: str) -> list[tuple[int, int, bool]]:
    """Splits `text` into contiguous spans (start, end, is_in_source_language) covering the
    whole text, one language per sentence. Raises WrongLanguageError when the majority
    language (by number of characters) is not `source`."""
    expected = _LINGUA[source]
    accepted = {expected} | _ALIASES.get(source, frozenset())
    detector = _detector()

    def judge(sentence: str) -> Language | None:
        language = detector.detect_language_of(sentence)
        return expected if language in accepted else language

    spans: list[tuple[int, int, bool]] = []
    coverage: dict[Language | None, int] = {}
    for start, end in sentences(text):
        sentence = text[start:end]
        letters = sum(c.isalpha() for c in sentence)
        if letters < _MIN_LETTERS:
            # Too short to be told apart from a neighbouring language ("No sé.",
            # "D'accord."): kept with the source.
            spans.append((start, end, True))
            continue
        language = judge(sentence)
        coverage[language] = coverage.get(language, 0) + letters
        spans.append((start, end, language == expected))

    if not coverage and any(c.isalpha() for c in text):
        coverage[judge(text)] = 1  # only short sentences: judge the text as a whole
    main = max(coverage, key=coverage.__getitem__) if coverage else expected
    if main != expected:
        raise WrongLanguageError(source, _code(main))

    merged: list[tuple[int, int, bool]] = []
    for span in spans:
        if merged and merged[-1][2] == span[2]:
            merged[-1] = (merged[-1][0], span[1], span[2])
        else:
            merged.append(span)
    return merged
