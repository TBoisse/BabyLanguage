"""Lookup forms shared by the dictionary and the place gazetteer."""

import unicodedata

_STRESS = {"́", "̀"}  # stress marks used by Russian dictionaries


def canonical(word: str, lang: str) -> str:
    """NFC form without Russian stress marks; ё kept (display and stored lemmas)."""
    word = unicodedata.normalize("NFC", word.strip())
    if lang == "ru":
        word = "".join(c for c in unicodedata.normalize("NFD", word) if c not in _STRESS)
        word = unicodedata.normalize("NFC", word)
    return word


def normalize(word: str, lang: str) -> str:
    """Lookup form: comparable with a lemma produced by spaCy/MeCab."""
    word = canonical(word, lang)
    if lang == "ru":
        word = word.replace("ё", "е").replace("Ё", "Е")
    return word if lang == "ja" else word.lower()
