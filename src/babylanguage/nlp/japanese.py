"""Japanese segmentation: Python port of the kuromoji browser extension (`editText`).

MeCab + IPADIC (via fugashi) yields exactly the same fields as kuromoji (pos,
pos_detail_1, conjugated_form, basic_form, reading…), so the rules carry over unchanged:
tokens are grouped into lexical units (飲ん|で|いる -> 飲んでいる, 勉強|し|まし|た ->
勉強しました, 美味しかっ|た -> 美味しかった), the base form is the one of the unit's first
token, prefixes are attached to the following word and text inside parentheses (except
「」) is ignored.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import cache, lru_cache
from itertools import zip_longest

import fugashi
import ipadic

# IPADIC -> Universal POS (kept categories: NOUN, ADJ, VERB, ADV).
_POS = {
    "名詞": "NOUN",
    "動詞": "VERB",
    "形容詞": "ADJ",
    "副詞": "ADV",
    "連体詞": "DET",
    "接続詞": "CCONJ",
    "助詞": "ADP",
    "助動詞": "AUX",
    "感動詞": "INTJ",
    "フィラー": "INTJ",
    "記号": "PUNCT",
    "接頭詞": "X",
}
_NOUN_DETAILS = {"数": "NUM", "固有名詞": "PROPN", "代名詞": "PRON", "接尾": "PART"}


@dataclass(frozen=True, slots=True)
class Token:
    surface: str
    gap: str  # text (whitespace) preceding the token in the source
    pos: str
    pos_detail_1: str
    pos_detail_2: str
    conjugated_form: str
    basic_form: str
    reading: str


@dataclass(frozen=True, slots=True)
class Unit:
    text: str
    lemma: str | None  # None: not a word (symbol, text inside parentheses, unknown…)
    pos: str  # Universal POS of the unit's head token


@cache
def _tagger() -> fugashi.GenericTagger:
    return fugashi.GenericTagger(ipadic.MECAB_ARGS)


def _field(feature: tuple, index: int) -> str:
    return feature[index] if len(feature) > index else "*"


def tokenize(text: str) -> list[Token]:
    """IPADIC tokens, with the text in between so the source can be rebuilt exactly."""
    tokens: list[Token] = []
    cursor = 0
    for node in _tagger()(text):
        start = text.find(node.surface, cursor)
        if start < 0:  # should not happen; stay aligned with the source
            start = cursor
        f = node.feature
        tokens.append(
            Token(
                surface=node.surface,
                gap=text[cursor:start],
                pos=_field(f, 0),
                pos_detail_1=_field(f, 1),
                pos_detail_2=_field(f, 2),
                conjugated_form=_field(f, 5),
                basic_form=_field(f, 6),
                reading=_field(f, 7),
            )
        )
        cursor = start + len(node.surface)
    if cursor < len(text):
        tokens.append(Token("", text[cursor:], "記号", "空白", "*", "*", "*", "*"))
    return tokens


def universal_pos(token: Token) -> str:
    if token.pos == "名詞":
        if token.pos_detail_2 == "助動詞語幹":  # 壊した|よう|です, 降る|そう|だ
            return "AUX"
        # Kind of place after its name (ハバナ|港, 東京|駅): a word of its own, unlike the
        # other suffixes (さん, 的, 歳…).
        if token.pos_detail_1 == "接尾" and token.pos_detail_2 == "地域":
            return "NOUN"
        if token.surface == "港":  # alone, IPADIC only knows it as an organisation name
            return "NOUN"
        return _NOUN_DETAILS.get(token.pos_detail_1, "NOUN")
    if token.pos == "動詞" and token.pos_detail_1 == "接尾":  # れる, られる, させる…
        return "AUX"
    return _POS.get(token.pos, "X")


def _is_verb(token: Token) -> int:
    """0: not a verb, 2: verb or auxiliary, 1: uncertain (サ変, て/で) or end of a streak."""
    if token.pos in ("動詞", "助動詞"):
        return 2
    if token.pos_detail_1 == "サ変接続" or token.basic_form in ("て", "で"):
        return 1
    return 0


def _is_adjective(token: Token) -> int:
    return 2 if token.pos == "形容詞" else 0


def _is_katakana(text: str) -> bool:
    return all("ァ" <= c <= "ヺ" or c == "ー" for c in text)


def _unit(text: str, head: Token | None, skip: bool) -> Unit:
    if head is None:
        return Unit(text, None, "X")
    pos = universal_pos(head)
    lemma = None if skip or head.basic_form == "*" else head.basic_form
    return Unit(text, lemma, pos)


def units(text: str) -> Iterator[Unit]:
    tokens = tokenize(text)
    current = ""  # surface of the unit being built
    head: Token | None = None
    skip = False
    paren_open = paren_close = False
    is_verb = is_adjective = 0

    for i, token in enumerate(tokens):
        if token.gap:
            if current:
                current += token.gap
            else:
                yield Unit(token.gap, None, "SPACE")
        if not token.surface:
            continue
        prefix = current
        current += token.surface
        if token.pos == "接頭詞":  # prefix: attached to the following word
            continue
        if is_verb == 0 and is_adjective == 0 and not paren_open and not paren_close:
            head = token  # start of a new unit
            if prefix and _is_katakana(current):
                # Loanword missing from IPADIC, cut after what looks like a prefix
                # (ド|ローン, drone, is not a ローン, loan): one word.
                head = replace(token, basic_form=current)
            skip = False

        paren_open = paren_open or (token.pos_detail_1 == "括弧開" and token.surface != "「")
        paren_close = token.pos_detail_1 == "括弧閉"
        is_verb = _is_verb(token)
        is_adjective = _is_adjective(token)
        if paren_close:
            paren_open = False
        if paren_open:
            skip = True
            continue

        # The next token only extends the unit if it is adjacent (no whitespace in between).
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if nxt is not None and (nxt.gap or not nxt.surface):
            nxt = None

        # Verbs are split into several tokens (飲ん-で-いる): keep the streak going.
        if is_verb == 1 and nxt is not None:
            if nxt.basic_form == "する":  # サ変 noun + する
                is_verb = 2
                continue
            if nxt.basic_form in ("ます", "いる"):  # ～ている / ～ます form
                is_verb = 2
                continue
        if is_verb == 2 and nxt is not None:
            if token.conjugated_form in ("連用タ接続", "連用形") and nxt.basic_form in ("て", "で"):
                continue
            if (
                (nxt.pos == "助動詞" and nxt.basic_form != "です")
                or (nxt.pos == "動詞" and nxt.pos_detail_1 == "非自立")
                or nxt.pos_detail_1 == "接尾"
            ):
                continue
            if nxt.pos_detail_1 == "並立助詞":  # ～たり form: the streak ends after this token
                is_verb = 1
                continue
        if is_adjective == 2 and nxt is not None:
            if nxt.pos == "助動詞" and nxt.basic_form != "です":
                continue

        yield _unit(current, head, skip)
        current = ""
        head = None
        skip = False
        is_verb = is_adjective = 0
        paren_open = paren_close = False

    if current:
        yield _unit(current, head, skip)


def katakana_to_hiragana(text: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def has_kanji(text: str) -> bool:
    return any("一" <= c <= "鿿" or "㐀" <= c <= "䶿" for c in text)


_KANJI_RUN = re.compile(r"([一-鿿㐀-䶿々〆]+)")


# Digits whose reading changes before 時 (hours): IPADIC only gives the usual one.
_HOUR_READINGS = {"四": "ヨ", "七": "シチ", "九": "ク"}


def _kana_pattern(kana: str) -> str:
    """ヶ between kanji is read か, が or こ (一ヶ月, 関ヶ原)."""
    return "".join(
        "[けかがこ]" if c in "ヶヵケ" else re.escape(katakana_to_hiragana(c)) for c in kana
    )


def _ruby(token: Token) -> list[tuple[str, str | None]]:
    """Pieces of a token, the reading being only above its kanji (飲ん -> 飲|の, ん), never above
    kana: a token whose kana do not match its reading gets none."""
    if token.reading == "*" or not _KANJI_RUN.search(token.surface):
        return [(token.surface, None)]
    reading = katakana_to_hiragana(token.reading)
    parts = [part for part in _KANJI_RUN.split(token.surface) if part]
    pattern = "".join(
        "(.+?)" if _KANJI_RUN.match(part) else f"({_kana_pattern(part)})" for part in parts
    )
    if not (found := re.fullmatch(pattern, reading)):
        return [(token.surface, None)]
    return [
        (part, kana if _KANJI_RUN.match(part) else None)
        for part, kana in zip(parts, found.groups(), strict=True)
    ]


def furigana(texts: list[str]) -> list[list[tuple[str, str | None]]]:
    """Hiragana reading of the kanji of consecutive texts (segments of an annotated text): for
    each one, its pieces as (text, reading | None). They are read together, since the reading
    of a word depends on its context."""
    pieces: list[tuple[str, str | None]] = []
    tokens = tokenize("".join(texts))
    for token, following in zip_longest(tokens, tokens[1:]):
        if following and following.surface.startswith("時") and token.surface in _HOUR_READINGS:
            token = replace(token, reading=_HOUR_READINGS[token.surface])
        if token.gap:
            pieces.append((token.gap, None))
        pieces += _ruby(token)

    result = []
    rest = iter(pieces)
    piece, kana = "", None
    for text in texts:
        found: list[tuple[str, str | None]] = []
        missing = len(text)
        while missing:
            if not piece:
                piece, kana = next(rest)
                continue
            if len(piece) > missing:  # cut by the end of the text: its reading cannot be shared
                kana = None
            part, piece = piece[:missing], piece[missing:]
            missing -= len(part)
            if kana is None and found and found[-1][1] is None:
                found[-1] = (found[-1][0] + part, None)
            else:
                found.append((part, kana))
        result.append(found)
    return result


@lru_cache(maxsize=50_000)
def reading(lemma: str) -> str | None:
    """Hiragana reading of a base form, only when it contains kanji."""
    if not has_kanji(lemma):
        return None
    parts = [t.reading for t in tokenize(lemma) if t.surface]
    if not parts or "*" in parts:
        return None
    return katakana_to_hiragana("".join(parts))
