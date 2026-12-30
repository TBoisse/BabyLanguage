from datetime import date, timedelta
from itertools import pairwise

import pytest

from babylanguage.nlp.exercises import (
    Sentence,
    correct,
    correct_order,
    masked,
    outer_punctuation,
    pick_sentences,
    reading_section,
    shuffled,
    split_tiles,
    word_count,
    word_order,
)
from babylanguage.services.planning import calendar_start, streaks
from babylanguage.services.program import ProgramError, Step, day_result, draw_sentences
from babylanguage.training import (
    DURATION_DAYS,
    TARGETS,
    ExerciseKind,
    Level,
    daily_quota,
    hint_limit,
    next_hints,
)

START = date(2026, 1, 1)


def _run(total: int, skipped: set[int] = frozenset()) -> list[int]:
    """Passes done each day by a user who does the whole quota except on skipped days."""
    done, per_day = 0, []
    for i in range(DURATION_DAYS):
        quota = daily_quota(total, done, 0, START, START + timedelta(days=i))
        per_day.append(0 if i in skipped else quota)
        done += per_day[-1]
    return per_day


@pytest.mark.parametrize("level", Level)
@pytest.mark.parametrize("kind", ExerciseKind)
def test_daily_pace_is_the_one_of_the_level(level, kind):
    target = TARGETS[level][kind]
    assert _run(target.total) == [target.per_day] * DURATION_DAYS


def test_missed_days_are_spread_over_the_following_ones():
    per_day = _run(100, skipped={3, 4, 5, 6, 7})
    assert sum(per_day) == 100
    assert max(per_day) <= 5


def test_quota_does_not_move_during_the_day():
    quota = daily_quota(100, 0, 0, START, START)
    assert all(daily_quota(100, n, n, START, START) == quota for n in range(quota + 1))


def test_everything_left_is_due_after_the_last_day():
    assert daily_quota(100, 90, 0, START, START + timedelta(days=45)) == 10
    assert daily_quota(100, 100, 0, START, START + timedelta(days=45)) == 0


def _annotate(text: str, *words: str) -> list:
    """Segments with the given words as vocabulary (ids 1, 2…), in order of appearance."""
    segments, position = [], 0
    for i, word in enumerate(words, 1):
        start = text.index(word, position)
        segments += [[text[position:start], None], [word, i]]
        position = start + len(word)
    return [*segments, [text[position:], None]]


def test_pick_sentences_length():
    text = (
        "Muy corta. — El perro  come\u00a0en la cocina. Una frase demasiado larga que sigue y "
        "sigue y sigue sin parar nunca jamás. ¿Dónde está mi casa nueva?"
    )
    found = pick_sentences(_annotate(text, "corta", "perro", "come", "frase", "casa"), "es")
    assert [s.text for s in found] == ["El perro come en la cocina.", "¿Dónde está mi casa nueva?"]
    assert [s.tiles for s in found] == [6, 5]
    assert all(s.orderable for s in found)


@pytest.mark.parametrize(
    "text",
    [
        "Hay 25 personas en la casa.",
        "[Música] Hay personas en la casa.",
        "Der Hund ist in der Küche.",  # other language: no vocabulary word
    ],
)
def test_unsuitable_sentences(text):
    words = ["casa"] if "casa" in text else []
    assert pick_sentences(_annotate(text, *words), "es") == []


def test_repeated_sentence_is_picked_once():
    text = "El perro come en la cocina. El perro come en la cocina."
    assert len(pick_sentences(_annotate(text, "perro", "perro"), "es")) == 1


def test_word_count():
    assert word_count("Où est l'homme ?", "fr") == 3
    assert word_count("私は毎日パンを食べます。", "ja") == 7


def _sentences(prefix: str, n: int) -> list[Sentence]:
    return [Sentence(f"{prefix}{i}", 5) for i in range(n)]


def test_draw_is_even_and_without_repetition():
    drawn = [s.text for s in draw_sentences([_sentences(p, 12) for p in "abcde"], 20)]
    assert len(drawn) == len(set(drawn)) == 20
    assert {sum(t[0] == p for t in drawn) for p in "abcde"} == {4}


