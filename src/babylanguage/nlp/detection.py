"""Language detection: the source must be in the source language, and passages in another
language are ignored."""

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


def language_spans(text: str, source: str) -> list[tuple[int, int, bool]]:
    """Splits `text` into contiguous spans (start, end, is_in_source_language) covering the
    whole text. Raises WrongLanguageError when the majority language (by number of
    characters) is not `source`."""
    expected = _LINGUA[source]
    accepted = {expected} | _ALIASES.get(source, frozenset())
    detector = _detector()
    results = sorted(detector.detect_multiple_languages_of(text), key=lambda r: r.start_index)
    if not results:
        detected = detector.detect_language_of(text)
        if detected not in accepted:
            raise WrongLanguageError(source, _code(detected))
        return [(0, len(text), True)]

    coverage: dict[Language, int] = {}
    for r in results:
        language = expected if r.language in accepted else r.language
        coverage[language] = coverage.get(language, 0) + r.end_index - r.start_index
    main = max(coverage, key=coverage.__getitem__)
    if main != expected:
        raise WrongLanguageError(source, _code(main))

    spans: list[tuple[int, int, bool]] = []
    cursor = 0
    for r in results:
        if r.start_index > cursor:
            spans.append((cursor, r.start_index, False))
        start = max(r.start_index, cursor)
        if r.end_index > start:
            spans.append((start, r.end_index, r.language in accepted))
        cursor = max(cursor, r.end_index)
    if cursor < len(text):
        spans.append((cursor, len(text), False))

    merged: list[tuple[int, int, bool]] = []
    for span in spans:
        if merged and merged[-1][2] == span[2] and merged[-1][1] == span[0]:
            merged[-1] = (merged[-1][0], span[1], span[2])
        else:
            merged.append(span)
    return merged
