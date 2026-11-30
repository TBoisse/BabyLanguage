"""Port of the kuromoji extension (tmp.js): grouping tokens into lexical units."""

import pytest

from babylanguage.nlp.japanese import reading, units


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
