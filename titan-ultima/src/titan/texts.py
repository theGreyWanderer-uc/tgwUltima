"""What is written and said in a game, the same way for every one: its books and signs, its
names and messages, its conversations, and its scripts.

Games keep these in very different places: Ultima VI has a file of books, Ultima VII and VIII
have theirs in the scripts that open them, Underworld keeps every word of the game in one
file. Here each is a :class:`TextSet` of numbered texts, and a :class:`Text` is pages of
:class:`Line` s. :func:`titan._meta.list_texts` says which sets a flavor has.

Example::

    from titan import _meta

    flavor = _meta.list_flavors("u7bg")[0]
    books = _meta.list_texts(flavor, subject="books")[0].open()
    for found in books.find("moongate"):
        print(found.index, books.entry(found.index).name, found.excerpt)
    print(books.read(14).plain)

    export_texts(books, Path("out"), [14])
"""

from __future__ import annotations

__all__ = [
    "PAGE_BREAK",
    "Found",
    "Line",
    "Text",
    "TextEntry",
    "TextSet",
    "export_texts",
    "export_text_table",
    "text_data",
    "text_rows",
]

import csv
import json
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Literal, Mapping, Optional, Union

from titan._files import numbered_name
from titan.errors import InvalidDataError, TitanError

Detail = Union[str, int, float, bool]

PAGE_BREAK = "* * *"
"""What stands between two pages in :attr:`Text.plain`."""


@dataclass(frozen=True)
class Line:
    """A paragraph of a book, one thing said in a conversation, or a line of a script."""

    text: str
    role: Literal["", "said", "asked", "offers", "when", "does", "code"] = ""
    """``"said"`` is what somebody says; ``"asked"`` what the player says or chooses to get to
    the lines after it that are deeper; ``"offers"`` answers one can choose from then on;
    ``"when"`` what has to be so for the deeper lines; ``"does"`` something that happens;
    ``"code"`` a script's own line. What is written has no role."""
    depth: int = 0
    """How many ``"asked"`` and ``"when"`` lines this one is under."""
    who: str = ""
    """Who says it, where that isn't the one the conversation is with."""
    to: Optional[int] = None
    """For a line that says where a conversation or a script goes on: the number of that line
    in :attr:`Text.lines`, from 0."""


@dataclass(frozen=True)
class Text:
    """One text, whole."""

    pages: tuple[tuple[Line, ...], ...]
    """A book's pages, or the parts of a conversation that others go on to; everything else is
    on one."""
    details: Mapping[str, Detail] = field(default_factory=dict)
    """The rest that titan knows, by the words the game's formats use."""

    @property
    def lines(self) -> tuple[Line, ...]:
        """The lines of all pages."""
        return tuple(line for page in self.pages for line in page)

    @property
    def plain(self) -> str:
        """All of it as one string."""
        return f"\n\n{PAGE_BREAK}\n\n".join(
            "\n".join(map(line_text, page)) for page in self.pages
        )


def line_text(line: Line) -> str:
    """*line* as it stands in a text file."""
    said = f"{line.who}: {line.text}" if line.who else line.text
    said = {
        "asked": f"> {said}",
        "offers": f"[answers: {said}]",
        "when": f"[{said}]",
        "does": f"[{said}]",
    }.get(line.role, said)
    if not line.depth:
        return said
    indent = "    " * line.depth
    return "\n".join(indent + part if part else part for part in said.split("\n"))


@dataclass(frozen=True)
class TextEntry:
    """One text of a :class:`TextSet`; empty ones aren't listed."""

    index: int
    """The game's own number for it."""
    name: str = ""
    """What to call it: a book's title, who a conversation is with; in a set of
    :attr:`~TextSet.short` texts, the text itself."""
    note: str = ""
    """In a few words, what is worth knowing of it: that nothing in the game shows it."""


@dataclass(frozen=True)
class Found:
    """Where :meth:`TextSet.find` found what it looked for."""

    index: int
    """The number of the text (:attr:`TextEntry.index`)."""
    excerpt: str
    """The words around it, on one line."""
    count: int = 1
    """How many times it is in the text."""


class TextSet:
    """Texts that belong together. No file stays open."""

    def __init__(
        self,
        entries: Iterable[TextEntry],
        read: Optional[Callable[[int], Text]] = None,
        *,
        short: bool = False,
    ) -> None:
        self.entries: tuple[TextEntry, ...] = tuple(entries)
        self.short = short
        """Whether every text is only a name or a message, which :attr:`TextEntry.name` has
        whole."""
        self._by_index = {entry.index: entry for entry in self.entries}
        self._read = read
        self._texts: dict[int, Text] = {}

    def __len__(self) -> int:
        return len(self.entries)

    def __contains__(self, index: object) -> bool:
        return index in self._by_index

    def entry(self, index: int) -> TextEntry:
        """The line of the list numbered *index*; ``IndexError`` when there is none."""
        try:
            return self._by_index[index]
        except KeyError:
            raise IndexError(f"there is no text {index}") from None

    def read(self, index: int) -> Text:
        """Text *index*, whole. ``IndexError`` when there is none, ``InvalidDataError`` for a
        damaged one."""
        entry = self.entry(index)
        if self._read is None:
            return Text(((Line(entry.name),),))
        if index not in self._texts:
            try:
                self._texts[index] = self._read(index)
            except TitanError:
                raise
            except (IndexError, KeyError, ValueError, struct.error) as error:
                raise InvalidDataError(f"text {index} is damaged ({error})") from error
        return self._texts[index]

    def find(self, words: str) -> Iterator[Found]:
        """The texts with *words* in them, in either case, in their order. *words* are looked
        for as they stand, but for the space between them. Damaged texts are passed over."""
        parts = [re.escape(part) for part in words.split()]
        if not parts:
            return
        wanted = re.compile(r"\s+".join(parts), re.IGNORECASE)
        for entry in self.entries:
            places = [entry.name]
            if self._read is not None:
                try:
                    lines = self.read(entry.index).lines
                except InvalidDataError:
                    lines = ()
                # A sentence can go on from one line to the next.
                places = ["\n".join(line.text for line in lines), *places]
            for place in places:
                hits = list(wanted.finditer(place))
                if hits:
                    yield Found(entry.index, _excerpt(place, hits[0]), len(hits))
                    break


