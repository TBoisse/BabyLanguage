"""Tests against the real spaCy models (`models` extra)."""

import importlib.util

import pytest

from babylanguage.nlp.detection import WrongLanguageError
from babylanguage.nlp.media import MediaError, youtube_video_id

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("fr_core_news_md") is None, reason="extra `models` non installé"
)


def extract(text, source, target="en"):
    from babylanguage.nlp.pipeline import extract_words

    return extract_words(text, source, target)


def test_french_lemmas_and_counts():
    result = extract(
        "Les chats noirs mangeaient rapidement. Ensuite le chat dort tranquillement.", "fr"
    )
    assert result.counts["chat"] == 2
    assert {"noir", "manger", "rapidement", "dormir", "tranquillement"} <= set(result.counts)
    assert not {"le", "les", "ensuite."} & set(result.counts)


def test_japanese_reading_and_streaks():
    result = extract("猫が速く走っていました。犬は本を読んでいる。猫がいる。", "ja", "fr")
    assert result.words["猫"].reading == "ねこ"
    assert result.words["読む"].reading == "よむ"
    assert result.counts["猫"] == 2
    assert result.counts["いる"] == 1  # standalone verb, not the auxiliary of 読んでいる


@pytest.mark.parametrize(
    ("text", "source", "unit", "lemma"),
    [
        ("Le chat a mangé la souris.", "fr", "a mangé", "manger"),
        ("The dogs have been running.", "en", "have been running", "run"),
        ("He comido demasiado.", "es", "He comido", "comer"),
        ("Espero que hayáis comido bien.", "es", "hayáis comido", "comer"),
    ],
)
def test_auxiliaries_grouped_with_verb(text, source, unit, lemma):
    result = extract(text, source)
    assert (unit, lemma) in [(s.text, s.lemma) for s in result.segments]


def spanish_units(text):
    """Segmentation only: short sentences are too short for a reliable language detection."""
    from babylanguage.nlp.pipeline import units

    return [(u.text, u.lemma) for u in units(text, "es") if u.lemma]


@pytest.mark.parametrize(
    ("text", "unit", "lemma"),
    [
        ("¿Sabéis dónde está?", "Sabéis", "saber"),
        ("Decís muchas tonterías.", "Decís", "decir"),
        ("Espero que hayáis comido.", "hayáis comido", "comer"),
        ("Vosotros coméis pan.", "coméis", "comer"),
        ("Ya lo creéis.", "creéis", "creer"),  # indicative before subjunctive (crear)
        ("Comeríais más.", "Comeríais", "comer"),
        ("Cantasteis bien.", "Cantasteis", "cantar"),
        ("Si tuvieseis tiempo.", "tuvieseis", "tener"),
        ("Hablabais mucho.", "Hablabais", "hablar"),
        ("Decid la verdad.", "Decid", "decir"),
    ],
)
def test_spanish_vosotros_forms(text, unit, lemma):
    assert (unit, lemma) in spanish_units(text)


def test_spanish_vosotros_no_false_positives():
    found = dict(spanish_units("Tengo sed de verdad en París con Solís. El país vive una crisis."))
    for word in ("sed", "verdad", "país", "crisis"):
        assert found[word] == word
    assert found["París"] == "París" and found["Solís"] == "Solís"


def test_segments_rebuild_text():
    text = (
        "Le chat mange la souris dans le jardin pendant que le chien aboie très fort.  "
        "The fox jumps over the lazy dog.\nEnsuite le chien dort tranquillement sous la table."
    )
    result = extract(text, "fr")
    assert "".join(s.text for s in result.segments) == text


def test_wrong_language_rejected():
    with pytest.raises(WrongLanguageError):
        extract("This text is entirely written in English and must be rejected.", "fr")


def test_foreign_passages_ignored():
    text = (
        "Le chat mange la souris dans le jardin pendant que le chien aboie très fort. "
        "The fox jumps over the lazy dog. "
        "Ensuite le chien dort tranquillement sous la table de la cuisine."
    )
    result = extract(text, "fr")
    assert "chien" in result.counts
    assert not {"fox", "jump", "lazy", "dog"} & set(result.counts)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ?t=10",
        "https://m.youtube.com/shorts/dQw4w9WgXcQ",
    ],
)
def test_youtube_id(url):
    assert youtube_video_id(url) == "dQw4w9WgXcQ"


def test_youtube_invalid():
    with pytest.raises(MediaError):
        youtube_video_id("https://example.com/watch?v=dQw4w9WgXcQ")


