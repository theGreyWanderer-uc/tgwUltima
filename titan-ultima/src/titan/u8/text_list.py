"""What is written in an Ultima VIII flavor (``titan._meta.list_texts`` provider).

Books, scrolls, plaques and gravestones are in the usecode (:mod:`titan.u8.books`), and so are
the conversations (:mod:`titan.u8.talk`) and the names of things, which the game says when one
looks at them. The credits and the makers'
quotes have files of their own.
"""

from __future__ import annotations

__all__ = ["list_texts"]

import re
from functools import partial
from pathlib import Path
from typing import Mapping

from titan._archive_list import files, install_of
from titan._meta import Flavor, TextSetInfo
from titan._placed_list import titled
from titan._text_list import (
    pages,
    script_text,
    strings,
    talks,
    text_set,
    written,
)
from titan.texts import Text, TextSet
from titan.u8.books import read_books
from titan.u8.credits import decrypt_credit_text
from titan.u8.flag_uses import find_flag_uses, flag_names
from titan.u8.talk import TalkReader
from titan.u8.usecode_listing import format_class
from titan.u8.usecode_run import FIRST_PERSON, UsecodeClasses, names_of_things

_KINDS: Mapping[str, tuple[str, str]] = {
    "books": ("Books", "book"),
    "scrolls": ("Scrolls", "scroll"),
    "plaques": ("Signs and plaques", "plaque"),
    "graves": ("Gravestones", "gravestone"),
}
"""Key -> title, and what one is called (:data:`titan.u8.usecode_run.READERS`)."""
_CREDITS = {"credits": ("Credits", "ECREDITS.DAT"), "quotes": ("The makers' quotes", "QUOTES.DAT")}  # fmt: skip


def _open_books(usecode: Path, kind: str) -> TextSet:
    readings = read_books(UsecodeClasses.from_file(usecode)).get(kind, {})
    texts, names, notes = {}, {}, {}
    for number, reading in readings.items():
        # ``*`` ends a line of a plaque and ``~`` one of a book; ``%`` begins a paragraph.
        said = re.sub("[*~]", "\n", reading.text).replace("%", "    ")
        seen = reading.quality >= 0
        texts[number] = pages(
            said.replace("\t", " "),
            quality=reading.quality if seen else None,
            usecode_class=reading.class_name,
        )
        if reading.title.casefold() not in ("book", "scroll", "plaque", "gravestone"):
            names[number] = reading.title
        if not seen:
            notes[number] = "No object in the game shows it"
    return written(texts, names, notes)


def _open_names(usecode: Path) -> TextSet:
    """What the game says when one looks at a thing of each class."""
    classes = UsecodeClasses.from_file(usecode)
    found = names_of_things(classes)
    return strings(found, {n: f"class {classes.names[n]}" for n in found})


_FIRST_EVENT = 1152
"""Classes from here on are of eggs: what happens when somebody comes to a place."""


def _open_scripts(usecode: Path, talk: bool) -> TextSet:
    """The conversations, or all the scripts there are, by the number of their class."""
    classes = UsecodeClasses.from_file(usecode)
    known = flag_names(find_flag_uses(usecode))
    flags = {number: titled(name).lower() for number, name in known.items()}
    names = {number: titled(name) for number, name in classes.names.items()}
    if talk:
        reader = TalkReader(
            classes,
            flags,
            lambda number: names.get(number, ""),
            lambda shape: names.get(shape, "").lower(),
        )
        numbers, read = reader.talks(), reader.read
    else:
        numbers = list(classes.code)

        def read(number: int) -> Text:
            return script_text(
                format_class(classes, number, flags),
                usecode_class=classes.names[number],
            )

    notes = {
        number: "for all that look like it"
        if number < FIRST_PERSON
        else "something that happens"
        for number in numbers
        if not FIRST_PERSON < number < _FIRST_EVENT
    }
    return talks({n: names[n] or f"Class {n}" for n in numbers}, read, notes)


def _open_credits(path: Path) -> TextSet:
    """A text for each group of names, as they come on the screen."""
    groups: list[list[str]] = [[]]
    for line in decrypt_credit_text(path.read_bytes()).replace("*", "\n").split("\n"):
        if line.startswith("+"):
            groups.append([])
        if set(line) != {"&"}:
            groups[-1].append(line.lstrip("+&}").strip())
    texts = {}
    for lines in groups:
        text = pages("\n".join(lines))
        if text.pages:
            texts[len(texts)] = text
    return written(
        texts, {number: text.lines[0].text for number, text in texts.items()}
    )


def list_texts(flavor: Flavor, config: dict) -> list[TextSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    found = []
    usecode = install.resources.get("usecode")
    if usecode is not None and usecode.is_file():
        for key, (title, noun) in _KINDS.items():
            found.append(
                text_set(
                    "books",
                    key,
                    title,
                    usecode,
                    partial(_open_books, usecode, noun),
                    noun=noun,
                )
            )
        found.append(
            text_set(
                "text",
                "objects",
                "Names of things",
                usecode,
                partial(_open_names, usecode),
                noun="name",
            )
        )
        for subject, key, title in (
            ("conversations", "people", "Conversations"),
            ("scripts", "usecode", "Usecode"),
        ):
            load = partial(_open_scripts, usecode, subject == "conversations")
            found.append(text_set(subject, key, title, usecode, load))
    for key, (title, name) in _CREDITS.items():
        path = install.resources.get("ecredits" if key == "credits" else key)
        if path is not None:
            for there in files(path.parent, name):
                found.append(
                    text_set(
                        "text",
                        key,
                        title,
                        there,
                        partial(_open_credits, there),
                    )
                )
    return found
