"""What is written in the two Underworlds, for their ``text_list`` modules.

``STRINGS.PAK`` has every word of the games, in blocks of numbered texts. A block's number says
what it's for: 3 the books, 4 the names of things, from :data:`FIRST_TALK` on the conversations.
"""

from __future__ import annotations

__all__ = ["CUTSCENES", "FIRST_TALK", "uw_texts"]

from functools import partial
from pathlib import Path
from typing import Mapping, Optional, Sequence

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._text_list import (
    pages,
    script_text,
    strings,
    talks,
    text_set,
    written,
)
from titan._uw_pictures import CHARACTER_NAMES, object_names
from titan._uw_talk import TalkNames, read_talk
from titan.archives import open_archive
from titan.texts import Line, Text, TextSet
from titan.uw2.conversation import Conversation, format_code
from titan.uw2.strings import GameStrings

CUTSCENES = range(0x0C00, 0x0E00)
FIRST_TALK = 0x0E00
_FIRST_PERSON = 16
"""Where the names of people start, among those of who one talks with."""
_FIRST_KIND = 256
_FIRST_CREATURE = 64
"""The object number of the first kind of creature."""

_WRITTEN = (
    ("books", 3, "Books and scrolls", "text"),
    ("signs", 8, "Signs and gravestones", "sign"),
)
_NAMES = (
    ("objects", 4, "Names of things", "name"),
    ("textures", 10, "Names of walls and floors", "name"),
    ("messages", 1, "Messages", "message"),
    ("menus", 2, "Making a character", "text"),
    ("conditions", 5, "Conditions, moods and keys", "text"),
    ("spells", 6, "Spells", "name"),
    ("talk", 7, "Who one talks with", "text"),
    ("events", 9, "Seen and heard", "message"),
    ("debug", 24, "The makers' messages", "message"),
)
"""Key, number of the block, title, and what one text is called."""


def _block(path: Path, number: int) -> dict[int, str]:
    return dict(enumerate(GameStrings.from_file(path).blocks.get(number, [])))


def _open_written(path: Path, number: int) -> TextSet:
    return written({n: pages(text) for n, text in _block(path, number).items()})


def _open_names(path: Path, number: int) -> TextSet:
    """A thing's name has its article before ``_``, and what several are called after ``&``:
    ``a_mace&maces``."""
    found, notes = {}, {}
    for index, text in _block(path, number).items():
        one, _, several = text.partition("&") if "_" in text else (text, "", "")
        found[index] = one.replace("_", " ")
        if several:
            notes[index] = f"plural: {several}"
    return strings(found, notes)


def _open_scenes(path: Path) -> TextSet:
    """What is said in the cutscenes, a text for each."""
    blocks = GameStrings.from_file(path).blocks
    return written(
        {
            number: Text(
                (tuple(Line(_still(line)) for line in blocks[number] if line.strip()),)
            )
            for number in sorted(blocks)
            if number in CUTSCENES
        }
    )


def _still(text: str) -> str:
    """``_._._.`` holds a pause: three dots."""
    return text.replace("_", "").strip()


def _open_talk(
    path: Path, texts: Path, quests: Mapping[int, str], as_code: bool
) -> TextSet:
    """The conversations, by their number: the first are for one person each, those from 256
    on for all of a kind who have none of their own."""
    found: dict[int, Conversation] = {}
    with open_archive(path) as archive:
        for entry in archive.entries:
            program = archive.read(entry.index)
            if program:
                found[entry.index] = Conversation.from_bytes(program)
    game = GameStrings.from_file(texts)
    things = object_names(game)
    people = game.blocks.get(CHARACTER_NAMES, [])
    names, notes = {}, {}
    for number in found:
        if number >= _FIRST_KIND:
            names[number] = things.get(number - _FIRST_KIND + _FIRST_CREATURE, "")
            notes[number] = "those of the kind without a name"
        else:
            at = number + _FIRST_PERSON
            names[number] = people[at] if at < len(people) else ""

    def said(number: int) -> Sequence[str]:
        return game.blocks.get(found[number].block, [])

    def read(number: int) -> Text:
        if as_code:
            return script_text(format_code(found[number], said(number)))
        return read_talk(found[number], said(number), TalkNames(things, quests))

    return talks(names, read, notes)


def uw_texts(
    flavor: Flavor,
    config: dict,
    names: Optional[Mapping[str, str]] = None,
    quests: Mapping[int, str] = {},
) -> list[TextSetInfo]:
    """The sets of an install's ``STRINGS.PAK`` and ``CNV.ARK``. *names*: key -> a title of the
    game's own; *quests*: what the quest flags are for."""
    install = install_of(flavor, config)
    data = child(install.root, "DATA") if install else None
    found = []
    for path in files(data, "STRINGS.PAK"):
        for key, number, title, noun in _WRITTEN:
            found.append(
                text_set(
                    "books",
                    key,
                    title,
                    path,
                    partial(_open_written, path, number),
                    noun=noun,
                )
            )
        for key, number, title, noun in _NAMES:
            found.append(
                text_set(
                    "text",
                    key,
                    (names or {}).get(key, title),
                    path,
                    partial(_open_names, path, number),
                    noun=noun,
                )
            )
        found.append(
            text_set(
                "text",
                "scenes",
                "Story scenes",
                path,
                partial(_open_scenes, path),
                noun="scene",
            )
        )
        for talk in files(data, "CNV.ARK"):
            for subject, title in (
                ("conversations", "Conversations"),
                ("scripts", "The conversations' programs"),
            ):
                load = partial(_open_talk, talk, path, quests, subject == "scripts")
                found.append(text_set(subject, "people", title, talk, load))
    return found