def test_sentences_ignore_single_line_breaks():
    from babylanguage.nlp.detection import sentences

    text = "Hola a\ntodos. ¿Qué tal?\n\nOtro párrafo\nsin punto"
    parts = [text[a:b] for a, b in sentences(text)]
    assert "".join(parts) == text
    assert parts == ["Hola a\ntodos. ", "¿Qué tal?\n\n", "Otro párrafo\nsin punto"]


def test_subtitles_cut_mid_sentence_stay_in_source():
    text = (
        "qué nos\naporta Dostoievski, quién fue él y por\nqué es importante su vida para sus\n"
        "obras, por qué a mí me gusta tanto, por\nqué es considerado uno de los grandes\n"
        "autores de la historia de la literatura\ny también al final os diré el orden de\n"
        "lectura que yo recomiendo"
    )
    result = extract(text, "es")
    assert all(s.lemma is not None or s.pos is not None for s in result.segments)
    assert {"importante", "vida", "obra", "gustar", "considerar", "autor", "orden"} <= set(
        result.counts
    )


@pytest.mark.parametrize(
    ("code", "text"),
    [
        (
            "es",
            "Sí. Claro. Vale, vamos. No sé. Gracias. Me gusta mucho este libro porque es muy interesante.",
        ),
        (
            "fr",
            "Oui. Bon. D'accord. Merci. Ce livre me plaît beaucoup parce qu'il est vraiment intéressant.",
        ),
    ],
)
def test_short_sentences_stay_in_source(code, text):
    from babylanguage.nlp.detection import language_spans

    assert language_spans(text, code) == [(0, len(text), True)]


def test_short_foreign_text_rejected():
    with pytest.raises(WrongLanguageError):
        extract("Thank you. See you soon.", "fr")


def _place_words(text, code, places):
    from babylanguage.nlp.normalize import normalize
    from babylanguage.nlp.pipeline import extract_words

    gazetteer = {normalize(p, code): p for p in places}
    result = extract_words(text, code, "fr", gazetteer)
    assert "".join(s.text for s in result.segments) == text
    return {s.text: s.lemma for s in result.segments if s.pos == "PROPN" and s.lemma}, result


def test_places_counted_as_words():
    found, result = _place_words(
        "Dostoievski nació en Moscú y vivió en San Petersburgo. Luego viajó a Estados Unidos "
        "con Ana, y volvió a Moscú.",
        "es",
        ["Moscú", "San Petersburgo", "Estados Unidos", "Ana"],
    )
    assert found == {
        "Moscú": "Moscú",
        "San Petersburgo": "San Petersburgo",
        "Estados Unidos": "Estados Unidos",
        "Ana": "Ana",
    }
    assert result.counts["Moscú"] == 2
    assert "Dostoievski" not in result.counts  # other proper nouns: still neutral


def test_places_inflected_and_without_case():
    found, _ = _place_words(
        "Достоевский родился в Москве и жил в Санкт-Петербурге.",
        "ru",
        ["Москва", "Санкт-Петербург"],
    )
    assert found == {"Москве": "Москва", "Санкт-Петербурге": "Санкт-Петербург"}
    found, _ = _place_words("ドストエフスキーはモスクワで生まれた。", "ja", ["モスクワ"])
    assert found == {"モスクワ": "モスクワ"}


def test_places_need_a_capitalised_proper_noun():
    found, result = _place_words(
        "Nice to meet you, my friend. I really love this nice city of Nice in France.",
        "en",
        ["Nice", "France"],
    )
    assert found == {"Nice": "Nice", "France": "France"}
    assert result.counts["Nice"] == 1
    assert result.counts["nice"] == 2  # the adjective, also at the start of a sentence


def test_drop_paragraph_marks():
    from babylanguage.nlp.detection import drop_paragraph_marks

    text = "+/- “Hola”.\r\n\r\n+/- Era tarde.\n +/-\tFin, +/- igual.\n+/- 5 minutos"
    assert drop_paragraph_marks(text) == (
        "“Hola”.\r\n\r\nEra tarde.\nFin, +/- igual.\n+/- 5 minutos"
    )


def test_join_sentence_lines():
    from babylanguage.nlp.detection import join_sentence_lines

    text = (
        "qué nos\naporta Dostoievski, quién fue él y por\nqué es importante.\n"
        "Bonjour.\nComment ça va ?\n«  Très bien. »\nOn continue\n\nNouveau paragraphe\n"
    )
    assert join_sentence_lines(text, "es") == (
        "qué nos aporta Dostoievski, quién fue él y por qué es importante.\n"
        "Bonjour.\nComment ça va ?\n«  Très bien. »\nOn continue\n\nNouveau paragraphe\n"
    )
    assert (
        join_sentence_lines("今日は\nいい天気です。\n明日も", "ja")
        == "今日はいい天気です。\n明日も"
    )
    assert join_sentence_lines("mot  \n  suivant", "fr") == "mot suivant"


