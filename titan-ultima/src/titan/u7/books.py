"""Ultima VII's books, scrolls, signs, plaques and gravestones.

Their texts are in the usecode of their shapes, one for each *quality* an object can have
(:mod:`titan.u7.usecode_run` runs it). Some books have a function of their own instead of
their shape's, with more texts in it; those come after the shape's here, from number
:data:`MORE` on.
"""

from __future__ import annotations

__all__ = ["MORE", "BookKind", "Reading", "read_books", "text_there"]

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from titan.u7.flag_uses import find_callers
from titan.u7.function_names import function_shape
from titan.u7.usecode_analysis import U7UsecodeWorld
from titan.u7.usecode_run import Shown, UsecodeRunner

MORE = 1000
"""The texts of a kind's second function have this added to their quality, of its third twice
that."""
QUALITIES = 256

_RUNES = str.maketrans(
    {"(": "th", ")": "ee", "*": "ng", "+": "ea", ",": "st", "|": " ", "~": " "}
)
"""Runes that stand for two letters, which the scripts write as a sign; and the space."""


@dataclass(frozen=True)
class Reading:
    """One text and the objects that have it."""

    text: str
    """``*`` starts a page, a new line a line."""
    function: int
    quality: int
    shape: int


@dataclass
class BookKind:
    """The books of one name: the scrolls, the plaques."""

    name: str
    shapes: list[int] = field(default_factory=list)
    texts: dict[int, Reading] = field(default_factory=dict)


def _plain(shown: Shown) -> str:
    if shown.kind == "book":
        return shown.text.replace("~", "\n").replace("@", '"').replace("\t", " ")
    lines = []
    for line in shown.text.split("\n"):
        # Capitals are ordinary letters, not runes.
        plain = line if line.isupper() else line.translate(_RUNES)
        lines.append(plain.replace("@", '"').strip())
    return "\n".join(lines)


def _readings(runner: UsecodeRunner, function: int, shape: int) -> dict[int, Shown]:
    """What *function* shows for every quality. What it shows for all it has no text for is
    left out."""
    found = {
        quality: shown
        for quality in range(QUALITIES)
        if (shown := runner.run(function, shape, quality)) is not None
    }
    same = Counter(found.values()).most_common(1)
    if not same:
        return {}
    usual, count = same[0]
    if count == len(found) == QUALITIES:  # the quality doesn't matter
        return {0: usual}
    if count > 2:
        return {quality: shown for quality, shown in found.items() if shown != usual}
    return found


def read_books(
    usecode: U7UsecodeWorld, game: str, name_of: Callable[[int], str]
) -> list[BookKind]:
    """Every kind of book, scroll and sign in *usecode*, which is of *game* ``"bg"`` or
    ``"si"``. *name_of* names a shape."""
    runner = UsecodeRunner(usecode, game)
    showing = [number for number in sorted(usecode.definitions) if runner.shows(number)]
    kinds: dict[str, BookKind] = {}
    others = []
    for function in showing:
        shape = function_shape(function)
        if shape < 0:
            others.append(function)
            continue
        name = name_of(shape) or f"shape {shape}"
        kind = kinds.setdefault(name, BookKind(name))
        kind.shapes.append(shape)
        _add(kind, function, shape, _readings(runner, function, shape))
    if others:
        callers = find_callers(usecode, others)
        books = max(
            (k for k in kinds.values() if "book" in k.name.casefold()),
            key=lambda k: len(k.texts),
            default=None,
        )
        for function in others:
            by = {function_shape(number) for number in callers.get(function, ())}
            kind = next((k for k in kinds.values() if by & set(k.shapes)), books)
            if kind is None:
                kind = books = kinds.setdefault("book", BookKind("book"))
            shape = kind.shapes[0] if kind.shapes else 0
            _add(kind, function, shape, _readings(runner, function, shape))
    return [kind for kind in kinds.values() if kind.texts]


def text_there(runner: UsecodeRunner, reading: Reading) -> str:
    """What a thing with *reading* says by the functions *runner* has, which can be those of the
    game without its mod; ``""`` for nothing."""
    shown = runner.run(reading.function, reading.shape, reading.quality)
    return _plain(shown) if shown else ""


def _add(kind: BookKind, function: int, shape: int, shown: dict[int, Shown]) -> None:
    """Add what *function* shows to *kind*, but for what is there already."""
    there = {reading.text for reading in kind.texts.values()}
    functions = {reading.function for reading in kind.texts.values()}
    first = MORE * len(functions)
    for quality, what in shown.items():
        text = _plain(what)
        if text.replace("*", "").strip() and (text not in there or not first):
            kind.texts[first + quality] = Reading(text, function, quality, shape)