def _excerpt(text: str, hit: re.Match[str], around: int = 40) -> str:
    """The words of *text* around *hit*."""
    start, end = max(0, hit.start() - around), min(len(text), hit.end() + around)
    before, after = text[start : hit.start()], text[hit.end() : end]
    if start:
        before = "..." + before.partition(" ")[2]
    if end < len(text):
        after = after.rpartition(" ")[0] + "..."
    return " ".join(f"{before}{hit[0]}{after}".split())


def _chosen(texts: TextSet, indices: Optional[Iterable[int]]) -> list[TextEntry]:
    if indices is None:
        return list(texts.entries)
    return [texts.entry(index) for index in dict.fromkeys(indices)]


def export_texts(
    texts: TextSet,
    folder: Path,
    indices: Optional[Iterable[int]] = None,
    *,
    report: Optional[Callable[[TextEntry, InvalidDataError], None]] = None,
) -> list[Path]:
    """Write texts *indices* (all of them for ``None``) into *folder*, a ``.txt`` file each,
    called after its number and name (``0014_The_Book_of_Fellowship.txt``).

    A damaged text raises ``InvalidDataError``; with *report*, that gets it and the rest is
    still written. Returns the files written.
    """
    digits = max(4, len(str(max((e.index for e in texts.entries), default=0))))
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for entry in _chosen(texts, indices):
        try:
            text = texts.read(entry.index)
        except InvalidDataError as error:
            if report is None:
                raise
            report(entry, error)
            continue
        path = folder / f"{numbered_name(entry.index, entry.name, digits)}.txt"
        path.write_text(text.plain + "\n", encoding="utf-8", newline="\n")
        written.append(path)
    return written


SHORT_COLUMNS = ("number", "text", "note")
COLUMNS = ("number", "name", "page", "line", "kind", "depth", "who", "text", "to")
"""What :func:`text_rows` says of each line; ``line`` is its place in :attr:`Text.lines`,
``kind`` is :attr:`Line.role`, and ``to`` the line the text goes on at."""


def text_rows(texts: TextSet, indices: Iterable[int]) -> Iterator[dict[str, Any]]:
    """A row for each line of the texts *indices*; one for each text of a
    :attr:`~TextSet.short` set."""
    for index in indices:
        entry = texts.entry(index)
        if texts.short:
            yield {"number": index, "text": entry.name, "note": entry.note}
            continue
        at = -1
        for number, page in enumerate(texts.read(index).pages, 1):
            for line in page:
                at += 1
                yield {
                    "number": index,
                    "name": entry.name,
                    "page": number,
                    "line": at,
                    "kind": line.role,
                    "depth": line.depth,
                    "who": line.who,
                    "text": line.text,
                    "to": line.to,
                }


def text_data(texts: TextSet, indices: Iterable[int]) -> list[dict[str, Any]]:
    """The texts *indices* as JSON has them, an object for each."""
    found = []
    for index in indices:
        if texts.short:
            found += text_rows(texts, [index])
            continue
        entry, text = texts.entry(index), texts.read(index)
        pages = [
            [
                {
                    "text": line.text,
                    "kind": line.role,
                    "depth": line.depth,
                    "who": line.who,
                    "to": line.to,
                }
                for line in page
            ]
            for page in text.pages
        ]
        found.append(
            {
                "number": index,
                "name": entry.name,
                "note": entry.note,
                "details": dict(text.details),
                "pages": pages,
            }
        )
    return found


def export_text_table(
    texts: TextSet,
    path: Path,
    indices: Optional[Iterable[int]] = None,
    *,
    json_format: bool = False,
) -> int:
    """Write texts *indices* (all of them for ``None``) to *path* as one table: CSV with a row
    for each line, or JSON with an object for each text. Returns how many texts it has."""
    chosen = [entry.index for entry in _chosen(texts, indices)]
    path.parent.mkdir(parents=True, exist_ok=True)
    if json_format:
        found = text_data(texts, chosen)
        path.write_text(
            json.dumps(found, indent=1, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return len(chosen)
    with path.open("w", encoding="utf-8", newline="") as stream:
        table = csv.DictWriter(stream, SHORT_COLUMNS if texts.short else COLUMNS)
        table.writeheader()
        table.writerows(text_rows(texts, chosen))
    return len(chosen)
