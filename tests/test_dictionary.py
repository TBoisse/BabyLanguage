from babylanguage.services.dictionary import clean_display, normalize, parse_entry, parse_places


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


def _place_entry(word, categories, translations, sense_translations=()):
    return {
        "word": word,
        "pos": "name",
        "lang_code": "en",
        "translations": list(translations),
        "senses": [
            {"categories": [{"name": c} for c in categories], "translations": []},
            {"categories": [], "translations": list(sense_translations)},
        ],
    }


def _places(entry):
    return {(p.lang, p.key): p.lemma for p in parse_places(entry)}


def test_parse_places_keeps_city_names():
    entry = _place_entry(
        "Moscow",
        ["Cities in Russia", "National capitals"],
        [
            {"lang_code": "es", "word": "Moscú", "sense": "capital city of Russia"},
            {"lang_code": "ru", "word": "Москва́", "sense": "capital city of Russia"},
            {"lang_code": "ja", "word": "モスクワ", "sense": "capital city of Russia"},
            {"lang_code": "it", "word": "impero romano", "sense": "capital city of Russia"},
        ],
        # Table attached to the wrong sense by kaikki: still kept (judged by its label).
        [{"lang_code": "fr", "word": "Moscou", "sense": "a name of a town in the USA"}],
    )
    places = _places(entry)
    assert places[("en", "moscow")] == "Moscow"
    assert places[("es", "moscú")] == "Moscú"
    assert places[("ru", "москва")] == "Москва"  # stress mark removed
    assert places[("ja", "モスクワ")] == "モスクワ"
    assert places[("fr", "moscou")] == "Moscou"
    assert not any(lang == "it" for lang, _ in places)  # lowercase: another sense


def test_parse_places_strips_article_and_label_filters():
    entry = _place_entry(
        "Japan",
        ["Countries in Asia"],
        [
            {"lang_code": "fr", "word": "le Japon", "sense": "a country in East Asia"},
            {"lang_code": "el", "word": "Κύπρος", "sense": "island or country"},
            {"lang_code": "pt", "word": "Tejo", "sense": "river"},
        ],
    )
    places = _places(entry)
    assert places[("fr", "japon")] == "Japon"
    assert ("el", "κύπρος") in places  # "country" wins over "island"
    assert ("pt", "tejo") not in places


def test_parse_places_given_name_entries():
    anna = _place_entry(
        "Anna",
        ["English given names", "Cities in Illinois, USA"],
        [{"lang_code": "es", "word": "Ana", "sense": "biblical prophetess"}],
    )
    assert _places(anna) == {}  # nothing translated as a place: not even the English name
    paris = _place_entry(
        "Paris",
        ["English female given names", "Cities in France"],
        [
            {"lang_code": "es", "word": "París", "sense": "capital of France"},
            {"lang_code": "fr", "word": "Pâris", "sense": "Trojan prince"},
        ],
    )
    assert _places(paris) == {("en", "paris"): "Paris", ("es", "parís"): "París"}


def test_parse_places_requires_a_place_category():
    entry = _place_entry("Hokkaido", ["Islands"], [{"lang_code": "ja", "word": "北海道"}])
    assert _places(entry) == {}
