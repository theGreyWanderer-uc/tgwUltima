"""The scripts of the Underworlds' conversations: ``CNV.ARK`` of both games.

Each entry of the archive is a program for a small stack machine with 16-bit words. It starts
with a header::

    u16  0x0828
    u16  0
    u16  length of the code, in words
    u16  0, 0
    u16  number of the block of STRINGS.PAK with what is said
    u16  words of memory it needs
    u16  how many functions and variables of the game it uses

then what it uses of the game, with their names, and then the code::

    u16  length of the name, and the name
    u16  number of the function, or where in memory the variable is
    u16  1
    u16  0x0111 for a function, 0x010F for a variable
    u16  what it returns or is: 0 nothing, 0x0129 a number, 0x012B a text

A jump is counted from the word after the instruction's own; a call has the place itself. The
layout and the instructions' names are from the Underworld Adventures project's
``uw-formats.txt``; all 199 programs of the two games come apart without a remainder.

Example::

    from titan.uw2.conversation import Conversation, format_code

    conversation = Conversation.from_bytes(archive.read(1))
    print(conversation.functions[0])  # babl_menu
    print(format_code(conversation, strings.blocks[conversation.block]))
"""

from __future__ import annotations

__all__ = [
    "Conversation",
    "Instruction",
    "UWConversationError",
    "format_code",
    "instructions",
]

import struct
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from titan.errors import InvalidDataError

MAGIC = 0x0828
_HEADER = struct.Struct("<8H")
_IMPORT = struct.Struct("<4H")
_FUNCTION, _VARIABLE = 0x0111, 0x010F

OPCODES = (
    "NOP OPADD OPMUL OPSUB OPDIV OPMOD OPOR OPAND OPNOT TSTGT TSTGE TSTLT TSTLE TSTEQ TSTNE "
    "JMP BEQ BNE BRA CALL CALLI RET PUSHI PUSHI_EFF POP SWAP PUSHBP POPBP SPTOBP BPTOSP ADDSP "
    "FETCHM STO OFFSET START SAVE_REG PUSH_REG STRCMP EXIT_OP SAY_OP RESPOND_OP OPNEG"
).split()
_WITH_VALUE = frozenset("JMP BEQ BNE BRA CALL CALLI PUSHI PUSHI_EFF".split())
_BRANCHES = frozenset(("BEQ", "BNE", "BRA"))


class UWConversationError(InvalidDataError):
    """Raised for what isn't a conversation."""


@dataclass(frozen=True)
class Instruction:
    """One instruction. A branch's *value* is the place it goes to, like a jump's."""

    at: int
    name: str
    value: Optional[int] = None


@dataclass(frozen=True)
class Conversation:
    """One conversation's program."""

    block: int
    """The block of ``STRINGS.PAK`` with what is said."""
    memory: int
    functions: Mapping[int, str]
    """What the game does for it, by number."""
    variables: Mapping[int, str]
    """What it sees of the game, by where in its memory that is."""
    code: tuple[int, ...]

    @classmethod
    def from_bytes(cls, data: bytes) -> Conversation:
        if len(data) < _HEADER.size:
            raise UWConversationError("too short for a conversation")
        magic, _, words, _, _, block, memory, used = _HEADER.unpack_from(data)
        if magic != MAGIC:
            raise UWConversationError(f"starts with 0x{magic:04X}, not 0x{MAGIC:04X}")
        found: dict[int, dict[int, str]] = {_FUNCTION: {}, _VARIABLE: {}}
        at = _HEADER.size
        try:
            for _ in range(used):
                (length,) = struct.unpack_from("<H", data, at)
                name = data[at + 2 : at + 2 + length].decode("latin-1")
                at += 2 + length
                number, _, kind, _ = _IMPORT.unpack_from(data, at)
                at += _IMPORT.size
                found.setdefault(kind, {})[number] = name
            code = struct.unpack_from(f"<{words}H", data, at)
        except struct.error:
            raise UWConversationError("ends before its code does") from None
        return cls(block, memory, found[_FUNCTION], found[_VARIABLE], code)


def instructions(conversation: Conversation) -> list[Instruction]:
    """The program, from the first word to the last."""
    code = conversation.code
    found = []
    at = 0
    while at < len(code):
        start, number = at, code[at]
        at += 1
        if number >= len(OPCODES):
            found.append(Instruction(start, "DATA", number))
            continue
        name, value = OPCODES[number], None
        if name in _WITH_VALUE:
            if at >= len(code):
                raise UWConversationError(f"ends in the middle of {name}")
            value = code[at]
            if name in _BRANCHES:
                value = (at + value) & 0xFFFF
            at += 1
        found.append(Instruction(start, name, value))
    return found


def format_code(conversation: Conversation, strings: Sequence[str] = ()) -> str:
    """The program as text: an instruction on each line, with the names of what it uses and
    what it says."""
    lines = []
    for one in instructions(conversation):
        note = ""
        if one.name == "CALLI":
            note = conversation.functions.get(one.value or 0, "")
        elif one.name == "PUSHI" and one.value is not None:
            # A number may be a place in memory or a text; what for shows in what follows.
            known = conversation.variables.get(one.value)
            said = strings[one.value] if 0 < one.value < len(strings) else ""
            note = " / ".join(filter(None, (known, repr(said)[:60] if said else "")))
        value = "" if one.value is None else str(one.value)
        lines.append(f"{one.at:6}  {one.name:<10} {value:<6} {note}".rstrip())
    return "\n".join(lines)
