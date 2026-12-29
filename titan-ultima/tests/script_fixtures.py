"""Assemblers for the games' scripts, for tests that need one that talks."""

from __future__ import annotations

import re
import struct
from typing import Mapping

from titan.u7.usecode import _OPCODE_INFO
from titan.uw2.conversation import OPCODES

_U7_CODES = {name: (code, kinds) for code, (name, kinds) in _OPCODE_INFO.items()}
_WORD = re.compile(r'"[^"]*"|\S+')


def u7_function(
    number: int, source: str, calls: tuple[int, ...] = (), takes: int = 1
) -> bytes:
    """A function of Ultima VII's usecode. A line has an instruction's name with ``_`` for its
    spaces and what it takes: ``pushs "a text"``, ``pushi -20``, ``jne there``. ``there:``
    names a place."""
    data = bytearray()
    texts: dict[str, int] = {}
    code = bytearray()
    places: dict[str, int] = {}
    jumps: list[tuple[int, str]] = []
    for line in filter(None, map(str.strip, source.splitlines())):
        if line.endswith(":") and '"' not in line:
            places[line[:-1]] = len(code)
            continue
        name, *values = _WORD.findall(line)
        opcode, kinds = _U7_CODES[name.replace("_", " ")]
        code.append(opcode)
        for kind, value in zip(kinds, values, strict=True):
            if kind == "data":
                text = value.strip('"')
                if text not in texts:
                    texts[text] = len(data)
                    data += text.encode() + b"\0"
                code += struct.pack("<H", texts[text])
            elif kind == "offset":
                jumps.append((len(code), value))
                code += b"\0\0"
            elif kind == "byte":
                code.append(int(value, 0))
            else:
                code += struct.pack("<H", int(value, 0) & 0xFFFF)
    for at, place in jumps:
        struct.pack_into("<h", code, at, places[place] - at - 2)
    body = (
        struct.pack("<H", len(data)) + data + struct.pack("<3H", takes, 9, len(calls))
    )
    body += struct.pack(f"<{len(calls)}H", *calls) + code
    return struct.pack("<HH", number, len(body)) + body


def uw_conversation(
    source: str,
    functions: dict[int, str],
    variables: dict[int, str] | None = None,
    block: int = 0x0E01,
) -> bytes:
    """A conversation of an Underworld. Lines are like ``PUSHI 3`` and ``BEQ there``;
    ``there:`` names a place."""
    code: list[int] = []
    places: dict[str, int] = {}
    jumps: list[tuple[int, str, bool]] = []
    for line in filter(None, map(str.strip, source.splitlines())):
        if line.endswith(":"):
            places[line[:-1]] = len(code)
            continue
        name, *values = line.split()
        code.append(OPCODES.index(name))
        for value in values:
            if not re.fullmatch(r"-?\d+", value):
                jumps.append((len(code), value, name in ("BEQ", "BNE", "BRA")))
                value = "0"
            code.append(int(value) & 0xFFFF)
    for at, place, near in jumps:
        code[at] = (places[place] - (at if near else 0)) & 0xFFFF
    used = b""
    for kind, names in ((0x0111, functions), (0x010F, variables or {})):
        for number, name in names.items():
            used += struct.pack("<H", len(name)) + name.encode()
            used += struct.pack("<4H", number, 1, kind, 0x0129)
    count = len(functions) + len(variables or {})
    header = struct.pack("<8H", 0x0828, 0, len(code), 0, 0, block, 32, count)
    return header + used + struct.pack(f"<{len(code)}H", *code)


def u8_class(events: dict[int, bytes], rest: bytes = b"") -> bytes:
    """A class of Ultima VIII's usecode with a function for each of *events*, and more that
    others call."""
    table, code = [0] * 32, b""
    for event, function in events.items():
        table[event] = 128 + len(code)
        code += function
    return bytes(12) + struct.pack("<32I", *table) + code + rest


def u8_text(said: str) -> bytes:
    """Puts a text on the stack."""
    return b"\x0d" + struct.pack("<H", len(said)) + said.encode() + b"\0"


def u8_engine(function: int, size: int) -> bytes:
    """Calls a function of the engine with *size* bytes from the stack."""
    return b"\x0f" + bytes([size]) + struct.pack("<H", function)


def u8_says(texts: Mapping[int, str], by: int, function: int = 0x49) -> bytes:
    """A function that says the one of *texts* whose number is what the engine's function *by*
    tells of the thing: its quality, its frame and the like. *function* can show it instead."""
    code = b"\x5a\0"
    for number, text in texts.items():
        said = u8_text(text) + b"\x6b\x40\x06" + u8_engine(function, 8) + b"\x50"
        code += b"\x4b\x06" + u8_engine(by, 4) + b"\x6e\xfc\x5e\x0a" + bytes([number])
        code += b"\x24\x51" + struct.pack("<h", len(said)) + said
    return code + b"\x79"
