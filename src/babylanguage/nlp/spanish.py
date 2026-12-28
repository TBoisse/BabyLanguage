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

import re
from collections.abc import Callable
from functools import cache

from spacy.language import Language as SpacyLanguage
from spacy.tokens import Token

from babylanguage.nlp.lexicon import Lexicon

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


# --- Other lemma corrections -------------------------------------------------------------
#
# Mostly seen on isolated forms (the seed analyses the frequency list word by word, without
# context, where the tagger gives no morphology), but also in running text.


@cache
def _noun_index(nlp: SpacyLanguage) -> frozenset[str]:
    lemmatizer = nlp.get_pipe("lemmatizer")
    return frozenset(lemmatizer.lookups.get_table("lemma_index").get("noun", []))


@cache
def _adjective_index(nlp: SpacyLanguage) -> frozenset[str]:
    lemmatizer = nlp.get_pipe("lemmatizer")
    return frozenset(lemmatizer.lookups.get_table("lemma_index").get("adj", []))


def _verb_candidates(
    word: str,
    nlp: SpacyLanguage,
    frequency: Callable[[str], float],
    rules: frozenset[str] | None = None,
    verbs: frozenset[str] | None = None,
) -> str | None:
    """Infinitive of a conjugated form through spaCy's own verb rules (all tenses and
    persons, or only `rules`): the most frequent known infinitive among every rule's
    candidates (vengas -> venir rather than vengar, cueste -> costar rather than coser);
    None when no rule gives a known infinitive."""
    lemmatizer, _, index = _tables(nlp)
    known = verbs if verbs is not None else index
    groups = lemmatizer.lookups.get_table("lemma_rules_groups").get("verb", [])
    candidates = {
        lemma
        for rule, _features in groups
        if rules is None or rule in rules
        for lemma in lemmatizer.lemmatize_verb(word, [], rule, index)
        if lemma in known
    }
    # spaCy's own index first: the dictionary also has archaic verbs (empecer, ter).
    preferred = candidates & index or candidates
    return max(sorted(preferred), key=frequency) if preferred else None


# One or two enclitic pronouns. They only attach to an infinitive, a gerund or an
# affirmative imperative (dárselo, haciéndolo, volverme, dime, dígame, vámonos).
_ENCLITICS = re.compile(
    r"(?:(?:me|te|se|nos|os)(?:lo|la|los|las|le|les)?|lo|la|los|las|le|les)$"
)  # one pronoun, or an indirect + a direct one (dímelo, dárselo); never "le+la"
_ENCLITIC_HOSTS = frozenset(
    {
        "verb_ger",
        "verb_fin_imp_sing_2",
        "verb_fin_imp_plur_1",
        "verb_fin_imp_plur_2",
        "verb_fin_sub_pres_sing_3",  # usted: dígame, hágalo
        "verb_fin_sub_pres_plur_1",  # vámonos
        "verb_fin_sub_pres_plur_3",  # ustedes: díganme
    }
)
_STRESSED = str.maketrans("áéíóú", "aeiou")
# A candidate infinitive much rarer than the form itself means the form was not a verb:
# isolated words the tagger takes for verbs (maría -> marear, par -> parir, cabo -> caber).
_MAX_FREQUENCY_DROP = 1.0
_INFINITIVE_ENDINGS = ("ar", "er", "ir", "ír")


def _nominal(word: str, nlp: SpacyLanguage) -> bool:
    """Known noun or adjective, possibly plural (sal, masacres, acorde): such a form is not
    turned into a verb. Not the feminine: trabaja would match trabajo."""
    lemmatizer = nlp.get_pipe("lemmatizer")
    index = lemmatizer.lookups.get_table("lemma_index")
    known = _noun_index(nlp) | frozenset(index.get("adj", []))
    variants = {word, word.removesuffix("es")}
    if not word.removesuffix("s").endswith(tuple("áéíóú")):  # estás is not a plural of "está"
        variants.add(word.removesuffix("s"))
    return not known.isdisjoint(variants)


