"""Savage Empire's conversations, names of things and what people do, through Ultima VI's readers.

``TALK.LZC`` has a conversation for each of the people with a name. The rest of a tribe share one,
eight of them, and so do the creatures that talk. Who has which is known only to the program,
from the public project ``u6se-decompiled``; no code or text is from there. The number a
conversation begins with isn't who it's with.
"""

from __future__ import annotations

__all__ = [
    "SAVAGE_ACTIVITIES",
    "SavageDialogue",
    "face_names",
    "first_speakers",
    "read_savage_dialogue",
    "read_savage_names",
    "savage_people",
]

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Iterable

from titan.archives import open_archive
from titan.se.actor import CREATURE_TALKS
from titan.se.game_profile import SE_PROFILE
from titan.u6.converse import U6ConverseInstruction, U6ConverseTextRun, disassemble
from titan.u6.look import U6ObjectNames
from titan.u6.schedule import ACTIVITY_NAMES

SAVAGE_ACTIVITIES = {
    0x06: "attack everyone",
    0x11: "stay and wait",
    **{number: ACTIVITY_NAMES[number] for number in range(0x87, 0x8B)},
    **dict.fromkeys(range(0x8B, 0x8F), "dance"),
    **{number: ACTIVITY_NAMES[number] for number in range(0x8F, 0x92)},
    0x92: "stand still",
    **{number: ACTIVITY_NAMES[number] for number in (0x94, 0x96, 0x99)},
    0x9A: "flee",
    0x9B: ACTIVITY_NAMES[0x9B],
}
"""What people do, by the numbers of their days and those conversations use."""

_FIRST_PERSON = 2
"""Who the first conversation is with. The Avatar, person 1, has none."""
_FIRST_TRIBE, _TRIBES = 0x40, range(0x3E, 0x49)
"""The first of those who share one, and the conversations of the tribes."""
_SHARING = 8
_FACES = 4
"""How many of them have the same portrait."""
_THEIR_NAME = 0x17
"""The variable for the name of who one talks with."""


@dataclass(frozen=True)
class SavageDialogue:
    """One conversation."""

    item: int
    """Its number in ``TALK.LZC``."""
    people: tuple[int, ...]
    """Who has it. Creatures that talk go by their object, whose numbers are above everyone's."""
    name: str
    """The person's, the tribe's, or what the creature is called."""
    instructions: list[U6ConverseInstruction | U6ConverseTextRun]

    @property
    def is_shared(self) -> bool:
        return self.item >= _TRIBES.start

    @cached_property
    def names(self) -> dict[int, str]:
        """What each of its people is called: the members of most tribes have names."""
        if self.item not in _TRIBES:
            return dict.fromkeys(self.people, self.name)
        own = dict(zip(self.people, self._own_names()))
        return {
            person: f"{own[person]} ({self.name})" if person in own else self.name
            for person in self.people
        }

    def _own_names(self) -> list[str]:
        """The list that the script takes the name of who one talks with from."""
        at = None
        variable = None
        for item in self.instructions:
            if isinstance(item, U6ConverseTextRun):
                continue
            first = item.operands[0].value if item.operands else None
            if item.name == "ASSIGN" and variable == _THEIR_NAME:
                at = first
                break
            variable = first if item.name == "DECL" else None
        found: list[str] = []
        for item in self.instructions:
            if at is None or item.offset < at:
                continue
            if not isinstance(item, U6ConverseTextRun):
                break
            found.append(item.text.strip())
        return found


def _people_of(item: int) -> tuple[int, ...]:
    if item in _TRIBES:
        first = _FIRST_TRIBE + _SHARING * (item - _TRIBES.start)
        return tuple(range(first, first + _SHARING))
    if item < _TRIBES.start:
        return (item + _FIRST_PERSON,)
    return tuple(obj for obj, talk in CREATURE_TALKS.items() if talk.item == item)


def read_savage_dialogue(directory: str | Path) -> list[SavageDialogue]:
    """Every conversation of ``TALK.LZC``, taken apart."""
    found = []
    with open_archive(Path(directory) / "TALK.LZC", "library") as library:
        for entry in library.entries:
            script = disassemble(library.read(entry.index))
            name = next(
                (
                    item.text or ""
                    for item in script
                    if isinstance(item, U6ConverseInstruction) and item.name == "SIDENT"
                ),
                "",
            )
            found.append(
                SavageDialogue(
                    entry.index,
                    _people_of(entry.index),
                    name.replace("_", " ").strip(),
                    script,
                )
            )
    return found


def savage_people(talks: Iterable[SavageDialogue]) -> dict[int, str]:
    """What everyone who talks is called, by their number, and creatures by their object."""
    return {person: name for talk in talks for person, name in talk.names.items()}


def first_speakers(talks: Iterable[SavageDialogue]) -> dict[int, SavageDialogue]:
    """Each conversation once, by the first who has it."""
    return {talk.people[0]: talk for talk in talks if talk.people}


def face_names(talks: Iterable[SavageDialogue]) -> dict[int, str]:
    """Whose each portrait of ``FACES.LZC`` is, by its number."""
    names = {talk.face: "" for talk in CREATURE_TALKS.values()}
    for talk in talks:
        for person in talk.people:
            if person in CREATURE_TALKS:
                names[CREATURE_TALKS[person].face] = talk.name
            elif talk.is_shared:
                face = (person - _FIRST_TRIBE) // _FACES + _FIRST_TRIBE - 1
                names[face] = talk.name
            else:
                names[person - 1] = talk.name
    return names


def read_savage_names(directory: str | Path) -> U6ObjectNames:
    """What things are called, from ``LOOK.LZC``."""
    return U6ObjectNames.parse(SE_PROFILE.read_resource(directory, "LOOK.LZC"))
