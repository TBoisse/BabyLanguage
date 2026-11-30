from babylanguage.services.dictionary import clean_display, normalize, parse_entry


def test_normalize():
    assert normalize("соба́ка", "ru") == "собака"
    assert normalize("пёс", "ru") == "пес"
    assert normalize("Chien", "fr") == "chien"
    assert normalize("犬", "ja") == "犬"


def test_parse_entry_groups_by_sense():
    entry = {
        "word": "dog",
        "pos": "noun",
        "lang_code": "en",
        "senses": [
            {
                "translations": [
                    {"lang_code": "fr", "word": "chien", "sense": "animal"},
                    {"lang_code": "ja", "word": "犬", "alt": "いぬ", "sense": "animal"},
                    {"lang_code": "de", "word": "Hund", "sense": "animal"},
                    {"lang_code": "no", "word": "hund", "sense": "animal"},
                    {"lang_code": "fr", "word": "thon", "sense": "unattractive person"},
                    {"lang_code": "fr", "word": "clebs", "sense": "animal", "tags": ["vulgar"]},
                    {"lang_code": "fr", "word": "baiser", "sense": "sex — obscene or vulgar"},
                ]
            }
        ],
    }
    senses = {s.gloss: s for s in parse_entry(entry)}
    animal = senses["animal"]
    assert animal.terms[0] == ("en", "dog", "dog")
    assert ("fr", "chien", "chien") in animal.terms
    assert ("ja", "犬", "犬") in animal.terms
    assert not any(term == "いぬ" for _, term, _ in animal.terms)  # homophones: no kana
    assert ("nb", "hund", "hund") in animal.terms  # legacy "no" code
    assert not any(lang == "de" for lang, _, _ in animal.terms)
    assert not any(term == "clebs" for _, term, _ in animal.terms)  # vulgaire : exclu
    assert "sex — obscene or vulgar" not in senses  # sens vulgaire : exclu
    # A table translated into more languages weighs more.
    assert animal.weight > senses["unattractive person"].weight


def test_clean_display():
    assert clean_display("[6] ^((please verify)) œuvre") == "œuvre"
    assert clean_display("chien") == "chien"


def test_non_english_entries_ignored():
    assert list(parse_entry({"word": "chien", "lang_code": "fr", "senses": []})) == []
