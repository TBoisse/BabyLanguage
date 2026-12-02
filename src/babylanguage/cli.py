"""Administration commands.

    uv run babylanguage seed [--languages fr,ja] [--top 30000]
    uv run babylanguage dictionary [--source data/kaikki-en.jsonl.gz]
    uv run babylanguage relemmatize --languages es [--dry-run]

`seed` fills `lemmas` from the wordfreq frequency lists: each frequent form is analysed as
an isolated word, filtered by the rules (general + source language), and a lemma's
frequency is the sum of the frequencies of its forms.

`dictionary` imports Wiktionary (kaikki.org, ~530 MB compressed, streamed) then computes the
translations of every lemma for every language pair.

`relemmatize` applies changed segmentation rules to existing data: seeds again (frequencies),
merges the lemmas the rules now correct into the right ones (with encounters, word states,
extractions…), deletes those that are no longer words, then fills missing translations.
"""

import argparse
import asyncio
import math
import queue
import threading
from collections import defaultdict
from collections.abc import Collection, Iterator

from wordfreq import top_n_list

from babylanguage.db import SessionLocal
from babylanguage.languages import LANGUAGES, get_language
from babylanguage.nlp.lexicon import Lexicon
from babylanguage.nlp.normalize import normalize
from babylanguage.nlp.pipeline import _frequencies, analyze_form, from_wordfreq, lemma_reading
from babylanguage.nlp.rules import RuleContext, Word
from babylanguage.services import dictionary, relemmatize
from babylanguage.services.lemmas import upsert_lemmas
from babylanguage.services.lexicon import known_words
from babylanguage.services.places import place_names


def build_lemmas(
    code: str,
    top: int,
    lexicon: Lexicon | None = None,
    places: Collection[str] = (),
) -> tuple[list[Word], dict[str, float]]:
    """`lexicon`: dictionary words (lemma corrections); `places`: normalised city/country
    names, skipped (the list is lowercase: américa would be analysed as an adjective; places
    are counted by extractions through the gazetteer)."""
    freqs = _frequencies(code)
    # No target language when seeding: only general and source-language rules apply.
    ctx = RuleContext(source=code, target="")
    total: defaultdict[str, float] = defaultdict(float)
    words: dict[str, Word] = {}
    places = frozenset(places)
    for form in top_n_list(code, top):
        key = normalize(from_wordfreq(form, code), code)
        if key in places and not (lexicon and key in lexicon):  # como, amarillo: words too
            continue
        word = analyze_form(from_wordfreq(form, code), code, ctx, lexicon)
        if word is None:
            continue
        total[word.lemma] += freqs.get(form, 0.0)
        words.setdefault(word.lemma, word.with_(reading=lemma_reading(word.lemma, code)))
    zipfs = {k: round(math.log10(f) + 9, 3) if f > 0 else 0.0 for k, f in total.items()}
    return list(words.values()), zipfs


async def _language_data(code: str) -> tuple[Lexicon | None, frozenset[str]]:
    """Dictionary words and place names (empty before `babylanguage dictionary`)."""
    async with SessionLocal() as db:
        lexicon = await known_words(db, code)
        places = frozenset(await place_names(db, code))
    return lexicon or None, places


async def fill_all_translations(overwrite: bool) -> None:
    async with SessionLocal() as db:
        if not await dictionary.dictionary_available(db):
            print("Dictionnaire absent : lancer `babylanguage dictionary` pour les traductions.")
            return
        for source in LANGUAGES:
            for target in LANGUAGES:
                if source != target:
                    n = await dictionary.fill_translations(db, source, target, overwrite=overwrite)
                    print(f"  {source} -> {target} : {n} traductions")


async def seed(codes: list[str], top: int) -> None:
    from babylanguage.main import sync_languages

    await sync_languages()
    for code in codes:
        lexicon, places = await _language_data(code)
        words, zipfs = await asyncio.to_thread(build_lemmas, code, top, lexicon, places)
        async with SessionLocal() as db:
            await upsert_lemmas(db, code, words, frequencies=zipfs)
            await db.commit()
        print(f"{code}: {len(words)} lemmes")
    await fill_all_translations(overwrite=False)


