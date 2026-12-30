"""Where Ultima VII's usecode sets and checks the global flags, and what Exult calls them.

The flags have no names in the game. Its scripts show what each is for: whose function sets it,
after which word of the player's, and what is said then. Exult keeps a list of what the flags
mean for its notebook, among its own data (``exult_bg.flx``, ``exult_si.flx``): lines like
``0x14:MET_IOLO``, and in a second list notes in the Avatar's words. :func:`read_flag_names`
reads both from the player's Exult. What a flag does in the story is in titan's own notes
(``flag_notes/bg_flags.json`` and ``si_flags.json``), which :func:`read_flag_notes` reads, and
how far the story can be by its flags in ``bg_stages.json`` and ``si_stages.json``
(:func:`read_story_stages`).
"""

from __future__ import annotations

__all__ = [
    "FlagName",
    "FlagUse",
    "find_callers",
    "find_flag_uses",
    "flag_towns",
    "read_flag_names",
    "read_flag_notes",
    "read_story_stages",
]

import json
import re
import struct
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Collection, Iterator, Mapping, Optional

from titan.archives import open_archive
from titan.placed import StoryStage
from titan.u7.usecode import U7UsecodeInstruction
from titan.u7.usecode_analysis import U7UsecodeDefinition, U7UsecodeWorld

_LIST = b"# List of flags"
_LINE = re.compile(r"(0[xX][0-9a-fA-F]+|\d+)\s*:\s*(.+)")
_SYMBOL = re.compile(r"[A-Z0-9_]+")

_PUSH_TRUE, _PUSH_FALSE, _PUSHF, _POPF = 0x13, 0x14, 0x42, 0x43
_PUSHB, _PUSHI, _PUSHI32 = 0x44, 0x1F, 0x9F
_JMP, _CMPS, _SAY = (0x06, 0x86), (0x07, 0x87), 0x33
_ADDSI, _PUSHS = (0x1C, 0x9C), (0x1D, 0x9D)
_CALL, _CALLE = 0x24, (0x47, 0x52, 0xA4, 0xC7)


@dataclass(frozen=True)
class FlagName:
    """What Exult and titan know of a flag."""

    symbol: str = ""
    """``"MET_IOLO"``."""
    note: str = ""
    """What its notebook says once the flag is set."""
    name: str = ""
    """What titan calls it, where that is clearer than the symbol: ``"BEN_SIGNED_CONTRACT"``."""
    about: str = ""
    """What titan's notes say it does in the story: who sets it, and what that changes."""
    town: str = ""
    """Where in the world it matters most, one of :func:`flag_towns`."""


@dataclass(frozen=True)
class FlagUse:
    """An instruction that sets a flag or checks it."""

    flag: int
    function: int
    sets: bool
    value: Optional[int] = None
    """What it's set to, when that is written there."""
    when_told: str = ""
    """The words of the player's that lead there in a conversation."""
    says: str = ""
    """The start of what was last said before it."""


_NOTES = Path(__file__).resolve().parent / "flag_notes"


def _notes(game: str, what: str = "flags") -> Mapping[str, Any]:
    path = _NOTES / f"{game}_{what}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def read_flag_notes(game: str, names: Mapping[int, FlagName]) -> dict[int, FlagName]:
    """*names* with what titan's notes on *game* (``"bg"`` or ``"si"``) add to them."""
    found = dict(names)
    for flag in _notes(game).get("flags", ()):
        number, about = flag["flag"], flag["note"]
        found[number] = replace(
            found.get(number, FlagName()),
            name=flag.get("name", ""),
            about=f"Probably: {about}" if flag.get("unsure") else about,
            town=flag["town"],
        )
    return found


def flag_towns(game: str) -> tuple[str, ...]:
    """The towns titan's notes on *game* have flags of, roughly as the story comes to them;
    last what is elsewhere, and everywhere."""
    return tuple(_notes(game).get("towns", ()))


def read_story_stages(game: str) -> tuple[StoryStage, ...]:
    """The stages of the story titan knows of *game*, each with what those before it have;
    none for a game it knows none of."""
    found: list[StoryStage] = []
    flags: dict[int, bool] = {}
    left_off: dict[int, str] = {}
    missing: tuple[str, ...] = ()
    for row in _notes(game, "stages").get("stages", ()):
        optional = row.get("optional", False)
        now = {
            **flags,
            **dict.fromkeys(row["on"], True),
            **dict.fromkeys(row.get("off", ()), False),
        }
        why = {
            **left_off,
            **{int(n): said for n, said in row.get("left_off", {}).items()},
        }
        stage = StoryStage(
            row["title"],
            row["about"],
            now,
            {number: said for number, said in why.items() if number not in now},
            (*missing, row["missing"]) if "missing" in row else missing,
            row.get("playable", True),
            optional,
        )
        found.append(stage)
        if not optional:
            flags, left_off, missing = now, dict(stage.left_off), stage.missing
    return tuple(found)


