"""Reading order of the lines found on an image."""

from math import cos, radians, sin

import pytest

from babylanguage.nlp.detection import join_sentence_lines
from babylanguage.nlp.layout import Line, join_cut_words, page_text, straighten


def _column(prefix: str, n: int, left: float, top: float = 0) -> list[Line]:
    return [
        Line(f"{prefix}{i}", left, top + 30 * i, left + 200, top + 30 * i + 20) for i in range(n)
    ]


def test_rows_and_paragraphs():
    lines = [
        Line("monde.", 120, 2, 200, 22),
        Line("Bonjour", 0, 0, 100, 20),
        Line("suite", 0, 30, 100, 50),
        Line("Autre paragraphe", 0, 100, 200, 120),
    ]
    assert page_text(lines, "fr") == "Bonjour monde.\nsuite\n\nAutre paragraphe"


def test_columns_are_read_one_after_the_other():
    lines = _column("b", 4, 250) + _column("a", 4, 0)
    assert page_text(lines, "fr").split() == ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3"]


def test_title_above_columns():
    lines = [*_column("b", 3, 250, 60), *_column("a", 3, 0, 60), Line("Titre", 100, 0, 350, 30)]
    assert page_text(lines, "fr").split() == ["Titre", "a0", "a1", "a2", "b0", "b1", "b2"]


def test_a_short_table_is_read_row_by_row():
    lines = [Line("Café", 0, 0, 80, 20), Line("2 €", 200, 0, 240, 20)]
    lines += [Line("Thé", 0, 30, 80, 50), Line("3 €", 200, 30, 240, 50)]
    assert page_text(lines, "fr") == "Café 2 €\nThé 3 €"


@pytest.mark.parametrize("degrees", [-8, 5])
def test_tilted_photo(degrees):
    a = radians(degrees)
    found = []
    for row in range(3):
        for column in range(2):
            left, top = column * 420, row * 30
            corners = [(left, top), (left + 400, top), (left + 400, top + 20), (left, top + 20)]
            turned = [(x * cos(a) - y * sin(a), x * sin(a) + y * cos(a)) for x, y in corners]
            found.append((f"{row}{column}", turned))
    assert page_text(straighten(found[:4]), "fr") == "00 01\n10 11"


def test_vertical_japanese_is_read_from_right_to_left():
    lines = [
        Line(text, x, 0, x + 20, 200) for text, x in (("三行目", 0), ("一行目", 60), ("二行目", 30))
    ]
    assert page_text(lines, "ja").split("\n") == ["一行目", "二行目", "三行目"]


def test_page_number_is_dropped():
    lines = [Line("Du texte", 0, 0, 100, 20), Line("- 12 -", 40, 200, 60, 220)]
    assert page_text(lines, "fr") == "Du texte"
    assert page_text(lines[1:], "fr") == "- 12 -"
    assert page_text([], "fr") == ""


def test_sentence_goes_on_over_two_pages():
    assert join_sentence_lines("Le chien\nmange.\nIl dort.", "fr") == "Le chien mange.\nIl dort."


def test_cut_words():
    known = {"exemple", "peut", "être", "chien"}.__contains__
    assert join_cut_words("un exem-\nple de chien", known) == "un exemple de chien"
    assert join_cut_words("peut-\nêtre", known) == "peut-être"
    assert join_cut_words("Saint-\nMalo", known) == "Saint-Malo"
    assert join_cut_words("un - deux", known) == "un - deux"