async def relemmatize_languages(codes: list[str], top: int, dry_run: bool) -> None:
    from babylanguage.main import sync_languages

    await sync_languages()
    for code in codes:
        lexicon, places = await _language_data(code)
        words, zipfs = await asyncio.to_thread(build_lemmas, code, top, lexicon, places)
        produced = {w.lemma for w in words}
        async with SessionLocal() as db:
            result = await relemmatize.plan(db, code, produced, lexicon)
            label = result.labels
            print(
                f"{code}: {len(result.merges)} fusions, {len(result.deletions)} suppressions, "
                f"{len(result.stale)} lemmes inutilisés supprimés"
            )
            for old, target in sorted(result.merges.items(), key=lambda m: label[m[0]]):
                print(f"  {label[old]} -> {target}")
            for old in sorted(result.deletions, key=label.__getitem__):
                print(f"  {label[old]} -> (supprimé)")
            if dry_run:
                continue
            await upsert_lemmas(db, code, words, frequencies=zipfs)
            await relemmatize.apply(db, code, result, {w.lemma: w.pos for w in words})
            await db.commit()
            for target in LANGUAGES:
                if target != code:
                    await dictionary.fill_translations(db, code, target)
    if dry_run:
        print("Simulation : rien n'a été modifié.")


def _threaded(iterator: Iterator, maxsize: int = 20_000) -> Iterator:
    """Runs a blocking iterator (download + parsing) in a thread."""
    q: queue.Queue = queue.Queue(maxsize)
    done = object()

    def run():
        try:
            for item in iterator:
                q.put(item)
        except BaseException as exc:  # re-raised on the consumer side
            q.put(exc)
        q.put(done)

    threading.Thread(target=run, daemon=True).start()
    while (item := q.get()) is not done:
        if isinstance(item, BaseException):
            raise item
        yield item


async def import_dictionary(source: str) -> None:
    from babylanguage.main import sync_languages

    await sync_languages()
    print(f"Import du dictionnaire depuis {source}…")
    senses = _threaded(dictionary.parse_dump(source))

    async with SessionLocal() as db:
        # Parsing (thread) fills the queue while the import (COPY) drains it.
        count = await dictionary.import_dictionary(db, senses)
    print(f"{count} sens importés. Calcul des traductions…")
    await fill_all_translations(overwrite=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="babylanguage")
    sub = parser.add_subparsers(dest="command", required=True)
    seed_cmd = sub.add_parser("seed", help="Importer les lemmes fréquents")
    seed_cmd.add_argument("--languages", default=",".join(LANGUAGES))
    seed_cmd.add_argument("--top", type=int, default=30_000, help="Formes fréquentes à analyser")
    dict_cmd = sub.add_parser("dictionary", help="Importer le Wiktionnaire et traduire")
    dict_cmd.add_argument(
        "--source", default=dictionary.KAIKKI_URL, help="Fichier .jsonl(.gz) local ou URL"
    )
    relem_cmd = sub.add_parser(
        "relemmatize", help="Appliquer les règles de segmentation aux données existantes"
    )
    relem_cmd.add_argument("--languages", required=True)
    relem_cmd.add_argument("--top", type=int, default=30_000, help="Formes fréquentes à analyser")
    relem_cmd.add_argument("--dry-run", action="store_true", help="Afficher sans modifier")
    args = parser.parse_args()
    if args.command == "seed":
        codes = [c.strip() for c in args.languages.split(",") if c.strip()]
        for code in codes:
            get_language(code)
        asyncio.run(seed(codes, args.top))
    elif args.command == "dictionary":
        asyncio.run(import_dictionary(args.source))
    elif args.command == "relemmatize":
        codes = [c.strip() for c in args.languages.split(",") if c.strip()]
        for code in codes:
            get_language(code)
        asyncio.run(relemmatize_languages(codes, args.top, args.dry_run))
