"""Extraction rules, applied in this order:

    general -> source language -> target language -> pair (source, target)

A rule receives a `Word` (lexical unit already lemmatised by spaCy or MeCab) and returns the
word (possibly modified) or `None` to drop it. To add a rule, declare a function decorated
with `@rule(...)` in `nlp/rules_by_language.py` (or here for a general rule).
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import chain

# Only categories kept (Universal POS). Proper nouns (except places, see `Word.place`),
# determiners, prepositions, pronouns, auxiliaries, etc. are excluded.
KEPT_POS = frozenset({"NOUN", "ADJ", "VERB", "ADV"})


@dataclass(frozen=True, slots=True)
class Word:
    text: str  # form as encountered
    lemma: str  # base form
    pos: str
    reading: str | None = None
    prev_lemma: str | None = None  # minimal context for rules that need it
    prev_pos: str | None = None
    place: bool = False  # city/country from the gazetteer: kept, capitalised lemma

    def with_(self, **changes) -> "Word":
        return replace(self, **changes)


@dataclass(frozen=True, slots=True)
class RuleContext:
    source: str
    target: str


Rule = Callable[[Word, RuleContext], Word | None]

GENERAL_RULES: list[Rule] = []
SOURCE_RULES: defaultdict[str, list[Rule]] = defaultdict(list)
TARGET_RULES: defaultdict[str, list[Rule]] = defaultdict(list)
PAIR_RULES: defaultdict[tuple[str, str], list[Rule]] = defaultdict(list)


def rule(*, source: str | None = None, target: str | None = None) -> Callable[[Rule], Rule]:
    """Registers a rule. Without arguments: general. `source` alone, `target` alone, or both
    for a pair rule."""

    def register(fn: Rule) -> Rule:
        if source and target:
            PAIR_RULES[(source, target)].append(fn)
        elif source:
            SOURCE_RULES[source].append(fn)
        elif target:
            TARGET_RULES[target].append(fn)
        else:
            GENERAL_RULES.append(fn)
        return fn

    return register


def apply_rules(word: Word, ctx: RuleContext) -> Word | None:
    current: Word | None = word
    for fn in chain(
        GENERAL_RULES,
        SOURCE_RULES[ctx.source],
        TARGET_RULES[ctx.target],
        PAIR_RULES[(ctx.source, ctx.target)],
    ):
        current = fn(current, ctx)
        if current is None:
            return None
    return current


# --- General rules ----------------------------------------------------------------------


@rule()
def keep_content_words(word: Word, ctx: RuleContext) -> Word | None:
    return word if word.pos in KEPT_POS or word.place else None


@rule()
def normalize_lemma(word: Word, ctx: RuleContext) -> Word | None:
    lemma = word.lemma.strip().strip("'’-")
    if not word.place:
        lemma = lemma.lower()
    if not lemma or len(lemma) > 64:
        return None
    if any(c.isdigit() for c in lemma) or not any(c.isalpha() for c in lemma):
        return None
    return word.with_(lemma=lemma)


def _is_ideograph(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff" or "\u3400" <= char <= "\u4dbf"


@rule()
def drop_single_characters(word: Word, ctx: RuleContext) -> Word | None:
    """Elision fragments ("c'", "l'") or lone kana; a single ideograph is still a word."""
    if len(word.lemma) == 1 and not _is_ideograph(word.lemma):
        return None
    return word


# Registers the per-language / per-pair rules.
from babylanguage.nlp import rules_by_language  # noqa: E402, F401
