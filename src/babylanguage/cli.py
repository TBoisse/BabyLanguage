"""Administration commands.

    uv run babylanguage seed [--languages fr,ja] [--top 30000]
    uv run babylanguage dictionary [--source data/kaikki-en.jsonl.gz]

`seed` fills `lemmas` from the wordfreq frequency lists: each frequent form is analysed as
an isolated word, filtered by the rules (general + source language), and a lemma's
frequency is the sum of the frequencies of its forms.

`dictionary` imports Wiktionary (kaikki.org, ~530 MB compressed, streamed) then computes the
translations of every lemma for every language pair.
"""

import argparse
import asyncio
import math
import queue
import threading
from collections import defaultdict
from collections.abc import Iterator

from wordfreq import top_n_list

from babylanguage.db import SessionLocal
from babylanguage.languages import LANGUAGES, get_language
from babylanguage.nlp.pipeline import _frequencies, analyze_form, from_wordfreq, lemma_reading
from babylanguage.nlp.rules import RuleContext, Word
from babylanguage.services import dictionary
from babylanguage.services.lemmas import upsert_lemmas


def build_lemmas(code: str, top: int) -> tuple[list[Word], dict[str, float]]:
    freqs = _frequencies(code)
    # No target language when seeding: only general and source-language rules apply.
    ctx = RuleContext(source=code, target="")
    total: defaultdict[str, float] = defaultdict(float)
    words: dict[str, Word] = {}
    for form in top_n_list(code, top):
        word = analyze_form(from_wordfreq(form, code), code, ctx)
        if word is None:
            continue
        total[word.lemma] += freqs.get(form, 0.0)
        words.setdefault(word.lemma, word.with_(reading=lemma_reading(word.lemma, code)))
    zipfs = {k: round(math.log10(f) + 9, 3) if f > 0 else 0.0 for k, f in total.items()}
    return list(words.values()), zipfs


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
        words, zipfs = await asyncio.to_thread(build_lemmas, code, top)
        async with SessionLocal() as db:
            await upsert_lemmas(db, code, words, frequencies=zipfs)
            await db.commit()
        print(f"{code}: {len(words)} lemmes")
    await fill_all_translations(overwrite=False)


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
    args = parser.parse_args()
    if args.command == "seed":
        codes = [c.strip() for c in args.languages.split(",") if c.strip()]
        for code in codes:
            get_language(code)
        asyncio.run(seed(codes, args.top))
    elif args.command == "dictionary":
        asyncio.run(import_dictionary(args.source))
