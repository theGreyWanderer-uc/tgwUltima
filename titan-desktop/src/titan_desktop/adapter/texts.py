"""An opened set of texts (``titan.texts.TextSet``): books, names, conversations or scripts, and
how the page says them.

The page lists the texts by name. Beside the list are the lines (:class:`Lines`) of the current
one, with the words looked for marked. Names and messages (``Texts.short``) are whole in the
list already.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

from titan_desktop.adapter.screens import TextSet


@dataclass(frozen=True)
class Heading:
    """A line of the list: one text's number, its name or (a message) all of it, and a note."""

    number: int
    name: str = ""
    note: str = ""


@dataclass(frozen=True)
class Hit:
    """Where the words looked for are in a text."""

    excerpt: str
    count: int = 1


class Texts:
    """An opened set."""

    def __init__(self, opened: Any) -> None:
        self.short: bool = opened.short
        self.entries = tuple(
            Heading(e.index, " ".join(e.name.split()), e.note) for e in opened.entries
        )
        self._opened = opened
        self._all_read = self.short

    def read(self, number: int) -> Any:
        return self._opened.read(number)

    def find(
        self, words: str, between: Callable[[], object] = lambda: None
    ) -> dict[int, Hit]:
        """The texts with *words* in them, by number. The first time titan reads them all: that
        takes up to a few seconds, and *between* is called before each."""
        from titan.errors import TitanError

        for entry in () if self._all_read else self.entries:
            between()
            try:
                self._opened.read(entry.number)  # titan keeps it
            except TitanError:  # a damaged one, which titan passes over
                pass
        self._all_read = True
        return {
            hit.index: Hit(hit.excerpt, hit.count) for hit in self._opened.find(words)
        }


def _pattern(words: str) -> re.Pattern[str] | None:
    """What titan looks for: *words* as they stand, but for the space between them."""
    wanted = r"\s+".join(map(re.escape, words.split()))
    return re.compile(f"({wanted})", re.IGNORECASE) if wanted else None


class Lines:
    """The lines of one text. Each is put into a row when the window shows it: the longest
    script has thousands."""

    def __init__(self, text: Any = None, words: str = "") -> None:
        pages = text.pages if text is not None else ()
        self._lines = text.lines if text is not None else ()
        self._pattern = _pattern(words)
        self._starts: set[int] = set()  # the lines a new page starts with
        at = 0
        for page in pages[:-1]:
            at += len(page)
            self._starts.add(at)

    def __len__(self) -> int:
        return len(self._lines)

    @property
    def first(self) -> int:
        """The first line with the words looked for; 0 = none has them."""
        if self._pattern is None:
            return 0
        return next(
            (
                i
                for i, line in enumerate(self._lines)
                if self._pattern.search(line.text)
            ),
            0,
        )

    def row(self, index: int) -> dict:
        """What a row shows: its ``text``; the ``role`` it has there (titan's: ``"said"``,
        ``"asked"``, ``"when"``, ...); ``who`` says it; how far it's indented (``depth``);
        the line it leads ``to``, or -1; whether a new ``page`` starts with it; and, with words
        to mark, the text in ``pieces``: every second one is to be marked."""
        line = self._lines[index]
        pieces = self._pattern.split(line.text) if self._pattern else []
        return {
            "text": line.text,
            "role": line.role,
            "who": line.who,
            "depth": line.depth,
            "to": -1 if line.to is None else line.to,
            "page": index in self._starts,
            "pieces": pieces if len(pieces) > 1 else [],
        }


def open_set(item: TextSet) -> Texts:
    """Read *item*. Takes a few seconds for the largest."""
    return Texts(item.open())


def preview(texts: Texts, entry: Heading, words: str = "") -> dict:
    """What the page shows of *entry*: its ``lines``, the one to start at (``first``: with the
    *words* looked for), and its ``facts`` (``name``, ``value``). A message has its whole
    ``text`` instead."""
    text = texts.read(entry.number)
    found = {"number": entry.number, "name": entry.name, "note": entry.note}
    if texts.short:
        return {**found, "text": text.plain, "facts": [], "lines": Lines(), "first": 0}
    lines = Lines(text, words)
    return {
        **found,
        "lines": lines,
        "first": lines.first,
        "facts": [
            {"name": name.replace("_", " ").capitalize(), "value": str(value)}
            for name, value in text.details.items()
        ],
    }
