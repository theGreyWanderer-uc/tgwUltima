"""Ultima VIII's books, scrolls, plaques and gravestones.

Their texts are in the usecode of their shapes, one for each *quality* an object can have
(:mod:`titan.u8.usecode_run` runs it). A book's title is what the game says when one looks at
it. A few texts are in the scripts and no quality shows them: those are here too, from number
:data:`UNSEEN` on.
"""

from __future__ import annotations

__all__ = ["MORE", "UNSEEN", "Reading", "read_books"]

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterator, Mapping

from titan.u8.usecode_run import (
    BARK,
    LOOK,
    READERS,
    USE,
    UsecodeClasses,
    UsecodeRunner,
)

MORE = 1000
"""The texts only another shape has, with one of its own for a logbook, have this added to
their quality, of the next such shape twice that."""
UNSEEN = 9000
QUALITIES = 256


@dataclass(frozen=True)
class Reading:
    """One text and the objects that have it."""

    text: str
    """``*`` starts a page, or a line of a plaque; a new line is a line."""
    title: str
    """What the game says when one looks at it: ``"The Art of Flame"``, ``"gravestone"``."""
    class_id: int
    class_name: str
    quality: int
    """-1 for one no quality shows."""


def read_books(classes: UsecodeClasses) -> dict[str, dict[int, Reading]]:
    """Every text there is to read, by what kind of thing it's on (:data:`READERS`)."""
    runner = UsecodeRunner(classes)
    shown: dict[str, dict[int, dict[int, str]]] = defaultdict(dict)
    for number in classes.readers():
        for kind, texts in _of_class(runner, number).items():
            shown[kind][number] = texts
    found: dict[str, dict[int, Reading]] = {}
    for kind, by_class in shown.items():
        readings = found[kind] = {}
        there: set[str] = set()
        first = 0
        # The shape with the most texts has the numbers people know.
        for number in sorted(by_class, key=lambda n: (-len(by_class[n]), n)):
            new = {q: text for q, text in by_class[number].items() if text not in there}
            there |= set(new.values())
            for quality, text in new.items():
                title = next(
                    (t for f, t in runner.run(number, LOOK, quality) if f == BARK), ""
                )
                readings[first + quality] = Reading(
                    text, title.strip(), number, classes.names[number], quality
                )
            first += MORE if new else 0
    for number, (kind, class_id, text) in enumerate(_unseen(classes, shown), UNSEEN):
        found.setdefault(kind, {})[number] = Reading(
            text, "", class_id, classes.names[class_id], -1
        )
    return found


def _of_class(runner: UsecodeRunner, number: int) -> dict[str, dict[int, str]]:
    """What the things of a class show, by kind and quality. What they show for every quality
    without a text is there once, at the lowest."""
    found: dict[str, dict[int, str]] = defaultdict(dict)
    for quality in range(QUALITIES):
        for function, text in runner.run(number, USE, quality):
            if function in READERS and text.strip():
                found[READERS[function]].setdefault(quality, text)
    for texts in found.values():
        usual, count = Counter(texts.values()).most_common(1)[0]
        if count > 2:
            for quality in [q for q, text in texts.items() if text == usual][1:]:
                del texts[quality]
    return found


def _unseen(
    classes: UsecodeClasses, shown: Mapping[str, Mapping[int, Mapping[int, str]]]
) -> Iterator[tuple[str, int, str]]:
    there = {
        (kind, text)
        for kind, by_class in shown.items()
        for texts in by_class.values()
        for text in texts.values()
    }
    for number, function, text in classes.readings():
        key = READERS[function], text
        if key not in there and text.strip():
            there.add(key)
            yield key[0], number, text
