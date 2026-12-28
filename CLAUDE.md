# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

BabyLanguage: a language vocabulary learning app. The user writes in French; reply in French. **Code comments, docstrings and documentation are written in English**; the UI and every user-facing message (errors included) stay in French.

## Commands

```bash
uv sync --all-extras                 # dependencies + spaCy models (`models` extra) + STT (`stt` extra)
npm install && npm run css           # Tailwind v4 build -> src/babylanguage/static/css/app.css (not versioned)
npm run css:watch                    # while working on templates

docker compose up -d postgres        # database for local development
uv run alembic upgrade head
uv run babylanguage seed             # lemmas + frequencies for the 9 languages (~5 min); --languages fr,ja --top 30000
uv run babylanguage dictionary --source data/kaikki-en.jsonl.gz   # translations (without --source: streamed from kaikki.org)
uv run babylanguage relemmatize --languages es [--dry-run]        # after changing segmentation rules: fix existing data
uv run fastapi dev src/babylanguage/main.py

uv run pytest                        # tests; a single one: uv run pytest tests/test_srs.py::test_next_due
uv run ruff check src tests && uv run ruff format src tests
uv run alembic revision --autogenerate -m "..."   # after changing models.py (review the generated file)

docker compose up --build            # full stack, served through Kong on http://localhost:8000
docker compose exec app babylanguage seed && docker compose exec app babylanguage dictionary --source data/kaikki-en.jsonl.gz
```

