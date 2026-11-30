import pytest

from babylanguage.nlp import rules
from babylanguage.nlp.rules import RuleContext, Word, apply_rules

FR_EN = RuleContext("fr", "en")


def w(lemma: str, pos: str = "NOUN", **kw) -> Word:
    return Word(text=lemma, lemma=lemma, pos=pos, **kw)


@pytest.mark.parametrize("pos", ["DET", "ADP", "PRON", "AUX", "PROPN", "CCONJ", "NUM", "PUNCT"])
def test_excluded_categories(pos):
    assert apply_rules(w("mot", pos), FR_EN) is None


@pytest.mark.parametrize("pos", ["NOUN", "ADJ", "VERB", "ADV"])
def test_kept_categories(pos):
    assert apply_rules(w("mot", pos), FR_EN) is not None


@pytest.mark.parametrize("lemma", ["c", "う", "42", "---", "a1b"])
def test_noise_dropped(lemma):
    assert apply_rules(w(lemma), FR_EN) is None


def test_normalization_and_single_ideograph():
    assert apply_rules(w(" Maison "), FR_EN).lemma == "maison"
    assert apply_rules(w("猫"), RuleContext("ja", "fr")).lemma == "猫"


def test_rule_layers_order(monkeypatch):
    calls = []
    monkeypatch.setattr(rules, "GENERAL_RULES", [lambda x, c: calls.append("general") or x])
    monkeypatch.setitem(rules.SOURCE_RULES, "fr", [lambda x, c: calls.append("source") or x])
    monkeypatch.setitem(rules.TARGET_RULES, "en", [lambda x, c: calls.append("target") or x])
    monkeypatch.setitem(rules.PAIR_RULES, ("fr", "en"), [lambda x, c: calls.append("pair") or x])
    apply_rules(w("mot"), FR_EN)
    assert calls == ["general", "source", "target", "pair"]
    calls.clear()
    apply_rules(w("mot"), RuleContext("fr", "ja"))
    assert calls == ["general", "source"]
