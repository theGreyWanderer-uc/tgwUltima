"""Ultima VIII's usecode as a listing: an instruction of a class on each line."""

from __future__ import annotations

__all__ = ["ENGINE_NAMES", "format_class"]

import struct
from typing import Mapping

from titan.u8.flag_uses import EVENTS, PUSH_TEXT
from titan.u8.usecode_run import (
    CALL,
    CALL_GAME,
    EVENT_TABLE,
    FUNCTION_ENDS,
    SPAWN,
    Instruction,
    UsecodeClasses,
    instructions,
)

_SPAWN_INLINE = 0x58
_JUMPS = (0x51, 0x52)
_FLAGS = (0x4E, 0x4F)

_NAMES: Mapping[int, str] = {
    0x00: "set byte",
    0x01: "set",
    0x02: "set long",
    0x03: "set bytes",
    0x08: "result long",
    0x09: "set item",
    0x0A: "push byte",
    0x0B: "push",
    0x0C: "push long",
    0x0D: "push text",
    0x0E: "make list",
    0x0F: "engine",
    0x11: "call",
    0x12: "result",
    0x13: "result long",
    0x14: "add",
    0x16: "join texts",
    0x17: "join lists",
    0x19: "union of lists",
    0x1A: "remove texts",
    0x1B: "remove items",
    0x1C: "subtract",
    0x1E: "multiply",
    0x20: "divide",
    0x22: "modulo",
    0x24: "is",
    0x26: "is text",
    0x28: "less",
    0x2A: "less or equal",
    0x2C: "greater",
    0x2E: "greater or equal",
    0x30: "not",
    0x32: "and",
    0x34: "or",
    0x36: "is not",
    0x38: "is in list",
    0x39: "bits and",
    0x3A: "bits or",
    0x3B: "bits not",
    0x3C: "shift left",
    0x3D: "shift right",
    0x3E: "get byte",
    0x3F: "get",
    0x40: "get long",
    0x41: "get text",
    0x42: "get list",
    0x43: "get texts",
    0x44: "get item",
    0x45: "get bytes",
    0x4B: "pointer to",
    0x4C: "read",
    0x4D: "write",
    0x4E: "get flag",
    0x4F: "set flag",
    0x50: "return",
    0x51: "jump unless",
    0x52: "jump",
    0x53: "suspend",
    0x54: "wait for",
    0x57: "spawn",
    0x58: "spawn inline",
    0x59: "push process",
    0x5A: "begin",
    0x5D: "push result byte",
    0x5E: "push result",
    0x5F: "push result long",
    0x60: "to long",
    0x61: "to word",
    0x62: "free text",
    0x63: "free texts",
    0x64: "free list",
    0x65: "free text on stack",
    0x66: "free list on stack",
    0x67: "free texts on stack",
    0x69: "pointer to text",
    0x6B: "text to pointer",
    0x6C: "keep",
    0x6D: "push process result",
    0x6E: "drop",
    0x6F: "pointer to stack",
    0x70: "for each thing",
    0x73: "next thing",
    0x74: "search for",
    0x75: "for each item",
    0x76: "for each text",
    0x77: "process info",
    0x78: "process alone",
    0x79: "end",
    0x7A: "end of code",
}
"""What an instruction does. One without a name of its own does it with 32 bits instead of the
16 of the one before."""

