"""Spanish: second person plural ("vosotros") verb forms.

The spaCy Spanish models are trained on Latin American / news corpora where "vosotros"
barely appears: the tagger gives these forms a wrong person and number (sabéis ->
Person=1|Number=Sing) or even a wrong part of speech (coméis -> INTJ, Comeríais -> PROPN),
so the rule-based lemmatizer, which selects its suffix rules from the morphology, leaves
them unchanged.

The lemmatizer still ships the rules of every second person plural tense (present,
imperfect, preterite, future, conditional, subjunctives, imperative, with the irregular
forms: hayáis -> haber, sois -> ser, fuisteis -> ir/ser) and an index of infinitives. Here,
a form that spaCy failed to lemmatise as a verb goes through those rules; a candidate is
kept only if it is a known infinitive.
"""

from collections.abc import Callable
from functools import cache

from spacy.language import Language as SpacyLanguage
from spacy.tokens import Token

_PLURAL_2 = "_plur_2"
_IMPERATIVE = "verb_fin_imp_plur_2"  # hablad, decid, id
_VERB_POS = frozenset({"VERB", "AUX"})
# Verbs the spaCy model tags AUX (hemos comido, somos, estamos, podemos ir): a corrected form
# gets the same tag, so "hayáis comido" is grouped into comer like "hemos comido".
AUXILIARIES = frozenset({"haber", "ser", "estar", "poder"})


@cache
def _tables(nlp: SpacyLanguage) -> tuple[object, list[str], frozenset[str]]:
    lemmatizer = nlp.get_pipe("lemmatizer")
    groups = lemmatizer.lookups.get_table("lemma_rules_groups").get("verb", [])
    rules = [name for name, _features in groups if name.endswith(_PLURAL_2)]
    index = frozenset(lemmatizer.lookups.get_table("lemma_index").get("verb", []))
    return lemmatizer, rules, index


def _starts_clause(token: Token) -> bool:
    """Capitalised because it starts a sentence, including after ¿ ¡ « or a dash."""
    return token.is_sent_start or token.i == 0 or token.nbor(-1).is_punct


def vosotros_lemma(
    token: Token, nlp: SpacyLanguage, frequency: Callable[[str], float]
) -> str | None:
    """Infinitive of a "vosotros" form that spaCy did not lemmatise, otherwise None."""
    word = token.text.lower()
    # Every 2nd person plural form ends in -is/-ís (sabéis, decís, sois, fuisteis, hablarais),
    # except the imperative in -d.
    imperative = word.endswith("d")
    if not (word.endswith(("is", "ís")) or imperative):
        return None
    if token.text[:1].isupper() and not _starts_clause(token):
        return None  # proper noun (París, Asís, Solís would become parir, asir, soler)
    lemmatizer, rules, index = _tables(nlp)
    if token.pos_ in _VERB_POS and token.lemma_.lower() in index:
        return None  # already lemmatised (podéis -> poder)
    if imperative and token.pos_ not in _VERB_POS:
        return None  # nouns in -d (verdad, sed, red) would match "-d -> -r"
    # Rules in spaCy's order (indicative before subjunctive: creéis -> creer, not crear);
    # frequency only separates the candidates of a single rule (fuisteis -> ser rather than ir).
    for rule in rules:
        if imperative != (rule == _IMPERATIVE):
            continue
        candidates = {
            lemma for lemma in lemmatizer.lemmatize_verb(word, [], rule, index) if lemma in index
        }
        if candidates:
            return max(sorted(candidates), key=frequency)
    return None
