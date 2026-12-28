"""Port of the kuromoji extension (tmp.js): grouping tokens into lexical units."""

import pytest

from babylanguage.nlp.japanese import reading, units
from babylanguage.nlp.pipeline import analyze, analyze_form
from babylanguage.nlp.rules import RuleContext
from babylanguage.services.relemmatize import relemma


def lemmas(text: str) -> list[tuple[str, str | None]]:
    return [(u.text, u.lemma) for u in units(text) if u.pos not in ("PUNCT", "SPACE")]


def test_text_is_rebuilt_exactly():
    text = "猫が水を飲んでいる。  （注）お茶を飲みます「本」"
    assert "".join(u.text for u in units(text)) == text


@pytest.mark.parametrize(
    ("text", "unit", "lemma"),
    [
        ("水を飲んでいる。", "飲んでいる", "飲む"),  # 連用タ接続 + で + いる
        ("昨日は勉強しました。", "勉強しました", "勉強"),  # サ変 + する + ます + た
        ("美味しかった。", "美味しかった", "美味しい"),  # adjectif + auxiliaire
        ("本を読んだり、書いたりする。", "読んだり", "読む"),  # forme en ～たり
        ("ご飯を食べます。", "食べます", "食べる"),
        ("ドローンを飛ばす。", "ドローン", "ドローン"),  # loanword, not ド + ローン
        ("銀行のローンを払う。", "ローン", "ローン"),
        ("ド田舎に住む。", "ド田舎", "田舎"),  # real prefix
    ],
)
def test_verb_and_adjective_streaks(text, unit, lemma):
    assert (unit, lemma) in lemmas(text)


def test_parentheses_are_skipped_but_not_quotes():
    found = {u.text: u.lemma for u in units("（注）「本」")}
    assert found["（注）"] is None
    assert found["本"] == "本"


def test_reading_in_hiragana_only_with_kanji():
    assert reading("飲む") == "のむ"
    assert reading("勉強") == "べんきょう"
    assert reading("ゆっくり") is None


def _words(text: str) -> list[str]:
    return [s.lemma for s in analyze(text, "ja", "fr").segments if s.lemma]


@pytest.mark.parametrize(
    ("text", "lemma"),
    [
        ("ハバナ港にある施設を壊した。", "港"),
        ("港に船が着いた。", "港"),
        ("東京駅で友達に会う。", "駅"),
        ("明日は横浜市に行く。", "市"),
    ],
)
def test_kind_of_place_is_a_word(text, lemma):
    assert lemma in _words(text)


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("施設を壊したようです。", ["施設", "壊す"]),
        ("この様な施設を壊した。", ["施設", "壊す"]),
        ("明日は雨が降るそうだ。", ["明日", "雨", "降る"]),
        ("猫みたいな犬がいる。", ["猫", "犬", "いる"]),
        ("そうだと思う。", ["そう", "思う"]),  # adverb: still a word
    ],
)
def test_auxiliary_stems_are_not_words(text, words):
    assert _words(text) == words


def test_isolated_forms():
    assert analyze_form("港", "ja", RuleContext("ja", "")).lemma == "港"
    assert reading("港") == "みなと"
    assert relemma("よう", "NOUN", "ja") is None
    assert relemma("港", "NOUN", "ja") == "港"
