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


# "Seems / like": IPADIC files them under nouns. A rule (and not only the segmentation), so
# that `relemmatize` also removes them from existing data.
_JA_AUXILIARY_NOUNS = frozenset({"よう", "みたい"})


@rule(source="ja")
def ja_drop_auxiliary_nouns(word: Word, ctx: RuleContext) -> Word | None:
    return None if word.pos == "NOUN" and word.lemma in _JA_AUXILIARY_NOUNS else word


# --- Spanish (source) --------------------------------------------------------------------

# Short (apocopated) adjective forms before a noun, which spaCy keeps as lemmas and to which
# it even brings back buena/buenos: the dictionary only knows the full form.
_ES_APOCOPES = {
    "buen": "bueno",
    "gran": "grande",
    "mal": "malo",
    "primer": "primero",
    "tercer": "tercero",
}


@rule(source="es")
def es_full_adjective(word: Word, ctx: RuleContext) -> Word | None:
    if word.pos == "ADJ" and word.lemma in _ES_APOCOPES:
        return word.with_(lemma=_ES_APOCOPES[word.lemma])
    return word


# Not vocabulary words: a noun only found inside a fixed phrase acting as a preposition
# ("a través de"), a form of "ser" (o sea, sea cual sea) the tagger takes for a noun.
_ES_LOCUTION_ONLY = frozenset({"través", "sea"})


@rule(source="es")
def es_drop_locution_nouns(word: Word, ctx: RuleContext) -> Word | None:
    return None if word.lemma in _ES_LOCUTION_ONLY else word