def read_flag_names(*paths: Optional[Path]) -> dict[int, FlagName]:
    """The flags in the lists among Exult's data (``exult_bg.flx``) or in a text file with one
    (a mod's ``autonotes.txt``), later files over earlier ones."""
    found: dict[int, FlagName] = {}
    for path in paths:
        if path is None or not path.is_file():
            continue
        if path.suffix.lower() == ".txt":
            _read_list(path.read_bytes(), found)
            continue
        with open_archive(path) as archive:
            for entry in archive.entries:
                text = archive.read(entry.index)
                if text.startswith(_LIST):
                    _read_list(text, found)
    return found


def _read_list(text: bytes, found: dict[int, FlagName]) -> None:
    for line in text.decode("utf-8", "replace").splitlines():
        match = _LINE.match(line.strip().lstrip(":"))
        if not match:
            continue
        number, said = int(match[1], 0), match[2].strip()
        known = found.get(number, FlagName())
        if _SYMBOL.fullmatch(said):
            found[number] = replace(known, symbol=said)
        else:
            found[number] = replace(known, note=said)


def find_flag_uses(
    world: U7UsecodeWorld,
) -> tuple[list[FlagUse], Mapping[int, frozenset[int]]]:
    """Every use of a flag in *world*'s functions, in their order; and for each function, those
    that call it."""
    uses: list[FlagUse] = []
    callers: dict[int, set[int]] = defaultdict(set)
    for number, definition in sorted(world.definitions.items()):
        for item in _walk(definition):
            if isinstance(item, FlagUse):
                uses.append(item)
            elif item != number:
                callers[item].add(number)
    return uses, {number: frozenset(by) for number, by in callers.items()}


def find_callers(
    world: U7UsecodeWorld, functions: Collection[int]
) -> Mapping[int, frozenset[int]]:
    """For each of *functions* that others call, those; as :func:`find_flag_uses` has them,
    but faster for a few."""
    callers: dict[int, set[int]] = defaultdict(set)
    calls = [struct.pack("<H", function & 0xFFFF) for function in functions]
    for number, definition in sorted(world.definitions.items()):
        record, data = definition.record, definition.stream.data
        start, end = record.code_offset, record.code_offset + record.code_size
        if not any(function in record.externs for function in functions) and all(
            data.find(call, start, end) < 0 for call in calls
        ):
            continue
        for item in _walk(definition):
            if isinstance(item, int) and item in functions and item != number:
                callers[item].add(number)
    return {number: frozenset(by) for number, by in callers.items()}


def _walk(definition: U7UsecodeDefinition) -> Iterator[FlagUse | int]:
    """The uses of flags in a function, and the numbers of the functions it calls."""
    record, data = definition.record, definition.stream.data

    def text(offset: int) -> str:
        start = record.data_offset + offset
        end = data.find(b"\0", start, record.data_offset + record.data_size)
        return data[start:end].decode("cp437") if end >= 0 else ""

    before: Optional[U7UsecodeInstruction] = None
    words: list[str] = []
    told = says = ""
    told_until = 0
    done = True
    for item in record.iter_instructions(data):
        code = item.opcode
        if told and item.code_offset >= told_until:
            told = says = ""
        if item.truncated:
            break
        if code in _PUSHS:
            words.append(text(item.operands[0]))
        elif code in _CMPS:
            count = item.operands[0]
            told = ", ".join(words[-count:]) if count else ""
            says = ""
            width = 32 if code == 0x87 else 16
            jump = item.operands[1]
            jump -= (jump >> (width - 1)) << width
            told_until = item.code_offset + len(item.raw) + jump
        elif code in _ADDSI:
            if done:
                says, done = "", False
            says += text(item.operands[0])
        elif code == _SAY:
            done = True
        elif code in _JMP:
            says = ""
        elif code == _CALL:
            if item.operands[0] < len(record.externs):
                yield record.externs[item.operands[0]]
        elif code in _CALLE:
            yield item.operands[0]
        elif code == _PUSHF:
            yield FlagUse(item.operands[0], record.func_id, False, None, told, says)
        elif code == _POPF:
            value = None
            if before is not None:
                if before.opcode in (_PUSH_TRUE, _PUSH_FALSE):
                    value = int(before.opcode == _PUSH_TRUE)
                elif before.opcode in (_PUSHB, _PUSHI, _PUSHI32):
                    value = before.operands[0]
            yield FlagUse(item.operands[0], record.func_id, True, value, told, says)
        if code not in _PUSHS:
            words.clear()
        before = item
