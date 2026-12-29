"""What is written in an Ultima VI install (``titan._meta.list_texts`` provider)."""

from __future__ import annotations

__all__ = ["library_books", "list_texts", "read_conversations", "thing_names"]

import re
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Iterable, Mapping, Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._picture_list import more_files
from titan._text_list import pages, strings, talks, text_set, written
from titan.texts import TextSet
from titan.u6.book import U6Books
from titan.u6.converse import U6ConverseInstruction
from titan.u6.flag_notes import KNOWN_FLAGS
from titan.u6.look import U6ObjectNames
from titan.u6.object import read_basetile
from titan.u6.story_list import read_scripts
from titan.u6.talk import Script, TalkWords, read_talk

_TALK = ("CONVERSE.A", "CONVERSE.B")
_RUNIC = re.compile("<([^>]*)>")
"""What is in runes or in the gargoyles' letters."""
_RUNES = str.maketrans({"[": "TH", "]": "NG", "_": "ST", "%": "E", "\\": "E", "^": "A"})
"""The runes for two letters; those of EE and EA are drawn in two halves."""
_MARKS = str.maketrans("", "", "&\xff")
"""``&`` is around what one only sees who knows Gargish: what a sign means. Martian Dreams has
FF at the end."""


def _plain(text: str) -> str:
    text = _RUNIC.sub(lambda found: found[1].translate(_RUNES), text)
    return text.translate(_MARKS)


def library_books(texts: Iterable[str]) -> TextSet:
    """Books and signs, in which ``*`` starts a page."""
    return written({n: pages(_plain(text), "*") for n, text in enumerate(texts)})


def thing_names(names: U6ObjectNames) -> TextSet:
    """The names of the game's tiles. One name is for all tiles from the one before on."""
    notes, first = {}, 0
    for entry in names.entries:
        said = [] if first >= entry.tile_num else [f"tiles {first} to {entry.tile_num}"]
        if entry.plural() != entry.singular():
            said.append(f"plural: {entry.plural()}")
        notes[entry.tile_num] = ", ".join(said)
        first = entry.tile_num + 1
    return strings({e.tile_num: e.singular() for e in names.entries}, notes)


def read_conversations(
    people: Mapping[int, str],
    scripts: Mapping[int, Script],
    names: Optional[U6ObjectNames],
    basetile: Optional[Path],
    words: TalkWords,
) -> TextSet:
    """Who one can talk with, by their number, and what is said. *words* has what is known
    besides the names of people and things."""
    tiles = read_basetile(basetile) if basetile and names else ()

    def thing(number: int) -> str:
        entry = (
            names.get_entry(tiles[number]) if names and number < len(tiles) else None
        )
        return entry.singular() if entry else ""

    known = replace(words, people=people, thing=thing)
    looks = {
        number: next(
            (
                " ".join((item.text or "").translate(_MARKS).strip("* \n").split())
                for item in script
                if isinstance(item, U6ConverseInstruction) and item.name == "SLOOK"
            ),
            "",
        )
        for number, script in scripts.items()
    }
    return talks(
        {number: people.get(number, "") for number in scripts},
        lambda number: read_talk(scripts[number], number, known),
        looks,
    )


def _open_talk(root: Path) -> TextSet:
    people, scripts = read_scripts(files(root, *_TALK))
    names = next(map(U6ObjectNames.from_file, files(root, "LOOK.LZD")), None)
    basetile = next(iter(files(root, "BASETILE")), None)
    words = TalkWords(flags=KNOWN_FLAGS)
    return read_conversations(people, scripts, names, basetile, words)


def _open_books(path: Path) -> TextSet:
    return library_books(U6Books.from_file(path).texts)


def _open_names(path: Path) -> TextSet:
    return thing_names(U6ObjectNames.from_file(path))


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    found = [
        text_set("books", "books", "Books and signs", path, partial(_open_books, path))
        for path in files(install.root, "BOOK.DAT")
    ]
    found += [
        text_set(
            "text",
            "objects",
            "Names of things",
            path,
            partial(_open_names, path),
            noun="name",
        )
        for path in files(install.root, "LOOK.LZD")
    ]
    talk = files(install.root, *_TALK)
    if talk:
        found.append(
            text_set(
                "conversations",
                "people",
                "Conversations",
                talk[0],
                partial(_open_talk, install.root),
                more_files(len(talk) - 1),
            )
        )
    return found