Production (VPS 15.235.198.251): the host's nginx terminates HTTPS (existing Let's Encrypt certificate) on 443 and forwards to Kong on `127.0.0.1:8000`. On the VPS, with a `.env` holding `POSTGRES_PASSWORD` and `BL_SECRET_KEY`:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec app babylanguage seed
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec app babylanguage dictionary --source data/kaikki-en.jsonl.gz
```

`docker-compose.prod.yml`: Kong bound to `127.0.0.1:8000` only and trusting `X-Forwarded-For` (rate limiting per real client IP), Postgres not published, secure cookies, `restart: unless-stopped`, required secrets. `docker/nginx/babylanguage.conf` is a reference nginx site (upload size 500m, 300 s timeouts, forwarded headers) — the user runs their own nginx.

`data/` (not versioned, excluded from the Docker build context, mounted read-only in `app`) holds the kaikki dump: `curl -L -o data/kaikki-en.jsonl.gz https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl.gz` (~530 MB). Import takes ≈ 3 min.

Configuration through environment variables prefixed with `BL_` (see `config.py`, `.env.example`). `tests/test_pipeline.py` is skipped when the `models` extra is not installed.

## Product specification (provided by the user)

- An **account** has several **profiles**; profile = source language (being learned) + target language (translations). Languages: fr, en, es, it, el, ru, ja, pt, nb (registry: `languages.py`, synced into the `languages` table at startup).
- Only **base forms** count (no conjugation/grammar), and only **nouns, adjectives, verbs, adverbs**, plus **city and country names** (user's decision; other proper nouns stay neutral).
- **Vocabulary** (main feature): words of the source language sorted by frequency in the language. Row = frequency rank, word (+ small reading underneath for ideographic languages), translation, number of encounters **per account**, "⋯" menu (unknown / à apprendre / learned / hide). Background: none = unknown, red = seen, orange = à apprendre (`to_learn`), yellow = en cours (`learning`), green = learned, transparent grey = hidden.
- **Extraction**: text, YouTube link (subtitles, otherwise free speech-to-text), any video. Increments encounters; result sorted by occurrences in the source then frequency in the language, same display as the vocabulary. Source not in the source language → error; passages in another language are ignored.
- **Learning** (Anki style): every day `n` reviews of words **en cours** that are due + `m` new words **à apprendre** (profile settings `daily_known` / `daily_learning`), drawn uniformly. **Learned words are never drawn** (neither learned nor reviewed). "À apprendre" is set by the user; "en cours" cannot be set: a word becomes it with its first review (any rating). Buttons Encore (degree → 0, back to the end of today's stack), Difficile (+1), Correct (+"normal"). Degree = bounded positive integer.
- **Training program** (website only for now): one month, started by choosing 5 analysed texts. Parts: vocabulary (the daily stack above, every day), reading (each text 10 times), listening (hear a sentence, write it), speaking (read a sentence aloud), writing (fill in the blank): 20 sentences per kind, drawn independently for each kind (a sentence may be used by several), each gone through 5 times. Sentences have 5 to 12 words, come from the chosen texts and are fixed when the program starts. Each part can be switched off in the profile. User's decisions: 3 attempts per exercise (and 3 listens for listening), then the solution is shown and the pass counts whatever the result; no training at all on the website, vocabulary included, until the 5 texts are chosen (unless only vocabulary is switched on).
- **Never modify `mobile/`** unless the user explicitly asks for it (user's decision).
- **UI**: primary `#0a0a0a`, accent `#22c55e`, no gradients, at most one large text per page, no useless text; the goal is quality of life. Mobile: bottom bar with 5 icons (Planning, Extraire, Vocabulaire, Apprendre, Profil), active icon slightly larger with its title underneath. Desktop: home = user summary + profile summary on one line, agenda below.
- **Imposed stack**: Python 3.13, FastAPI, PostgreSQL, Kong, docker compose, `pyproject.toml` + uv, website in plain HTML/JS + Tailwind v4 + Jinja2. Mobile: native Android app in `mobile/`, **Kotlin + Jetpack Compose** built locally with Gradle (user's decision: replaced the Expo app to build the APK locally; iOS postponed).
- **No file storage for now** (MinIO dropped at the user's request; the open-source project is archived anyway). An uploaded video is written to a temporary file (`BL_UPLOAD_DIR`), transcribed then deleted; only its metadata (name, size, SHA-256) is kept so it never has to be uploaded again (`services/uploads.py`). Same principle for an already processed YouTube link.
- Maximum interval between two reviews: **30 days**. Moving a word from "en cours" to "learned": **manual** (user's decision).

## Architecture

`src/babylanguage/`:
- `api/`: JSON API under `/api`, used by the website's JS and meant for the mobile app. JWT auth: `Bearer` header (mobile) **or** `access_token` cookie (web) — `security.py`.
- `web/routes.py`: Jinja2 pages. Pages are rendered server-side; interactions ("⋯" menu, learning session, extraction polling, infinite scroll) go through the API from `static/js/app.js`. The website's current profile lives in the `profile_id` cookie (switching profile stays on the Profile tab). Web routes reuse the functions of the `api/` modules (e.g. `create_text_extraction`) rather than duplicating logic.
- `services/`: async business logic (SQLAlchemy 2 async + asyncpg). `vocabulary._rows_query` is the query shared by the main list and the extraction results.
- `nlp/`: synchronous pipeline (called through `asyncio.to_thread`):
  1. `detection.language_spans` (lingua): one language per **sentence** (`sentences()`: final punctuation or blank line; a single line break does not end a sentence, subtitles are cut mid-sentence). lingua's own `detect_multiple_languages_of` was dropped: it split monolingual Spanish into fr/pt/nl. Sentences under 15 letters are not judged (kept in the source). Majority language (by letters) ≠ source → `WrongLanguageError`. Aliases for common confusions (ja←Chinese, nb←Danish/Nynorsk). Limit: an unpunctuated transcript is one sentence, so foreign passages inside it are not filtered. Before analysis, `run_extraction` applies `detection.join_sentence_lines`: a single line break not preceded by final punctuation becomes a space (nothing in Japanese); line breaks after a sentence end and blank lines are kept. The stored `source_text`/`segments` (annotated text) are the joined text.
  2. `pipeline.analyze`: text → **segments** whose concatenation gives back exactly the text; a segment = lexical unit (possibly several tokens) with its base form, or neutral text. Used both for counting and for the coloured annotated text.
     - Japanese: `japanese.py` = port of the user's kuromoji extension (`editText`: verb/auxiliary streaks 飲んでいる→飲む, サ変+する, adjective+auxiliary, attached prefixes, parentheses ignored except 「」) on **MeCab + IPADIC** (fugashi), which yields exactly kuromoji's fields. Reading = IPADIC reading of the lemma, in hiragana.
     - Other languages: spaCy `*_core_*_md` (the `sm` models lemmatise much worse); AUX tokens right before a VERB form one unit ("a mangé" → manger).
     - Spanish: `spanish.py` lemmatises "vosotros" forms (sabéis, hayáis, decís, fuisteis, hablad…), which the model mis-tags (wrong person/number, even INTJ/PROPN). It reruns spaCy's own 2nd person plural lemmatizer rules and keeps a candidate only if it is in spaCy's verb index; rule order = indicative before subjunctive (creéis → creer). Applied per token before AUX grouping (hayáis comido → comer); a capital not starting a clause is a proper noun (París, Solís).
     - Spanish: `spanish.corrected_lemma` (per token, before AUX grouping) fixes spaCy lemmas, only by replacing them with known words: enclitic pronouns lemmatised with the verb (hacerlo → "hacer él" → hacer; also dárselo, cuéntanos, dime via a closed list of one-syllable imperatives), conjugated verbs left as is (estás → estar, through spaCy's verb rules, most frequent known infinitive), nouns taken for plurals (dios → "dio"), feminine adjectives (buenas → bueno). spaCy's verb/noun/adj indexes are incomplete (juntar, bueno missing). Guards, each added after a real false positive found by diffing the whole seed (30,000 forms, before/after): a form that is a known noun/adjective is not turned into a verb (sal, masacres); an **isolated** form (seed) is only conjugated back if spaCy tags it VERB in ≥ 5 of 6 minimal sentences (`_CARRIERS`: rejects sudeste, regio, paralela) and the lemma spaCy gives there comes first (cueste → costar); enclitics are only split after an infinitive, an accented imperative/gerund or a short imperative (not piquete, sudeste); no frequency-based guesses (focas → foco). `rules_by_language`: apocopes (buen/gran/mal/primer/tercer), "través" dropped (only in "a través de"). With the **lexicon** (`services/lexicon.py`: dictionary terms of the language, proper names excluded, plus verb and adjective senses; `nlp/lexicon.Lexicon`, passed by extraction, seed and relemmatize like the places): missing accents are restored only for a word the dictionary does not know, towards a known and clearly more frequent spelling (dia → día, salio → salir; never campana → campaña, ano → año; no n → ñ); an isolated form with an invented lemma keeps its own text if it is a dictionary word (terraza ← "terrazar"), else is dropped (christian, maría); dictionary verbs complete spaCy's index (atreverse → atrever) but spaCy's index wins between candidates; a feminine adjective tagged VERB goes to its masculine only if that is a dictionary adjective (digna → digno, not arregla → arreglo); voseo imperatives without accent (dejalo, cuidate). Pronouns (vos, contigo) and "sea" are not words. The seed skips forms that are places unless they are also dictionary words (como, amarillo). Remaining known errors: lowercase first names in the frequency list (lucio → lucir, américo), crees left as is.
     - Frequency = Zipf from `wordfreq.get_frequency_dict` (not `zipf_frequency`, which needs MeCab-unidic for Japanese).
     - Places: `_match_place` looks up the longest run of units (surface form or lemmas, so Москве → Москва, "San Petersburgo") in the gazetteer passed to `analyze(places=…)`; it must start and end with a capital and contain a PROPN ("Nice to meet you" stays an adjective). The unit becomes a `Word(place=True, pos="PROPN")` whose lemma keeps its capital.
  3. `rules.py`: rules applied to units, in layers **general → source language → target language → pair**, registered with `@rule(source=…, target=…)`. Specific rules go in `rules_by_language.py`; the user will provide them over time.
  4. `media.py`: YouTube subtitles (`youtube-transcript-api`), otherwise yt-dlp + faster-whisper (the language is not forced on Whisper: lingua validates it afterwards).
- `services/dictionary.py`: **translations** of base forms through the English Wiktionary (kaikki.org, CC BY-SA). Each sense of an English word has a translation table: it is the pivot for the 72 pairs (chien ↔ 犬 via `dog`/"animal"). Senses are ranked by `weight` = Zipf of the English word + log2(number of languages in the table) + a bonus when the part of speech matches. Russian: stress marks and ё normalised for lookups, kept for display (`nlp/normalize.py`, shared with the gazetteer).
- Translation of a word only found in a fixed phrase: when no direct sense is translated, the senses of "word + de/a/en/con/por/que/se" are used (acerca → à propos de, depender → dépendre de). Untranslated by nature: participles used as adjectives (publicado) and the few words whose Wiktionary tables have no French (suficiente).
- **Place gazetteer** (`place_names`, filled by the `dictionary` command, `dictionary.parse_places`): English `name` entries filed under a city/country category (`Cities in …`, `Countries in …`, `… capitals`; not villages/rivers/regions) give their capitalised translations, leading article stripped ("le Japon"). kaikki often attaches a table to the wrong sense, so tables are judged by their label: kept unless it names something else (river, island…); for an entry that is also a given name/surname only explicit place labels ("capital of France") count (Anna, Hannah, March excluded; Nancy, Victoria accepted). English name kept only if at least one translation was. `services/places.py` caches it per language (10 min TTL: the CLI runs in another process); `run_extraction` passes it to the pipeline. `zipf` lowercases and asks `wordfreq.word_frequency` for multi-word names. Alternatives rejected after testing: WordNet/OMW (wrong main sense, no Russian), Argos (empty results/mistranslations on isolated words), Google via deep-translator (blocked), JMdict (English only).
- `services/extraction.run_extraction` opens its own session: run directly for a text, as a `BackgroundTasks` task for YouTube/video (no dedicated task queue: at startup, video extractions left in progress are marked as failed and temporary files deleted). Stores the transcript (`source_text`), the compact annotated text (`segments` = `[[text, lemma_id|None], …]`), then translates new lemmas into the profile's target language.
- `services/relemmatize.py` + `babylanguage relemmatize`: reseeds, then lemmas the rules no longer produce are deleted when unused, otherwise run through the corrections (`relemma`) and merged into the right lemma (encounters and extraction counts added, the most advanced word state kept, annotated text and `word_count` rewritten, study items/review logs moved) or deleted; then missing translations are filled. Tested on a copy of the dev DB (`--dry-run` lists the merges).
- **Training program**: quantities, duration and daily pace in `training.py` (`daily_quota`: what is left spread over the remaining days, so missed days are caught up progressively; after the last day everything left is due). `nlp/exercises.py`: `pick_sentences` (from the stored `segments`; sentences with digits, sound descriptions or no vocabulary word are left out; Japanese words = MeCab tokens) and `correct` (case and punctuation ignored, accents kept; Japanese compared by reading). `services/program.py` draws the items at the start, `api/program.py` corrects (`check`, `speech`) and counts attempts and listens on the item (`attempts`, `listens`, reset after each pass). `passes` is for texts only: the other passes are recorded by the last answer. Before that, `pieces` hides the solution (missed words blanked in a dictation, nothing for a filled blank). Web: `/learn` = today's parts, `/learn/next` = first unfinished part, `/learn/vocabulary`, `/learn/<kind>`.
  - Listening uses the browser's `speechSynthesis` (voices depend on the device). Speaking: `MediaRecorder` (HTTPS or localhost only) → faster-whisper with the language forced; the recording is only held in memory.
- `cli.py`: `seed` analyses the most frequent wordfreq forms (same segmenter as extraction) and sums their frequencies per lemma; with no target language, only general and source-language rules apply. `dictionary` imports Wiktionary (asyncpg COPY) then recomputes every translation.
- `mobile/`: Kotlin + Jetpack Compose app (AGP 8.13, Kotlin 2.2, Compose BOM, Navigation Compose, OkHttp + kotlinx.serialization), same 5 tabs as the website, talks only to the JSON API with a Bearer token (`data/Api.kt`; token and active profile in app-private SharedPreferences, `data/Session.kt`). Screens in `ui/screens/`, extraction result in `ExtractionScreen.kt`. See `mobile/README.md` (SDK install, server URL, WSL2 networking, signing).
  - Commands (in `mobile/`, JDK 17 + `ANDROID_HOME`): `./gradlew assembleDebug`, `./gradlew assembleRelease` (APK in `app/build/outputs/apk/`), `./gradlew lint`.
  - Server URL = `BuildConfig.API_URL`, fixed at build time: `https://15.235.198.251` by default, `api.url=` in `mobile/local.properties` to override. Release builds are HTTPS only; debug builds allow cleartext (local server).
  - Release signing: `mobile/keystore.properties` (git-ignored); without it the release APK is signed with the debug key.

### Data model (non-obvious points)

- `lemmas`: unique per (language, text); `pos` = first part of speech seen; sorted by `zipf`.
- Rank shown to the left of each word (vocabulary and extraction): `row_number()` over `zipf` computed on the whole language **before** filters (`vocabulary._ranks`), so it stays stable while searching/filtering; no rank when `zipf = 0` (word missing from the frequency lists).
- Encounters at account level (`account_lemmas`), state per profile (`profile_words`). No `profile_words` row = unknown. An extraction moves `unknown` → `seen` (even a word manually set back to unknown).
- `extractions.title` = title chosen by the user (optional at creation, editable at any time through `PATCH /api/extractions/{id}`, empty = back to the default). The displayed title is `Extraction.display_title`: custom title, otherwise the first 10 words of the text/transcript (`text_excerpt`, capped at 80 characters for languages without spaces), otherwise the file name/URL while a video is pending. The API exposes both (`title` = displayed, `custom_title`). Reusing an already processed video/YouTube link with a title renames it.
- Deleting extractions (`services.extraction.delete_extractions`, multi-selection on web and mobile, `POST /api/profiles/{id}/extractions/delete`): user's decision — their encounters are subtracted from `account_lemmas`, a word left with no encounter goes from `seen` back to `unknown`; `to_learn`/`learning`/`known` are untouched. Extractions still pending/processing cannot be deleted (409): their background task would keep writing.
- `hidden` is independent from the status; the front end computes `data-state` (hidden wins) for the colour.
- `study_sessions`/`study_items`: today's stack (day in the account's time zone) is drawn only by the learning screen (the planning shows a read-only `learning.preview`), and topped up to n/m each time it is opened: every word drawn today, done or not, counts towards its quota. `study_kind`: `review` (n) / `new` (m).
- `programs`: at most one per profile (stopping it deletes it). `program_items` = the 5 texts + 60 sentences (drawn even for the parts switched off); `program_passes` = one row per time an item was gone through. A text used by a program cannot be deleted (409). `profiles.train_*` only affects the website: the study API ignores it.
- The degree and `due_on` only apply to words **en cours**; Encore sets `due_on` to today so an unfinished stack brings the word back the next day. Setting a word to à apprendre resets its degree.

### Known pitfalls

- YouTube blocks the VPS's IP address ("Sign in to confirm you're not a bot"), for subtitles and yt-dlp alike: `BL_YOUTUBE_PROXY` (residential HTTP proxy) sends both through a proxy.
- Kong: routes use `preserve_host: true` and static URLs are relative (`url_for(...).path`); otherwise the app generates links to `http://app:8000`.
- `av` pinned `<19` in the `stt` extra: faster-whisper 1.2.1 calls `av.open(metadata_errors=…)`, removed in PyAV 19.
- wordfreq writes Greek without final sigma (`τουσ`): `pipeline.from_wordfreq` / `wordfreq_key` do the conversion.
- JS tabs (`[data-tab]`/`[data-panel]`): the `flex` class is only added to panels marked `data-flex` (the annotated text must stay in normal flow).
- Dictionary: translations and senses tagged vulgar/offensive are excluded; kana readings (`alt`) are not indexed (homophones).

## Provisional decisions / open points

- `srs.py`: interval = shifted Fibonacci (user's decision: degree 1 = 1 d, 2 = 2 d, 4 = 5 d → 1, 1, 2, 3, 5, 8, 13, 21, then 30 = cap from degree 8), `MAX_DEGREE = 10`, Correct = +2. The whole formula lives in this file; the user will specify how the degree is used.
- `lemmas.pos` = part of speech of the first occurrence: it can push the wrong sense first when translating ("study" first seen as a noun -> "étude" rather than "étudier").
- The original extension's settings (skip katakana/adverbs/numbers, particle colouring) are not exposed yet.
- Imperfect lemmatisation depending on the language (e.g. ru `больший`, nb `hunde`, el forms not lemmatised): to be fixed with per-language rules.
