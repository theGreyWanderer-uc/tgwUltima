"""What is written and said in an Akalabeth install (``titan._meta.list_texts`` provider).

The instructions and Lord British's speeches are in ``AK.DAT``, a line for each ``;``; everything
else is in the program, which titan finds by the function that writes it. When Lord British says
what is from the public project ``u0-decompiled``; no code or text is from there.
"""

from __future__ import annotations

__all__ = ["list_texts"]

import re
from functools import partial
from pathlib import Path
from typing import Iterator

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._meta import Flavor, TextSetInfo
from titan._text_list import pages, strings, talks, text_set, written
from titan.akalabeth.datafile import Datafile
from titan.akalabeth.land import MONSTERS
from titan.akalabeth.program import Program, read_program
from titan.errors import InvalidDataError
from titan.texts import Line, Text, TextSet

_LINE, _PAGE, _LEFT_OUT = ";", "~", "`"
_INSTRUCTIONS, _SPEECHES = "akins", ("aklb1", "aklb2", "aklb3")
_BRITISH, _BRITISH_SAYS = "lb__8charsave", 16
_SCREENS = {
    "main": "menu",
    "runmenu__6akmenu": "menu",
    "viewintro__7akworld": "title sequence",
    "hello__5akaux": "title sequence",
    "instruct__5akaux": "introduction",
    "charcreate__8charsave": "a new character",
    "shop__8charsave": "Adventure Shop",
    "createworld__7akworld": "start of the game",
    "rungame": "the world",
    "rundungeon": "dungeons",
    "drawdungeon__7akworld": "dungeons",
    "attack__7akworld": "attacking",
    "movemonsters__7akworld": "being attacked",
    "checkstatus__8charsave": "after each turn",
    "savegame__8charsave": "saving",
    "death__8charsave": "death",
}
"""Function -> where one sees what it writes."""
_FILES = (".dat", ".mid", ".u0", ".flg")


def _paged(text: str) -> Text:
    """A text of ``AK.DAT`` as the game shows it."""
    lines = [line for line in text.split(_LINE) if _LEFT_OUT not in line]
    lines = [_PAGE if _PAGE in line else line for line in lines]
    return pages("\n".join(lines), _PAGE)


def _stored(path: Path, *names: str) -> list[Text]:
    datafile = Datafile.from_file(path)
    found = [datafile.find(name) for name in names]
    missing = [name for name, held in zip(names, found) if held is None]
    if missing:
        raise InvalidDataError(f"{path.name} has no {' and no '.join(missing)}")
    return [_paged(held.data.decode("cp437")) for held in found if held]


def _rolled(program: Program, function: str) -> Text:
    """A text that goes up the screen, from lines in the middle of it."""
    lines = max(program.lists_used(function), key=len, default=[])
    text = "\n".join(line.strip() for line in lines)
    return pages(re.sub(r"\n{3,}", "\n\n", text))


def _books(root: Path) -> TextSet:
    program = read_program(root)
    datafile = file_in(root, "AK.DAT")
    found = {
        1: _rolled(program, "shoutouts__5akaux"),
        2: _rolled(program, "quotes__5akaux"),
    }
    if datafile:
        (found[0],) = _stored(datafile, _INSTRUCTIONS)
    return written(
        dict(sorted(found.items())),
        {0: "Introduction", 1: "Acknowledgements", 2: "Quotes"},
        {2: "in the menu once the game is won on level of play 10"},
    )


def _shown(text: str) -> bool:
    """Whether *text* is for the player, and not the name of a file or a mark."""
    words = text.strip()
    return (
        len(words) > 2
        and not words.casefold().endswith(_FILES)
        and (any(letter.islower() for letter in words) or words.endswith("="))
    )


def _messages(root: Path) -> TextSet:
    program = read_program(root)
    screens: dict[str, str] = {}
    for function, screen in _SCREENS.items():
        for text in filter(_shown, program.texts_used(function)):
            screens.setdefault(" ".join(text.split()), screen)
    return strings(enumerate(screens), dict(enumerate(screens.values())))


def _lines(text: Text, depth: int) -> Iterator[Line]:
    """A speech, its paragraphs one by one: one starts after an empty line, or set in. The
    game writes a monster's name where one ends with an article."""
    for part in re.split(r"\n(?=\n| {2})", text.plain):
        if said := " ".join(part.split()):
            yield Line(f"{said} ..." if said.endswith("(n)") else said, "said", depth)


def _british(root: Path, path: Path) -> Text:
    """What Lord British says, and when."""
    welcome, first_quest, knighted = _stored(path, *_SPEECHES)
    used = read_program(root).texts_used(_BRITISH)
    said = [t.strip() for t in used if t not in MONSTERS and _shown(t)]
    if len(said) != _BRITISH_SAYS:
        raise InvalidDataError(
            "the program isn't the version whose speeches titan knows"
        )
    name, adventure, begone, _key, returned, must, go, relief, done, *rest = said
    report, today, maybe, harder, not_enough, *last = rest
    return Text(
        (
            (
                Line("the first visit", "when"),
                *_lines(welcome, 1),
                Line(name, "said", 1),
                Line(adventure, "said", 1),
                Line("Y", "asked", 1),
                *_lines(first_quest, 2),
                Line(
                    "the monster is a third of the wisdom, by its number; then all six "
                    "qualities go up by one",
                    "does",
                    2,
                ),
                Line("anything else", "asked", 1),
                Line(begone, "said", 2),
            ),
            (
                Line("a later visit, before the quest is done", "when"),
                Line(f"{returned} {must} ... {go}", "said", 1),
            ),
            (
                Line("a later visit, with the quest done", "when"),
                Line("all six qualities go up by one", "does", 1),
                Line(f"{relief} {done}", "said", 1),
                Line("there is a stronger monster", "when", 1),
                Line(f"{not_enough} {' '.join(last)} ...", "said", 2),
                Line("it was the Balrog", "when", 1),
                *_lines(knighted, 2),
                Line("the level of play is below 10", "when", 2),
                Line(f"{maybe} {harder} ...", "said", 3),
                Line("the level of play is 10", "when", 2),
                Line(f"{report} {today}", "said", 3),
                Line("the menu gets View Quotes and View Ending", "does", 3),
            ),
        )
    )


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    program, datafile = file_in(root, "AK.EXE"), file_in(root, "AK.DAT")
    if program is None:
        return []
    found = [
        text_set("books", "books", "Texts of the menu", program, partial(_books, root)),
        text_set(
            "text",
            "messages",
            "Messages",
            program,
            partial(_messages, root),
            noun="message",
        ),
    ]
    if datafile:
        found.append(
            text_set(
                "conversations",
                "people",
                "Conversations",
                datafile,
                lambda: talks({1: "Lord British"}, lambda _: _british(root, datafile)),
            )
        )
    return found
