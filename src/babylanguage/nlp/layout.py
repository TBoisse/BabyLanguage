"""Reading order of the text lines found on an image (OCR): columns, rows, paragraphs."""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from math import atan2, cos, sin
from statistics import median

Point = tuple[float, float]

_MIN_COLUMN_LINES = 3  # on each side of a gutter: fewer is a list, a caption, a table
_PARAGRAPH_GAP = 1.0  # blank space between two rows, in line heights
_PAGE_NUMBER = re.compile(r"[\s\-–—·.|]*\d{1,4}[\s\-–—·.|]*")


@dataclass(frozen=True, slots=True)
class Line:
    """Upright box around a piece of text."""

    text: str
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top


def straighten(found: Iterable[tuple[str, Sequence[Point]]]) -> list[Line]:
    """(text, 4 corners from the top left, clockwise) -> lines, once the tilt of the photo is
    removed: otherwise the end of a line may be level with the start of the next one."""
    found = list(found)
    # Horizontal edge of long lines only: the angle of a short box means nothing.
    angles = [
        atan2(b[1] - a[1], b[0] - a[0])
        for _, (a, b, _c, d) in found
        if abs(b[0] - a[0]) > 3 * abs(d[1] - a[1])
    ]
    angle = -median(angles) if angles else 0.0
    lines = []
    for text, corners in found:
        xs = [x * cos(angle) - y * sin(angle) for x, y in corners]
        ys = [x * sin(angle) + y * cos(angle) for x, y in corners]
        lines.append(Line(text, min(xs), min(ys), max(xs), max(ys)))
    return lines


def _split(
    lines: list[Line], start: Callable[[Line], float], end: Callable[[Line], float]
) -> list[tuple[float, list[Line], list[Line]]]:
    """Every empty band crossing the whole block: (width, lines before, lines after)."""
    ordered = sorted(lines, key=start)
    bands = []
    reach = end(ordered[0])
    for i in range(1, len(ordered)):
        if (gap := start(ordered[i]) - reach) > 0:
            bands.append((gap, ordered[:i], ordered[i:]))
        reach = max(reach, end(ordered[i]))
    return bands


def _columns(lines: list[Line], height: float) -> list[tuple[float, list[Line], list[Line]]]:
    return [
        band
        for band in _split(lines, lambda b: b.left, lambda b: b.right)
        if band[0] > height / 2 and min(len(band[1]), len(band[2])) >= _MIN_COLUMN_LINES
    ]


def _blocks(lines: list[Line], height: float) -> list[list[Line]]:
    """Blocks in reading order (recursive cuts): columns first, otherwise the widest
    horizontal band, so that a title above two columns does not hide them."""
    if columns := _columns(lines, height):
        _, left, right = max(columns, key=lambda band: band[0])
        return _blocks(left, height) + _blocks(right, height)
    rows = _split(lines, lambda b: b.top, lambda b: b.bottom)
    for _, above, below in sorted(rows, key=lambda band: -band[0]):
        if _columns(above, height) or _columns(below, height):
            return _blocks(above, height) + _blocks(below, height)
    return [lines]


def _rows(lines: list[Line]) -> list[list[Line]]:
    """Lines at the same level, from left to right."""
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda b: b.top + b.bottom):
        middle = (line.top + line.bottom) / 2
        if rows and middle < median(b.bottom for b in rows[-1]):
            rows[-1].append(line)
        else:
            rows.append([line])
    return [sorted(row, key=lambda b: b.left) for row in rows]


def _block_text(lines: list[Line], height: float, space: str) -> str:
    text = ""
    bottom = 0.0
    for row in _rows(lines):
        if text:
            gap = min(b.top for b in row) - bottom
            text += "\n\n" if gap > _PARAGRAPH_GAP * height else "\n"
        text += space.join(b.text for b in row)
        bottom = max(b.bottom for b in row)
    return text


def _is_vertical(lines: list[Line]) -> bool:
    tall = sum(len(b.text) for b in lines if b.height > 1.5 * b.width)
    return tall > sum(len(b.text) for b in lines) / 2


def _turned(line: Line) -> Line:
    """Vertical writing seen as horizontal: columns, read from right to left, become rows."""
    return Line(line.text, line.top, -line.right, line.bottom, -line.left)


def page_text(lines: list[Line], code: str) -> str:
    """Text of an image in reading order. A line break is the end of a line of the image, a
    blank line separates paragraphs and columns."""
    lines = [b for b in lines if b.text.strip()]
    if not lines:
        return ""
    if code == "ja" and _is_vertical(lines):
        lines = [_turned(b) for b in lines]
    height = median(b.height for b in lines)
    blocks = _blocks(lines, height)
    texts = [_block_text(block, height, "" if code == "ja" else " ") for block in blocks]
    rows = "\n\n".join(texts).split("\n")
    if len(rows) > 1:  # page number at the top or the bottom
        if _PAGE_NUMBER.fullmatch(rows[0]):
            rows = rows[1:]
        if _PAGE_NUMBER.fullmatch(rows[-1]):
            rows = rows[:-1]
    return "\n".join(rows).strip()


_CUT_WORD = re.compile(r"([^\W\d_]+)[-‐¬]\n+([^\W\d_]+)")


def join_cut_words(text: str, known: Callable[[str], bool]) -> str:
    """Words cut at the end of a line ("exem-\\nple" -> "exemple"). The hyphen of a compound
    word is kept ("peut-\\nêtre")."""

    def replace(m: re.Match[str]) -> str:
        first, second = m.groups()
        if second[0].isupper():
            return f"{first}-{second}"
        whole = first + second
        compound = not known(whole) and known(first) and known(second)
        return f"{first}-{second}" if compound else whole

    return _CUT_WORD.sub(replace, text)
