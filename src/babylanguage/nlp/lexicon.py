"""Words of a language known to the dictionary, as used by the lemma corrections."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, eq=False)  # identity hash: cached per language
class Lexicon:
    words: frozenset[str]  # every normalised term, proper names excluded
    verbs: frozenset[str]  # terms of verb senses (infinitives, possibly pronominal)
    adjectives: frozenset[str] = frozenset()  # terms of adjective senses

    def __contains__(self, word: object) -> bool:
        return word in self.words

    def __bool__(self) -> bool:
        return bool(self.words)