ENGINE_NAMES: Mapping[int, str] = {
    0x00: "target", 0x02: "touch", 0x03: "x", 0x04: "y", 0x05: "z",
    0x06: "centre x", 0x07: "centre y", 0x08: "centre z", 0x0C: "point", 0x0D: "shape",
    0x0E: "set shape", 0x0F: "frame", 0x10: "set frame", 0x11: "quality",
    0x13: "quantity", 0x15: "container", 0x16: "root container", 0x19: "q",
    0x1A: "set q", 0x1B: "set quality", 0x1D: "set quantity", 0x1E: "family",
    0x1F: "type flag", 0x20: "status", 0x21: "status or", 0x22: "status and",
    0x23: "footpad", 0x25: "overlaps", 0x26: "overlaps flat", 0x27: "is on",
    0x2B: "ascend", 0x2C: "weight", 0x2D: "whole weight", 0x2E: "surface weight",
    0x31: "may create at", 0x32: "create", 0x33: "may create at point",
    0x34: "may create in", 0x35: "push", 0x36: "pop to place", 0x37: "pop to container",
    0x38: "pop", 0x39: "pop to end", 0x3A: "destroy", 0x3B: "remove contents",
    0x3C: "destroy contents", 0x3D: "is explosive", 0x3E: "move", 0x40: "may move to",
    0x41: "may move into", 0x42: "is person", 0x44: "hurl", 0x45: "shoot", 0x46: "fall",
    0x47: "grab", 0x49: "bark", 0x4A: "ask", 0x4B: "ask amount", 0x4C: "open gump",
    0x4D: "close gump", 0x50: "map array", 0x52: "set map array", 0x53: "receive hit",
    0x54: "explode", 0x55: "can reach", 0x56: "range", 0x58: "way to place",
    0x59: "way from place", 0x5A: "way to", 0x5B: "way from", 0x5C: "look", 0x5D: "use",
    0x61: "got hit", 0x67: "enter fast area", 0x6D: "guardian speaks", 0x6E: "read book",
    0x6F: "read scroll", 0x70: "read gravestone", 0x71: "read plaque",
    0x72: "egg width", 0x73: "egg depth", 0x74: "set egg width", 0x75: "set egg depth",
    0x76: "egg number", 0x77: "set egg number", 0x79: "hatch monster",
    0x7A: "monster number", 0x80: "is busy", 0x81: "enemies near", 0x82: "is in combat",
    0x83: "start combat", 0x84: "stop combat", 0x85: "set target", 0x86: "target of",
    0x87: "set alignment", 0x88: "alignment", 0x89: "set enemy alignment",
    0x8A: "enemy alignment", 0x8B: "is enemy", 0x8C: "is dead", 0x8D: "die",
    0x8E: "revive", 0x8F: "is immortal", 0x90: "set immortal", 0x91: "clear immortal",
    0x92: "withstands death", 0x93: "set withstand death", 0x94: "clear withstand death",
    0x95: "feigns death", 0x96: "set feign death", 0x97: "clear feign death",
    0x9C: "direction", 0x9D: "map", 0x9E: "teleport", 0x9F: "animate",
    0xA0: "last animation", 0xA1: "walk to place", 0xA2: "walk to", 0xA3: "strength",
    0xA4: "intelligence", 0xA5: "dexterity", 0xA6: "health", 0xA7: "mana",
    0xA8: "set strength", 0xA9: "set intelligence", 0xAA: "set dexterity",
    0xAB: "set health", 0xAC: "set mana", 0xAD: "create person", 0xAE: "set activity",
    0xAF: "set air walk", 0xB0: "air walk", 0xB1: "schedule", 0xB2: "equipment",
    0xB3: "set equipment", 0xB4: "close all gumps", 0xB5: "scroll to",
    0xB6: "random below", 0xB7: "random between", 0xB8: "grant peace",
    0xB9: "number to text", 0xBB: "play music", 0xBC: "player name", 0xBD: "ignite",
    0xBE: "centre view on", 0xBF: "move view", 0xC6: "start quake", 0xC7: "stop quake",
    0xC8: "invert screen", 0xCA: "processes", 0xCB: "end processes",
    0xCC: "teleport to egg", 0xCD: "end processes", 0xCF: "in stasis",
    0xD0: "set stasis", 0xD1: "ethereal top", 0xD2: "tick", 0xD4: "can exist at",
    0xD5: "show sprite", 0xD6: "show sprite", 0xD7: "family of shape", 0xD8: "hours",
    0xD9: "minutes", 0xDA: "seconds", 0xDB: "set hours", 0xDE: "fade to black",
    0xDF: "fade from black", 0xE0: "fade to colour", 0xE1: "lightning",
    0xE2: "fade to white", 0xE3: "fade from white", 0xE4: "end game", 0xE5: "feed",
    0xE6: "more strength", 0xE7: "more intelligence", 0xE8: "more dexterity",
    0xE9: "avatar stops combat", 0xEA: "avatar starts combat", 0xEB: "avatar in combat",
    0xEC: "play sound", 0xED: "play sound", 0xEE: "play sound", 0xEF: "play background",
    0xF0: "play background", 0xF1: "play background", 0xF2: "sound is playing",
    0xF3: "set volume", 0xF4: "stop sound", 0xF5: "stop sound", 0xF8: "stop music",
    0xFB: "fireball", 0xFC: "may cheat", 0xFD: "let cheat", 0xFE: "game is running",
}  # fmt: skip
"""What the engine's functions do, by number, as far as they do anything."""


def format_class(
    classes: UsecodeClasses, number: int, flags: Mapping[int, str] = {}
) -> str:
    """The functions of class *number*, with the names of the *flags* they use."""
    starts: dict[int | None, list[str]] = {}
    for event in range(32):
        name = EVENTS[event] if event < len(EVENTS) and EVENTS[event] else str(event)
        starts.setdefault(classes.event(number, event), []).append(name)
    lines, begins = [], True
    for one in instructions(classes.code.get(number, b"")):
        if begins:
            called = f" for {', '.join(starts[one.at])}" if one.at in starts else ""
            lines += ["", f"function {one.at:04X}{called}"]
        name = _NAMES.get(one.opcode) or f"{_NAMES.get(one.opcode - 1, '?')} long"
        lines.append(f"{one.at:04X}  {name} {_operands(classes, one, flags)}".rstrip())
        begins = one.opcode in FUNCTION_ENDS
    return "\n".join(lines[1:])


def _operands(
    classes: UsecodeClasses, one: Instruction, flags: Mapping[int, str]
) -> str:
    data = one.operands
    if one.opcode == PUSH_TEXT:
        return f'"{data.decode("cp437")}"'.replace("\n", "\\n")
    if one.opcode == CALL_GAME:
        function = int.from_bytes(data[1:3], "little")
        name = ENGINE_NAMES.get(function, "")
        return f"{function:02X}{f' ({name})' if name else ''}, {data[0]} bytes"
    if one.opcode in (CALL, SPAWN, _SPAWN_INLINE):
        number, at = struct.unpack_from("<HH", data, 0 if one.opcode == CALL else 2)
        name = classes.names.get(number, str(number))
        given = "" if one.opcode == CALL else f", {data[0]} bytes"
        return f"{name} {at + EVENT_TABLE:04X}{given}"
    if one.opcode in _JUMPS:
        return f"to {one.after + int.from_bytes(data, 'little', signed=True):04X}"
    if one.opcode in _FLAGS:
        flag, width = struct.unpack("<HB", data)
        name = f" ({flags[flag]})" if flag in flags else ""
        return f"{flag}{name}{f', {width} bits' if width > 1 else ''}"
    if one.opcode in (0x0A, 0x0B, 0x0C, 0x6E):
        return str(int.from_bytes(data, "little", signed=True))
    return " ".join(
        f"{int.from_bytes((byte,), 'little', signed=True)}" for byte in data
    )
