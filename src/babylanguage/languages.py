"""Registry of supported languages. Source of truth: the `languages` table is synced from
this file at startup. Adding a language = adding an entry here (+ the spaCy model in the
`models` extra of pyproject, + the lingua mapping in `nlp/detection.py`)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LanguageInfo:
    code: str  # ISO 639-1 (nb = Norwegian Bokmål)
    name: str  # display name (in French, the UI language)
    spacy_model: str | None  # None: dedicated segmenter (Japanese: MeCab, see nlp/japanese.py)
    ideographic: bool = False  # show the reading under the word
    youtube_codes: tuple[str, ...] = ()  # YouTube subtitle codes accepted in addition to `code`


LANGUAGES: dict[str, LanguageInfo] = {
    lang.code: lang
    for lang in (
        LanguageInfo("fr", "Français", "fr_core_news_md"),
        LanguageInfo("en", "Anglais", "en_core_web_md"),
        LanguageInfo("es", "Espagnol", "es_core_news_md"),
        LanguageInfo("it", "Italien", "it_core_news_md"),
        LanguageInfo("el", "Grec", "el_core_news_md"),
        LanguageInfo("ru", "Russe", "ru_core_news_md"),
        LanguageInfo("ja", "Japonais", None, ideographic=True),
        LanguageInfo("pt", "Portugais", "pt_core_news_md"),
        LanguageInfo("nb", "Norvégien", "nb_core_news_md", youtube_codes=("no",)),
    )
}


def get_language(code: str) -> LanguageInfo:
    try:
        return LANGUAGES[code]
    except KeyError as exc:
        raise ValueError(f"Langue non supportée : {code}") from exc
