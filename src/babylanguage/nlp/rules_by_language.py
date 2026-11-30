"""Rules specific to a source language, a target language or a pair.

The precise rules will be provided over time; group them by language under a section
comment, for example:

    @rule(source="ja")
    def ja_example(word: Word, ctx: RuleContext) -> Word | None:
        ...

Note: compound verbs (飲んでいる, "a mangé") are already grouped by the segmentation
(`nlp/japanese.py`, `nlp/pipeline.py`) before rules are applied.
"""

from babylanguage.nlp.rules import RuleContext, Word, rule

# --- Japanese (source) -------------------------------------------------------------------

# Auxiliary contractions that show up alone when a form is analysed out of context
# (frequency lists); inside a text they are attached to the verb.
_JA_AUXILIARY_FRAGMENTS = frozenset({"てる", "でる", "たい", "ちゃう", "じゃう", "とく", "どく"})


@rule(source="ja")
def ja_drop_auxiliary_fragments(word: Word, ctx: RuleContext) -> Word | None:
    if word.lemma in _JA_AUXILIARY_FRAGMENTS and word.text == word.lemma:
        return None
    return word
