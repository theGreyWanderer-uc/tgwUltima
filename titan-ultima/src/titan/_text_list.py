"""What the games' lists of texts share.

Each game's ``text_list`` module (a ``titan._meta.list_texts`` provider) says which texts a
flavor has and how to read them; :func:`text_set` describes a set, :func:`written` and
:func:`strings` make one, and the rest turns what the games store into pages and names.
"""

from __future__ import annotations

__all__ = [
    "SUBJECT_WORDS",
    "first_words",
    "pages",
    "script_text",
    "short_title",
    "strings",
    "talks",
    "text_set",
    "written",
]

import re
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

from titan._meta import TextSetInfo
from titan.texts import Line, Text, TextEntry, TextSet

SUBJECT_WORDS: Mapping[str, str] = {
    "books": "book",
    "text": "text",
    "conversations": "conversation",
    "scripts": "script",
}
"""Subject -> what one of its texts is called, unless a set says otherwise."""


def text_set(
    subject: str,
    key: str,
    title: str,
    path: Path,
    load: Callable[[], TextSet],
    *notes: str,
    noun: str = "",
) -> TextSetInfo:
    """The set *key* of a game's *subject*, which *load* reads from *path*."""
    return TextSetInfo(
        key,
        title,
        path,
        load,
        subject=subject,
        noun=noun or SUBJECT_WORDS[subject],
        args={"text_set": key, "numbers": ""},
        notes=(path.name, *filter(None, notes)),
    )


def strings(
    texts: Iterable[tuple[int, str]] | Mapping[int, str],
    notes: Mapping[int, str] = {},
) -> TextSet:
    """Names and messages, by number; empty ones are left out."""
    found = texts.items() if isinstance(texts, Mapping) else texts
    return TextSet(
        (
            TextEntry(n, text.rstrip("\r\n"), notes.get(n, ""))
            for n, text in found
            if text.strip()
        ),
        short=True,
    )


def written(
    texts: Mapping[int, Text],
    names: Mapping[int, str] = {},
    notes: Mapping[int, str] = {},
) -> TextSet:
    """Books and signs, by number, called after how they begin unless *names* has better;
    those with nothing in them are left out."""
    return TextSet(
        (
            TextEntry(n, names.get(n) or first_words(text), notes.get(n, ""))
            for n, text in texts.items()
            if any(line.text.strip() for line in text.lines)
        ),
        texts.__getitem__,
    )


def talks(
    names: Mapping[int, str],
    read: Callable[[int], Text],
    notes: Mapping[int, str] = {},
    unnamed: str = "Conversation",
) -> TextSet:
    """Conversations or scripts, by number, by the names of who or what they are for. Each is
    read when it's asked for."""
    return TextSet(
        (
            TextEntry(n, name.strip() or f"{unnamed} {n}", notes.get(n, ""))
            for n, name in sorted(names.items())
        ),
        read,
    )


def script_text(code: str, **details: str | int | float | bool | None) -> Text:
    """A script as it is, a line for each of its own."""
    said = {k: v for k, v in details.items() if v is not None and v != ""}
    lines = code.rstrip().split("\n")
    return Text((tuple(Line(line.rstrip(), "code") for line in lines),), said)


def pages(
    text: str,
    page: Optional[str] = None,
    newline: str = "\n",
    **details: str | int | float | bool | None,
) -> Text:
    """*text* as a book's pages, where *page* starts a new one and *newline* a new line.
    Pages with nothing on them are left out, and *details* that are ``None`` or ``""``."""
    parts = text.split(page) if page else [text]
    found = []
    for part in parts:
        lines = [line.rstrip() for line in part.split(newline)]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        if lines:
            found.append(tuple(map(Line, lines)))
    said = {k: v for k, v in details.items() if v is not None and v != ""}
    return Text(tuple(found), said)


def first_words(text: Text, most: int = 60) -> str:
    """What to call a text without a name of its own: how it begins. A sign or a gravestone is
    short enough to be said whole."""
    lines = [" ".join(line.text.split()) for line in text.lines]
    lines = [line for line in lines if line]
    whole = " ".join(lines)
    if len(whole) <= most:
        return whole
    first = lines[0].strip(" \"'") if lines else ""
    # A title has a line to itself, sometimes more than one.
    if not re.search(r"\w", first):
        first = next((line for line in lines if re.search(r"\w", line)), "")
    return short_title(first, most)


def short_title(line: str, most: int = 60) -> str:
    """*line*, or its first words when it's long."""
    line = " ".join(line.split())
    if len(line) <= most:
        return line
    return line[:most].rpartition(" ")[0].rstrip(" ,.;:-") + "..."