def test_draw_from_a_small_corpus():
    same = _sentences("a", 20)
    assert len({s.text for s in draw_sentences([same, same, []], 20)}) == 20
    with pytest.raises(ProgramError, match="19 phrases"):
        draw_sentences([_sentences("a", 19)], 20)


@pytest.mark.parametrize(
    ("code", "sentence", "words"),
    [
        ("es", "¿Dónde está mi casa, Ana?", ["dónde", "está", "mi", "casa", "Ana"]),
        ("fr", "L'homme — là-bas — dort.", ["l'homme", "là-bas", "dort"]),
        ("it", "Vorrei un po' di pane.", ["vorrei", "un", "po'", "di", "pane"]),
        ("en", "I'm here and I wait.", ["I'm", "here", "and", "I", "wait"]),
        ("ja", "私は、パンを食べました。", ["私", "は", "パン", "を", "食べました"]),
    ],
)
def test_split_tiles(code, sentence, words):
    tiles = split_tiles(sentence, code)
    assert [t.text for t in tiles] == words
    assert [sentence[t.start : t.end].casefold() for t in tiles] == [w.casefold() for w in words]
    assert correct_order(sentence, words, code)[0].correct


@pytest.mark.parametrize(
    ("code", "sentence", "marks"),
    [
        ("es", "¿Dónde está mi casa?", ("¿", "?")),
        ("fr", "Où est l'homme ?", ("", "?")),
        ("fr", "Le chien dort ici", ("", ".")),
        ("ja", "パンを食べました", ("", "。")),
    ],
)
def test_outer_punctuation(code, sentence, marks):
    assert outer_punctuation(sentence, code) == marks


def test_shuffled_is_never_the_solution():
    tiles = split_tiles("Il dort ici.", "fr")
    results = [shuffled(tiles) for _ in range(100)]
    assert ["il", "dort", "ici"] not in results
    assert all(sorted(r) == ["dort", "ici", "il"] for r in results)


def test_word_order_gives_hints():
    sentence = "Le chien mange une pomme rouge ici."
    words = [t.text for t in split_tiles(sentence, "fr")]
    places, others = word_order(sentence, "fr", 4, "1-1")
    assert sum(p is not None for p in places) == 4
    assert all(p in (None, w) for p, w in zip(places, words, strict=True))
    assert sorted([*filter(None, places), *others]) == sorted(words)
    assert others != [w for p, w in zip(places, words, strict=True) if p is None]
    # Reloading the exercise does not reveal more words.
    assert all(word_order(sentence, "fr", 4, "1-1")[0] == places for _ in range(20))
    assert word_order(sentence, "fr", 0, "1-1")[0] == [None] * len(words)


def test_short_sentence_keeps_words_to_place():
    places, others = word_order("Le chat dort ici.", "fr", 4, "1-1")
    assert places.count(None) == len(others) == 2


def test_hints_follow_the_results():
    limit = hint_limit(8)
    assert limit == 4
    assert [next_hints(n, limit, True) for n in (4, 3, 1, 0)] == [3, 2, 0, 0]
    assert [next_hints(n, limit, False) for n in (4, 3, 0)] == [4, 4, 1]
    # Short sentence: counted from the hints really shown.
    assert hint_limit(5) == 3
    assert next_hints(4, 3, True) == 2 and next_hints(4, 3, False) == 3


def test_correct_order():
    sentence = "Le chien mange une pomme."
    result, placed = correct_order(sentence, ["le", "mange", "chien", "une", "pomme"], "fr")
    assert placed == [True, False, False, True, True] and not result.correct
    assert "".join(text for text, _ in result.pieces) == sentence
    assert [ok for _, ok in result.pieces if ok is not None] == placed
    with pytest.raises(ValueError):
        correct_order(sentence, ["le", "chien"], "fr")


def test_identical_words_are_interchangeable():
    words = ["le", "chat", "et", "le", "chien"]
    assert correct_order("Le chat et le chien.", words, "fr")[0].correct


