"""Where Ultima VIII's usecode sets and checks the global flags, and what they're called.

``EUSECODE.FLX`` has the scripts, a class for each kind of thing and each person: entry 1 holds
the classes' names, 13 bytes each after the first 4, and class *n* is entry *n* + 2. After 12
bytes of header, a class has where the functions for its 32 events start, 4 bytes each and
counted from that table; then its functions, one after the other. A flag is one or more bits of
``FLAG.DAT``: opcodes 4E and 4F read and write it, with its first bit and how many it has.

The names of the flags aren't in the game; titan brings a list of them
(``dialogue/pipeline/resources/symbols.csv``). :func:`flag_names` leaves it out for scripts with
flags it doesn't know, as its names wouldn't be of the same game.
"""

from __future__ import annotations

__all__ = ["EVENTS", "FlagUse", "find_flag_uses", "flag_names"]

import csv
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Optional

from titan.archives import open_archive
from titan.errors import InvalidDataError

EVENTS = (
    "look",
    "use",
    "anim",
    "set activity",
    "cache in",
    "hit",
    "got hit",
    "hatch",
    "schedule",
    "release",
    "equip",
    "unequip",
    "combine",
    "",
    "called from anim",
    "enter fast area",
    "leave fast area",
    "cast",
    "just moved",
    "avatar stole something",
    "anim got hit",
)
"""What starts the functions a class has for its events, in their order."""

_NAMES_ENTRY, _FIRST_CLASS = 1, 2
_NAMES_START, _NAME_SIZE = 4, 13
_EVENT_TABLE, _EVENT_COUNT = 12, 32
_CODE = _EVENT_TABLE + 4 * _EVENT_COUNT

_PUSH_BYTE, _PUSH_WORD, PUSH_TEXT = 0x0A, 0x0B, 0x0D
_MAKE_LIST, _CALL_GAME, _SAME_TEXT = 0x0E, 0x0F, 0x26
_READ, _WRITE = 0x4E, 0x4F
_JUMP_UNLESS, _JUMP = 0x51, 0x52
_FUNCTION_ENDS = (0x79, 0x7A)
_BARK = 0x49
"""The game's own function that has somebody say something."""

OPERANDS = {
    **dict.fromkeys(
        [0x08, 0x12, 0x13, *range(0x14, 0x19), *range(0x1C, 0x38), 0x39]
        + [0x3A, 0x3B, 0x3C, 0x3D, 0x50, 0x53, 0x59, 0x5D, 0x5E, 0x5F, 0x60, 0x61]
        + [0x6B, 0x6D, 0x73, 0x77, 0x78, 0x79, 0x7A],
        0,
    ),
    **dict.fromkeys(
        [0x00, 0x01, 0x02, 0x0A, 0x19, 0x1A, 0x1B, 0x3E, 0x3F, 0x40, 0x41, 0x43]
        + [0x4B, 0x4C, 0x4D, 0x5A, 0x62, 0x63, 0x64, 0x65, 0x66, 0x67, 0x69, 0x6E]
        + [0x6F, 0x74],
        1,
    ),
    **dict.fromkeys(
        [0x03, 0x0B, 0x0E, 0x10, 0x38, 0x42, 0x44, 0x45, 0x51, 0x52, 0x54, 0x5B, 0x6C],
        2,
    ),
    **dict.fromkeys([0x09, 0x0F, 0x4E, 0x4F, 0x70], 3),
    **dict.fromkeys([0x0C, 0x11, 0x75, 0x76], 4),
    0x57: 6,
    0x58: 8,
    0x5C: 11,
}
"""How many bytes come after an opcode; a text has its length before it."""


@dataclass(frozen=True)
class FlagUse:
    """An instruction that sets a flag or checks it."""

    flag: int
    """Its first bit."""
    width: int
    """How many bits it has."""
    class_id: int
    class_name: str
    event: str
    """What starts the function it's in; ``""`` when others call it."""
    sets: bool
    value: Optional[int] = None
    """What it's set to, when that is written there."""
    when_told: str = ""
    """What the player said to get there in a conversation."""
    says: str = ""
    """What was last said before it."""


