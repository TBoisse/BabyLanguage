from datetime import date, timedelta
from itertools import pairwise

import pytest

from babylanguage.nlp.exercises import (
    Gap,
    Sentence,
    correct,
    correct_blanks,
    masked,
    pick_sentences,
    word_count,
)
from babylanguage.services.program import ProgramError, draw_blanks, draw_sentences
from babylanguage.training import (
    DURATION_DAYS,
    TARGETS,
    ExerciseKind,
    Level,
    daily_quota,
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


def test_pick_sentences_length_and_gaps():
    text = (
        "Muy corta. — El perro  come\u00a0en la cocina. Una frase demasiado larga que sigue y "
        "sigue y sigue sin parar nunca jamás. ¿Dónde está mi casa nueva?"
    )
    found = pick_sentences(_annotate(text, "corta", "perro", "come", "frase", "casa"), "es")
    assert [s.text for s in found] == ["El perro come en la cocina.", "¿Dónde está mi casa nueva?"]
    first, second = found
    assert [first.text[g.start : g.end] for g in first.gaps] == ["perro", "come"]
    assert [(second.text[g.start : g.end], g.lemma_id) for g in second.gaps] == [("casa", 5)]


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
    return [Sentence(f"{prefix}{i}", (Gap(0, 1, i),), 5) for i in range(n)]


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
    ("words", "gaps", "blanks"), [(5, 4, 2), (8, 4, 2), (9, 4, 3), (12, 5, 3), (12, 2, 2)]
)
def test_blanks_depend_on_the_length(words, gaps, blanks):
    sentence = Sentence("x" * gaps, tuple(Gap(i, i + 1, i) for i in range(gaps)), words)
    assert sentence.fillable
    drawn = [gap.start for gap in draw_blanks(sentence)]
    assert len(set(drawn)) == blanks
    assert drawn == sorted(drawn)


def test_correct_blanks():
    sentence = "Le chien mange une pomme."
    blanks = [(3, 8), (9, 14)]
    result, found = correct_blanks(sentence, blanks, ["Chien", "manges"], "fr")
    assert found == [True, False] and not result.correct
    assert result.pieces == [
        ("Le ", None),
        ("chien", True),
        (" ", None),
        ("mange", False),
        (" une pomme.", None),
    ]
    assert correct_blanks(sentence, blanks, ["chien", "mange"], "fr")[0].correct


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