def test_correct_ignores_case_and_punctuation():
    result = correct("¿Dónde está mi casa?", "donde ESTÁ mi casa", "es")
    assert not result.correct
    assert result.pieces[:4] == [("¿", None), ("Dónde", False), (" ", None), ("está", True)]
    assert correct("¿Dónde está mi casa?", "dónde está mi casa", "es").correct


@pytest.mark.parametrize(
    ("expected", "answer", "code"),
    [
        ("L’homme est là.", "l'homme est là", "fr"),
        ("Ещё один день.", "еще один день", "ru"),
        ("Ο άνθρωπος είναι εδώ.", "ο άνθρωπος είναι εδώ", "el"),
        ("私は毎日パンを食べます。", "わたしは毎日ぱんをたべます", "ja"),
    ],
)
def test_equivalent_spellings(expected, answer, code):
    assert correct(expected, answer, code).correct


def test_missing_and_extra_words():
    result = correct("Je mange une pomme", "je mange pomme", "fr")
    assert [t for t, ok in result.pieces if ok is False] == ["une"]
    assert not correct("Je mange", "je mange bien", "fr").correct
    empty = correct("Je mange", "", "fr")
    assert not empty.correct and not any(ok for _, ok in empty.pieces)


@pytest.mark.parametrize(
    ("code", "sentence"), [("fr", "Le chat dort, ici."), ("ja", "猫が、寝ている。")]
)
def test_pieces_rebuild_the_sentence(code, sentence):
    pieces = correct(sentence, "x", code).pieces
    assert "".join(text for text, _ in pieces) == sentence
    assert all(a[1] is not None or b[1] is not None for a, b in pairwise(pieces))


def test_masked_correction_hides_missed_words_only():
    pieces = correct("Je mange une pomme.", "je mange pomme", "fr").pieces
    assert "".join(text for text, _ in masked(pieces)) == "Je mange ____ pomme."


def _sections(segments, least, code="es"):
    """Every section that can be drawn."""
    drawn = (reading_section(segments, code, least, str(seed)) for seed in range(200))
    return {"".join(text for text, _ in section) for section in drawn}


def test_reading_section_starts_at_a_random_sentence():
    # Sentences of 4, 3, 4 and 2 words; segments do not follow the sentences.
    segments = [
        ["Uno dos tres ", None],
        ["cuatro", 1],
        [". Cinco ", None],
        ["seis", 2],
        [" siete.\n\nOcho nueve diez once. Doce trece.", None],
    ]
    whole = "".join(text for text, _ in segments)
    assert _sections(segments, 5) == {
        "Uno dos tres cuatro. Cinco seis siete.",
        "Cinco seis siete.\n\nOcho nueve diez once.",
        "Ocho nueve diez once. Doce trece.",  # also when "Doce trece." is too short
    }
    assert _sections(segments, 100) == {whole}  # shorter text than a section
    assert reading_section(segments, "es", 5, "7-1") == reading_section(segments, "es", 5, "7-1")
    assert ["cuatro", 1] in reading_section(segments, "es", 100, "7-1")
    assert reading_section([], "es", 5, "7-1") == []


def test_reading_cuts_a_text_without_punctuation():
    lengths = {len(s.split()) for s in _sections([[" ".join(["palabra"] * 25), None]], 10)}
    assert lengths == {10, 15}


def test_day_result():
    done, left, nothing = Step("a", 3, 3), Step("b", 1, 3), Step("c", 0, 0)
    assert day_result([left, nothing]) is None
    assert day_result([nothing, nothing]) is None
    assert day_result([done, left]) is False
    assert day_result([done, done, nothing]) is True
    assert day_result([done]) is False  # a single part: never a whole day
    assert day_result([done, nothing]) is False


def test_streaks():
    days = [date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 3)]
    assert list(streaks(days).values()) == [1, 2, 3, 1]


def test_calendar_starts_on_a_monday():
    assert calendar_start(date(2026, 12, 30), 0) == date(2026, 12, 28)
    assert calendar_start(date(2026, 12, 28), 1) == date(2026, 11, 23)