def find_flag_uses(path: Path) -> list[FlagUse]:
    """Every use of a flag in the scripts at *path*, class by class."""
    uses: list[FlagUse] = []
    with open_archive(path) as archive:
        there = {entry.index for entry in archive.entries}
        if _NAMES_ENTRY not in there:
            raise InvalidDataError(f"{path}: not Ultima VIII's usecode")
        names = archive.read(_NAMES_ENTRY)
        for index in sorted(there):
            if index < _FIRST_CLASS:
                continue
            number = index - _FIRST_CLASS
            start = _NAMES_START + number * _NAME_SIZE
            name = names[start : start + _NAME_SIZE].split(b"\0")[0].decode("cp437")
            code = archive.read(index)
            if len(code) < _CODE:
                continue
            try:
                uses += _walk(code, number, name)
            except (IndexError, KeyError, struct.error) as error:
                raise InvalidDataError(
                    f"{path}: class {name or number} isn't usecode titan can read"
                ) from error
    return uses


def _walk(code: bytes, number: int, name: str) -> Iterator[FlagUse]:
    """The uses of flags in the functions of a class."""
    events = {
        offset + _EVENT_TABLE: EVENTS[event] if event < len(EVENTS) else ""
        for event, offset in enumerate(
            struct.unpack_from(f"<{_EVENT_COUNT}I", code, _EVENT_TABLE)
        )
        if offset
    }
    at, event = _CODE, events.get(_CODE, "")
    texts: list[str] = []
    told = says = asked = ""
    told_until = 0
    before: Optional[int] = None
    while at < len(code):
        if told and at >= told_until:
            told = says = ""
        opcode = code[at]
        operands = at + 1
        if opcode == PUSH_TEXT:
            start = operands + 2
            end = start + struct.unpack_from("<H", code, operands)[0]
            if code[end]:
                raise IndexError("a text without its end")
            texts.append(code[start:end].decode("cp437"))
            at = end + 1
        else:
            at = operands + OPERANDS[opcode]
        if at > len(code):
            raise IndexError("the class ends within an instruction")
        value = None
        if opcode == _PUSH_BYTE:
            value = code[operands]
        elif opcode == _PUSH_WORD:
            value = struct.unpack_from("<H", code, operands)[0]
        elif opcode == _SAME_TEXT and texts:
            asked = texts.pop()
            texts.clear()
        elif opcode == _JUMP_UNLESS and asked:
            told, says, asked = asked, "", ""
            told_until = at + struct.unpack_from("<h", code, operands)[0]
        elif opcode == _JUMP:
            says = ""
        elif opcode == _MAKE_LIST:
            texts.clear()
        elif opcode == _CALL_GAME:
            if struct.unpack_from("<H", code, operands + 1)[0] == _BARK and texts:
                says = "".join(texts)
                texts.clear()
        elif opcode in (_READ, _WRITE):
            flag, width = struct.unpack_from("<HB", code, operands)
            sets = opcode == _WRITE
            yield FlagUse(
                flag, width, number, name, event, sets,
                before if sets else None, told.strip(), says,
            )  # fmt: skip
        elif opcode in _FUNCTION_ENDS:
            event = events.get(at, "")
            texts.clear()
            told = says = asked = ""
        before = value


@lru_cache(maxsize=1)
def _symbols() -> Mapping[int, str]:
    path = Path(__file__).parent.parent / "dialogue/pipeline/resources/symbols.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as lines:
        rows = csv.DictReader(line for line in lines if not line.startswith("#"))
        return {int(row["id"], 16): row["name"] for row in rows if row["type"] == "global"}  # fmt: skip


def flag_names(uses: Iterable[FlagUse]) -> Mapping[int, str]:
    """The names of the flags in *uses*: ``{11: "devonHeardLurker"}``."""
    names = _symbols()
    return names if all(use.flag in names for use in uses) else {}