def _accented(infinitive: str, verbs: frozenset[str]) -> str:
    """reir -> reír, sonreir -> sonreír, oir -> oír when only the accented one is known."""
    for plain, accented in (("eir", "eír"), ("oir", "oír")):
        if infinitive.endswith(plain) and infinitive[: -len(plain)] + accented in verbs:
            return infinitive[: -len(plain)] + accented
    return infinitive


def _infinitive_head(head: str, form: str, verbs: frozenset[str]) -> str | None:
    """Verb part of a lemma spaCy wrote with the enclitic pronoun ("juntar él" for
    juntarse): a known infinitive, the same with its accent (reir -> reír), or an
    infinitive-shaped word the form starts with (spaCy's index misses juntar, graduar)."""
    if head in verbs or _accented(head, verbs) in verbs:
        return _accented(head, verbs)
    if head.endswith(_INFINITIVE_ENDINGS) and form.translate(_STRESSED).startswith(head):
        return head
    return None


# Minimal sentences giving an isolated form (frequency list) the context the tagger needs:
# a real conjugated verb is tagged VERB in nearly all of them, and lemmatised correctly
# (cueste -> costar, confirme -> confirmar); a noun or an adjective that looks like a verb
# (sudeste, regio, paralela) is tagged VERB in few of them.
_CARRIERS = ("Yo {}.", "Tú {}.", "Ella {}.", "Ellos {}.", "Que tú {}.", "No {}.")
_MIN_VERB_VOTES = 5