def _seed_word(form, code="es"):
    from babylanguage.nlp.pipeline import analyze_form
    from babylanguage.nlp.rules import RuleContext

    word = analyze_form(form, code, RuleContext(code, ""))
    return word and word.lemma


@pytest.mark.parametrize(
    ("form", "lemma"),
    [
        # Enclitic pronouns lemmatised with the verb ("hacer él").
        ("hacerlo", "hacer"),
        ("haciéndolo", "hacer"),
        ("dárselo", "dar"),
        ("juntarse", "juntar"),  # missing from spaCy's verb index
        ("reírse", "reír"),
        ("dime", "decir"),
        ("vete", "ir"),
        ("créeme", "creer"),
        ("cuéntanos", "contar"),
        # Conjugated forms left as they are by spaCy when isolated.
        ("estás", "estar"),
        ("tengas", "tener"),
        ("vengas", "venir"),
        ("cueste", "costar"),
        ("dijiste", "decir"),
        # Apocopes, nouns taken for plurals, fixed phrases.
        ("buen", "bueno"),
        ("buenas", "bueno"),
        ("gran", "grande"),
        ("dios", "dios"),
        ("vacaciones", "vacaciones"),
        ("través", None),
    ],
)
def test_spanish_lemma_corrections(form, lemma):
    assert _seed_word(form) == lemma


@pytest.mark.parametrize(
    "form", ["sudeste", "paralela", "piquete", "sal", "masacres", "acorde", "pésame", "regio"]
)
def test_spanish_lookalikes_not_turned_into_verbs(form):
    # Nouns/adjectives that look like conjugated verbs or verbs with enclitics.
    assert _seed_word(form) not in {
        "sudar",
        "parar",
        "parir",
        "picar",
        "salir",
        "masacrar",
        "acordar",
        "pesar",
        "regir",
    }


def test_spanish_corrections_in_running_text():
    result = extract(
        "Quiero hacerlo con un buen amigo. ¿Cómo estás? Pasamos a través del parque.", "es"
    )
    assert {"hacer", "bueno", "estar", "parque"} <= set(result.counts)
    assert not {"hacer él", "buen", "través"} & set(result.counts)


def _lexicon():
    from babylanguage.nlp.lexicon import Lexicon

    words = {
        "día", "así", "dólar", "también", "campana", "campaña", "ano", "año", "terraza",
        "señorita", "medida", "plasma", "atreverse", "dejar", "andar", "cuidar", "digno",
        "paralelo", "arreglo", "arreglar", "acabar", "mar", "alquiler", "alquilar",
    }  # fmt: skip
    verbs = {"atreverse", "dejar", "andar", "cuidar", "arreglar", "acabar", "alquilar"}
    return Lexicon(frozenset(words), frozenset(verbs), frozenset({"digno", "paralelo"}))


def _seed_lex(form):
    from babylanguage.nlp.pipeline import analyze_form
    from babylanguage.nlp.rules import RuleContext

    word = analyze_form(form, "es", RuleContext("es", ""), _lexicon())
    return word and word.lemma


@pytest.mark.parametrize(
    ("form", "lemma"),
    [
        # Missing accents, only towards a dictionary word.
        ("dia", "día"),
        ("dias", "día"),
        ("asi", "así"),
        ("dolares", "dólar"),
        ("tambien", "también"),
        ("campana", "campana"),  # a word of its own, not campaña
        # Invented lemmas: the word itself when it is one, otherwise dropped.
        ("terraza", "terraza"),
        ("señorita", "señorita"),
        ("christian", None),
        ("maría", None),
        # Verbs the dictionary knows but spaCy's index does not; voseo imperatives.
        ("atreve", "atrever"),
        ("dejalo", "dejar"),
        ("cuidate", "cuidar"),
        ("arregla", "arreglar"),  # not the noun arreglo
        # Feminine adjectives taken for verbs; nouns ending like infinitives are not verbs.
        ("digna", "digno"),
        ("paralela", "paralelo"),
        ("medida", "medida"),
        ("alquila", "alquilar"),  # alquiler is a noun
        # Pronouns and forms of "ser".
        ("vos", None),
        ("contigo", None),
        ("sea", None),
    ],
)
def test_spanish_corrections_with_lexicon(form, lemma):
    assert _seed_lex(form) == lemma