# Below this frequency, a lemma unknown to spaCy is not taken as a real word: "macer" (1.7,
# from maría) is a lemmatiser invention, molar (3.0) is real.
_MIN_REAL_WORD_ZIPF = 2.0
# Pronouns the tagger sometimes takes for nouns or verbs (vos -> "vo", contigo -> "contiguir").
_PRONOUNS = frozenset({"vos", "contigo", "conmigo", "consigo"})
# Accent restoration: a lemma unknown to spaCy whose accented spelling is this much more
# frequent was written without its accent (dia, asi, dolar: frequent on the internet).
_ACCENT_GAIN = 0.5
# A feminine this much more frequent than its masculine is a noun of its own (medida 5.1,
# medido 3.4).
_MAX_FEMININE_LEAD = 1.0
# Vowels only: n -> ñ turns real words into others (campana / campaña, cana / caña).
_ACCENTS = {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú"}


@cache
def _infinitives(nlp: SpacyLanguage, lexicon: Lexicon | None) -> frozenset[str]:
    """spaCy's verb index (incomplete: juntar, graduar, atrever are missing) plus the
    dictionary's verbs, including pronominal ones (atreverse -> atrever). Verb senses only:
    mar, alquiler, placer end like infinitives but are nouns."""
    _, _, verbs = _tables(nlp)
    if not lexicon:
        return verbs
    pronominal = ("arse", "erse", "irse", "írse")
    single = [w for w in lexicon.verbs if " " not in w]
    return (
        verbs
        | {w for w in single if w.endswith(_INFINITIVE_ENDINGS)}
        | {w[:-2] for w in single if w.endswith(pronominal)}
    )


def _known(word: str, nlp: SpacyLanguage) -> bool:
    _, _, verbs = _tables(nlp)
    return word in verbs or word in _noun_index(nlp) or word in _adjective_index(nlp)


def _accent_variants(word: str) -> list[str]:
    if " " in word or any(c in word for c in "áéíóúñ"):
        return []
    return [word[:i] + _ACCENTS[c] + word[i + 1 :] for i, c in enumerate(word) if c in _ACCENTS]


def _accent_restored(
    form: str,
    lemma: str,
    nlp: SpacyLanguage,
    frequency: Callable[[str], float],
    lexicon: Lexicon,
) -> str | None:
    """Lemma of a word written without its accent (frequent on the internet): dia -> día,
    dolares -> dólar, tambien -> también, salio -> salió -> salir. Only for a word the
    dictionary does not know (campana, ano, papa are words of their own), towards a spelling
    it knows (or whose own lemma it knows) that is clearly more frequent."""
    word = form.lower()
    if word in lexicon or lemma in lexicon:
        return None
    for variant in sorted(_accent_variants(lemma), key=frequency, reverse=True):
        if variant in lexicon and frequency(variant) >= frequency(lemma) + _ACCENT_GAIN:
            return variant  # dolar -> dólar, dia -> día
    floor = frequency(word) + _ACCENT_GAIN
    for variant in sorted(_accent_variants(word), key=frequency, reverse=True):
        if frequency(variant) < floor:
            break
        token = nlp(variant)[0]  # salió -> salir, podría -> poder
        fixed = corrected_lemma(
            variant, token.lemma_, token.pos_, nlp, frequency, isolated=True, lexicon=lexicon
        )
        if fixed is not None and fixed in lexicon:
            return fixed
    return None


def _plausible_infinitive(
    lemma: str, verbs: frozenset[str], frequency: Callable[[str], float]
) -> bool:
    """Known infinitive, or infinitive-shaped real word missing from spaCy's index (molar)."""
    if " " in lemma:
        return False
    return lemma in verbs or (
        lemma.endswith(_INFINITIVE_ENDINGS) and frequency(lemma) >= _MIN_REAL_WORD_ZIPF
    )


@cache
def _context_lemma(word: str, nlp: SpacyLanguage) -> tuple[bool, tuple[str, ...]]:
    """(reads as a verb, lemmas given in context) for an isolated form."""
    votes, lemmas = 0, []
    for doc in nlp.pipe(carrier.format(word) for carrier in _CARRIERS):
        for token in doc:
            if token.text == word and token.pos_ in _VERB_POS:
                votes += 1
                lemmas.append(token.lemma_.strip().lower())
    return votes >= _MIN_VERB_VOTES, tuple(lemmas)


# Forms the rules cannot decide (ve = imperative of both ir and ver).
_VERB_EXCEPTIONS = {
    "vete": "ir",
    "idos": "ir",
    "váyase": "ir",
    "vámonos": "ir",
    "créeme": "creer",  # cree: imperative of creer, also a form of crear
    "créame": "creer",
    "ora": "orar",  # not the feminine of oro
}
# Nouns that look like a verb with an enclitic pronoun (dar el pésame: condolences).
_NOT_VERBS = frozenset({"pésame"})
# One-syllable imperatives that take enclitics without a written accent (dime, hazlo, ponte).
_SHORT_IMPERATIVES = {
    "di": "decir",
    "haz": "hacer",
    "pon": "poner",
    "ten": "tener",
    "ven": "venir",
    "sal": "salir",
    "ve": "ir",
    "sé": "ser",
    "da": "dar",
}
_IMPERATIVE_HOSTS = frozenset({"verb_fin_imp_sing_2", "verb_fin_imp_plur_1", "verb_fin_imp_plur_2"})


def _without_enclitics(
    word: str,
    nlp: SpacyLanguage,
    frequency: Callable[[str], float],
    verbs: frozenset[str] | None = None,
) -> str | None:
    """Infinitive of a verb form carrying enclitic pronouns. Pronouns only attach to an
    infinitive (pedirte), to an imperative or gerund that then takes a written accent
    (déjame, cállate, haciéndolo), or to a one-syllable imperative (dime, hazlo, ponte):
    any other ending in -te/-la/-me is not split (sudeste, paralela, piquete, hables)."""
    verbs = verbs if verbs is not None else _tables(nlp)[2]
    match = _ENCLITICS.search(word)
    if match is None:
        return None
    for start in range(match.start(), match.end()):
        if not _ENCLITICS.fullmatch(word[start:]):
            continue
        written = word[:start]
        stem = written.translate(_STRESSED)
        if written in _SHORT_IMPERATIVES:
            return _SHORT_IMPERATIVES[written]
        if len(stem) < 2:
            continue
        if stem.endswith(_INFINITIVE_ENDINGS):
            if _plausible_infinitive(stem, verbs, frequency):
                return stem
            continue
        if written == stem:
            continue  # no accent: not an imperative or gerund with a pronoun
        # Imperative or gerund first, then the subjunctive used as imperative (dígame).
        for rules in (_IMPERATIVE_HOSTS | {"verb_ger"}, _ENCLITIC_HOSTS):
            if candidate := _verb_candidates(stem, nlp, frequency, rules, verbs):
                return candidate
    return None


def _unaccented_imperative(word: str, verbs: frozenset[str]) -> str | None:
    """Imperative + enclitic written without its accent, usual in Argentina and online
    (andate, dejalo, cuidate, avisame): the stem + r is a known infinitive. Only tried for
    a word that is not a word of its own (tomate is not tomar)."""
    match = _ENCLITICS.search(word)
    if match is None:
        return None
    for start in range(match.start(), match.end()):
        if not _ENCLITICS.fullmatch(word[start:]):
            continue
        stem = word[:start].translate(_STRESSED)
        if len(stem) >= 3 and stem[-1] in "aei" and stem + "r" in verbs:
            return stem + "r"
    return None


def _verb_frequency(infinitive: str, frequency: Callable[[str], float]) -> float:
    """Pronominal verbs are mostly written with their pronoun: atrever (rare) / atreverse."""
    return max(frequency(infinitive), frequency(infinitive + "se"))


def _adjective(word: str, lexicon: Lexicon | None) -> str | None:
    """Feminine adjective the tagger took for a verb (digna, pronta, paralela): its
    masculine is a dictionary adjective and the form itself is not a word (arregla is not
    the noun arreglo)."""
    if lexicon is None or word in lexicon:
        return None
    feminine = word.removesuffix("s")
    if feminine.endswith("a") and (masculine := feminine[:-1] + "o") in lexicon.adjectives:
        return masculine
    return None


def _not_a_verb(
    word: str,
    lemma: str,
    unchanged: str | None,
    nlp: SpacyLanguage,
    frequency: Callable[[str], float],
    lexicon: Lexicon | None,
    verbs: frozenset[str],
) -> str | None:
    """Isolated form tagged VERB that could not be conjugated back. A real lemma is kept;
    an invented one (terraza -> "terrazar", christian -> "christiar") gives way to the word
    itself if it is a word, otherwise the form is not a vocabulary word."""
    if unchanged == word or frequency(lemma) >= _MIN_REAL_WORD_ZIPF:
        return unchanged
    if lexicon is None:
        return word if _known(word, nlp) else None
    if word in lexicon:
        return word
    return _unaccented_imperative(word, verbs)


def corrected_lemma(
    form: str,
    lemma: str,
    pos: str,
    nlp: SpacyLanguage,
    frequency: Callable[[str], float],
    *,
    isolated: bool = False,
    lexicon: Lexicon | None = None,
) -> str | None:
    """Fixes spaCy errors, only by replacing a lemma with a known word:

    - enclitic pronouns lemmatised along with the verb: hacerlo -> "hacer él" -> hacer,
      dárselo -> "dárselir" -> dar, verte -> ver (not verter);
    - a verb left conjugated: estás -> estar, through spaCy's verb rules, only if they give
      a known infinitive that is not much rarer than the form (maría is not marear) and the
      form is not a known noun or adjective (sal is not salir, masacres is not masacrar);
    - a noun taken for a plural: dios -> "dio" -> dios (only when the lemma is not a known
      noun and the form is one);
    - an adjective left feminine: buenas -> "buena" -> bueno (when bueno is a known adjective);
    - a missing accent: dia -> día, salio -> salir (only with `lexicon`, the dictionary's
      words: never for a word it knows, like campana or ano);
    - pronouns taken for nouns or verbs (vos, contigo): None.

    `isolated`: the form was analysed alone (frequency list), so its VERB tag is a guess; it
    is only conjugated back if it reads as a verb in minimal sentences (`_CARRIERS`), and the
    lemma spaCy gives there comes first.

    Returns None for a multi-word "verb" lemma that cannot be fixed (humanos -> "huma yo"):
    the token is then not a vocabulary word.
    """
    lemma = lemma.strip()  # spaCy sometimes leaves a trailing space ("graduo ")
    if form.lower() in _PRONOUNS:
        return None
    if lexicon is not None and (restored := _accent_restored(form, lemma, nlp, frequency, lexicon)):
        return restored
    if pos == "ADJ":
        # Feminine left as lemma (buenas -> "buena"): masculine when it is a known adjective
        # (not by frequency alone: focas -> foco, pidas -> pido), unless the feminine is much
        # more frequent, i.e. a noun of its own (medida: measure, not medido); invariable
        # ones (idiota, belga) have no masculine in -o. spaCy's index misses bueno.
        feminine = form.lower().removesuffix("s")
        if (
            feminine.endswith("a")
            and lemma == feminine[:-1] + "o"
            and frequency(feminine) > frequency(lemma) + _MAX_FEMININE_LEAD
        ):
            return feminine  # medida -> "medido" -> medida (a noun of its own)
        masculine = lemma[:-1] + "o"
        if lemma == "buena" or (
            lemma.endswith("a")
            and masculine in _adjective_index(nlp)
            and frequency(masculine) >= frequency(lemma) - _MAX_FEMININE_LEAD
        ):
            return masculine
        return lemma
    if pos == "NOUN":
        nouns = _noun_index(nlp)
        if lemma.lower() not in nouns and form.lower() in nouns:
            return form.lower()
        return lemma
    if pos not in _VERB_POS:
        return lemma

    verbs = _infinitives(nlp, lexicon)
    word = form.lower()
    unchanged = None if " " in lemma else lemma
    if " " in lemma:
        head = _infinitive_head(lemma.split()[0].lower(), word, verbs)
        if head is not None:
            return head
    floor = frequency(word) - _MAX_FREQUENCY_DROP
    if lemma.lower() in _tables(nlp)[2] or (
        _plausible_infinitive(lemma.lower(), verbs, frequency) and frequency(lemma) >= floor
    ):
        # Including molar, missing from spaCy's index; not orlar for orlando (much rarer).
        return _accented(lemma, verbs)
    if word in _VERB_EXCEPTIONS:
        return _VERB_EXCEPTIONS[word]
    if word in _NOT_VERBS:
        return unchanged
    # sal, masacres, acorde are not turned into verbs; unless spaCy itself saw a verb with
    # an enclitic pronoun (hablas -> "hab él", although "habla" is also a noun).
    if " " not in lemma and _nominal(word, nlp):
        return unchanged

    context: list[str] = []
    if isolated:
        reads_as_verb, lemmas = _context_lemma(word, nlp)
        # A broken lemma ("hab él" for hables) still shows spaCy saw a verb; otherwise only
        # an unambiguous enclitic form is fixed (cuéntanos, whose context reading fails).
        if not reads_as_verb and " " not in lemma:
            # sudeste, regio: not verbs; their invented lemma (granada -> "granadar") is not
            # kept either.
            fixed = _without_enclitics(word, nlp, frequency, verbs) or _adjective(word, lexicon)
            if fixed is None and lexicon is not None and word in lexicon:
                fixed = word  # plasma, mordida, laburo: words, not verbs
            if fixed is None and frequency(lemma) < _MIN_REAL_WORD_ZIPF and lemma != word:
                # Invented lemma: spaCy's rules took it for a verb (acabas -> "acabir").
                conjugated = _verb_candidates(word, nlp, frequency, verbs=verbs)
                floor = frequency(word) - _MAX_FREQUENCY_DROP
                if conjugated and _verb_frequency(conjugated, frequency) >= floor:
                    fixed = conjugated
            return fixed or _not_a_verb(word, lemma, unchanged, nlp, frequency, lexicon, verbs)
        context = sorted(
            {_accented(c, verbs) for c in lemmas if _plausible_infinitive(c, verbs, frequency)},
            key=lambda c: (-lemmas.count(c), c),
        )
    # Infinitives of spaCy's index first (maté -> matar, not the real word "mater").
    candidates = [c for c in context if c in verbs]
    candidates += [
        _without_enclitics(word, nlp, frequency, verbs),
        _verb_candidates(word, nlp, frequency, verbs=verbs),
    ]
    candidates += [c for c in context if c not in verbs]
    for candidate in candidates:
        if candidate and _verb_frequency(candidate, frequency) >= floor:
            return candidate
    if isolated:
        return _not_a_verb(word, lemma, unchanged, nlp, frequency, lexicon, verbs)
    return unchanged
