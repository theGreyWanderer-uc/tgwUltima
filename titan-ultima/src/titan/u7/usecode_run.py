"""Run a function of Ultima VII's usecode as if the player used a thing, to see what it shows.

Books, scrolls, signs and gravestones have no file of their own: the script of their shape
looks at a book's *quality*, a number from 0 to 255 every object can have, and shows the text
for it. :class:`UsecodeRunner` runs such a function for one quality and collects what it shows.

This is no game: there is no world around the thing. The few functions of the engine that tell
about the thing itself are answered, everything else says 0, and no flag is set. Conversations
end at once. A function that doesn't end by itself is stopped.
"""

from __future__ import annotations

__all__ = ["Shown", "UsecodeRunner"]

import struct
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Literal, Mapping, Optional, Union

from titan.u7.usecode import U7UsecodeInstruction
from titan.u7.usecode_analysis import U7UsecodeWorld

Value = Union[int, str, list]

_THING, _AVATAR = 1000, 356
"""What stands for the thing used and for the player's character."""
_DOUBLE_CLICK = 1
_MOST_STEPS, _MOST_CALLS = 100_000, 20

_ENGINE: Mapping[str, Mapping[int, str]] = {
    "bg": {
        0x00: "random",
        0x11: "shape",
        0x14: "quality",
        0x1B: "person",
        0x27: "name",
        0x32: "runes",
        0x55: "book",
    },
    "si": {
        0x00: "random",
        0x18: "shape",
        0x1C: "quality",
        0x23: "person",
        0x30: "name",
        0x3E: "runes",
        0x6A: "book",
    },
}
"""The engine's functions that matter here, by number; the two games number them apart."""

_COMPARE: Mapping[int, Callable[[int, int], int]] = {
    0x0A: lambda a, b: a - b,
    0x0B: lambda a, b: a // b if b else 0,
    0x0C: lambda a, b: a * b,
    0x0D: lambda a, b: a % b if b else 0,
    0x16: lambda a, b: a > b,
    0x17: lambda a, b: a < b,
    0x18: lambda a, b: a >= b,
    0x19: lambda a, b: a <= b,
}
_ASKS = (0x38, 0x39)
"""The opcodes that call a function of the engine."""
_LONG = 0x80
"""Added to an opcode whose jump or place is 32 bits long."""


@dataclass(frozen=True)
class Shown:
    """What a function put on the screen."""

    kind: Literal["book", "runes"]
    """``"book"`` for a book's or a scroll's pages, ``"runes"`` for a sign, a plaque or a
    gravestone."""
    text: str
    """All of it; of runes, a line for each of the sign's."""


class _Stop(Exception):
    pass


def _number(value: Value) -> int:
    if isinstance(value, list):
        return _number(value[0]) if value else 0
    return value if isinstance(value, int) else int(bool(value))


def _listed(value: Value) -> list:
    if isinstance(value, list):
        return value
    return [value] if value else []


def _signed(value: int, bits: int) -> int:
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


@dataclass(frozen=True)
class _Code:
    """A function ready to run."""

    parameters: int
    externs: list[int]
    items: list[U7UsecodeInstruction]
    places: Mapping[int, int]
    """Where in :attr:`items` the instruction at an offset is."""
    texts: bytes


_NO_CODE = _Code(0, [], [], {}, b"")


class UsecodeRunner:
    """Runs the functions of *world*, which is of *game* ``"bg"`` or ``"si"``."""

    def __init__(self, world: U7UsecodeWorld, game: str) -> None:
        self.world = world
        self.engine = _ENGINE[game]
        self._code: dict[tuple[int, bool], _Code] = {}
        self._showing = [
            struct.pack("<BH", opcode, number)
            for number, what in self.engine.items()
            if what in ("book", "runes")
            for opcode in _ASKS
        ]

    def shows(self, function: int) -> bool:
        """Whether *function* itself opens a book or puts up a sign."""
        found = self.world.get_function(function)
        if found is None:
            return False
        # Few do, and to decode them all takes a second: only those with the bytes of such a call.
        start, data = found.record.code_offset, found.stream.data
        end = start + found.record.code_size
        if all(data.find(call, start, end) < 0 for call in self._showing):
            return False
        return any(
            self.engine.get(item.intrinsic_id or 0) in ("book", "runes")
            for item in self._function(function).items
            if item.is_intrinsic_call
        )

    def run(self, function: int, shape: int, quality: int) -> Optional[Shown]:
        """What *function* shows for a thing of *shape* with *quality* that the player
        double-clicks; ``None`` when that is nothing."""
        self._shape, self._quality, self._event = shape, quality, _DOUBLE_CLICK
        self._said, self._book = "", False
        self._told: list[str] = []
        self._runes: list[str] = []
        self._steps = 0
        try:
            self._call(function, [], 0)
        except _Stop:
            pass
        if self._runes:
            return Shown("runes", "\n".join(self._runes))
        text = "".join(self._told)
        return Shown("book", text) if self._book and text.strip() else None

    def _function(self, number: int, original: bool = False) -> _Code:
        """Function *number*, or the game's own that a mod has replaced."""
        key = number, original
        if key not in self._code:
            definition = self.world.get_function(number, original=original)
            if definition is None:
                self._code[key] = _NO_CODE
            else:
                record, data = definition.record, definition.stream.data
                items = record.iter_instructions(data)
                start = record.data_offset
                self._code[key] = _Code(
                    record.num_args,
                    record.externs,
                    items,
                    {item.code_offset: at for at, item in enumerate(items)},
                    data[start : start + record.data_size],
                )
        return self._code[key]

    def _call(
        self, number: int, stack: list[Value], depth: int, original: bool = False
    ) -> Optional[Value]:
        """Run function *number* with its parameters on the caller's *stack*. Returns what it
        returns; ``None`` for one that returns nothing."""
        function = self._function(number, original)
        code, places, texts = function.items, function.places, function.texts
        if not code or depth > _MOST_CALLS:
            raise _Stop
        own: defaultdict[int, Value] = defaultdict(int)
        for slot in reversed(range(function.parameters)):
            own[slot] = stack.pop() if stack else 0
        mine: list[Value] = []
        at = 0

        def pop() -> Value:
            return mine.pop() if mine else 0

        def text(place: int) -> str:
            return texts[place:].split(b"\0", 1)[0].decode("cp437")

        while at < len(code):
            item = code[at]
            at += 1
            self._steps += 1
            if self._steps > _MOST_STEPS:
                raise _Stop
            opcode, operands = item.opcode, item.operands
            jump = False
            if opcode in (0x05, 0x85):  # jump unless
                jump = not _number(pop())
            elif opcode in (0x06, 0x86):  # jump
                jump = True
            elif opcode in (0x04, 0x84, 0x07, 0x87, 0x31, 0xB1):  # a conversation's
                jump = True
            elif opcode in (0x02, 0x82):  # the next one of a list
                count, _most, one, several = operands[:4]
                things, done = _listed(own[several]), _number(own[count])
                if done < len(things):
                    own[one], own[count] = things[done], done + 1
                else:
                    jump = True
            elif opcode in (0x2E, 0xAE):
                if at < len(code) and code[at].operands:
                    own[code[at].operands[0]] = 0
            elif opcode == 0x09:
                b, a = pop(), pop()
                if isinstance(a, str) or isinstance(b, str):
                    mine.append(f"{a or ''}{b or ''}")
                else:
                    mine.append(_number(a) + _number(b))
            elif opcode in _COMPARE:
                right, left = _number(pop()), _number(pop())
                mine.append(int(_COMPARE[opcode](left, right)))
            elif opcode in (0x1A, 0x22):  # differs from, is
                b, a = pop(), pop()
                same = a == b if type(a) is type(b) else _number(a) == _number(b)
                mine.append(int(same == (opcode == 0x22)))
            elif opcode in (0x0E, 0x0F):  # and, or
                b, a = bool(pop()), bool(pop())
                mine.append(int(a and b if opcode == 0x0E else a or b))
            elif opcode == 0x10:
                mine.append(int(not pop()))
            elif opcode == 0x12:
                own[operands[0]] = pop()
            elif opcode in (0x13, 0x14):
                mine.append(int(opcode == 0x13))
            elif opcode in (0x1C, 0x9C):
                self._said += text(operands[0])
            elif opcode == 0x2F:
                self._said += str(own[operands[0]] or "")
            elif opcode == 0x33:  # say
                self._told.append(self._said)
                self._said = ""
            elif opcode in (0x1D, 0x9D):
                mine.append(text(operands[0]))
            elif opcode == 0x1E:  # a list of as many
                parts = [pop() for _ in range(operands[0])]
                flat: list[Value] = []
                for part in parts:
                    flat += part if isinstance(part, list) else [part]
                mine.append(flat)
            elif opcode == 0x1F:
                mine.append(_signed(operands[0], 16))
            elif opcode == 0x9F:
                mine.append(_signed(operands[0], 32))
            elif opcode == 0x44:
                mine.append(operands[0])
            elif opcode == 0x21:
                mine.append(own[operands[0]])
            elif opcode == 0x26:
                place, things = _number(pop()), _listed(own[operands[0]])
                mine.append(things[place - 1] if 0 < place <= len(things) else 0)
            elif opcode == 0x46:
                place, value = _number(pop()), pop()
                things = list(_listed(own[operands[0]]))
                if 0 < place <= 0x1000:
                    things += [0] * (place - len(things))
                    things[place - 1] = value
                    own[operands[0]] = things
            elif opcode == 0x30:
                things, value = _listed(pop()), pop()
                mine.append(int(value in things))
            elif opcode == 0x4A:
                b, a = pop(), pop()
                mine.append(_listed(a) + _listed(b))
            elif opcode in (0x24, 0xA4, 0x47, 0xC7, 0x52):
                if opcode == 0x24:
                    if operands[0] >= len(function.externs):
                        raise _Stop
                    called = function.externs[operands[0]]
                else:
                    called = operands[0]
                    if opcode != 0xA4:
                        pop()  # the thing it is called for
                result = self._call(called, mine, depth + 1, opcode == 0x52)
                if result is not None:
                    mine.append(result)
            elif opcode in _ASKS:
                asked = [pop() for _ in range(operands[1])]
                answer = self._ask(operands[0], asked)
                if opcode == 0x38:
                    mine.append(answer)
            elif opcode == 0x2D:
                return pop()
            elif opcode in (0x25, 0x2C, 0x32):
                return 0 if opcode == 0x32 else None
            elif opcode in (0x3F, 0xBF):  # give up everything
                raise _Stop
            elif opcode == 0x3E:
                mine.append(_THING)
            elif opcode == 0x48:
                mine.append(self._event)
            elif opcode == 0x4B:
                self._event = _number(pop())
            elif opcode in (
                0x42,
                0x50,
                0x54,
                0x60,
            ):  # a flag, a value kept between calls
                mine.append(0)
            elif opcode in (0x43, 0x51, 0x55):
                pop()
            elif opcode not in (0x40, 0x4C, 0x4D, 0xCD, 0x62):
                raise _Stop  # nothing a book needs
            if jump:
                far = _signed(operands[-1], 32 if opcode & _LONG else 16)
                at = places.get(item.code_offset + len(item.raw) + far, len(code))
        return None

    def _ask(self, number: int, asked: list[Value]) -> Value:
        """What the engine's function *number* answers."""
        what = self.engine.get(number)
        if what == "quality":
            return self._quality
        if what == "shape":
            return self._shape
        if what == "random":
            return 1
        if what == "person":
            return _AVATAR
        if what == "name":
            return "Avatar"
        if what == "book":
            self._book = True
        elif what == "runes" and len(asked) > 1:
            self._runes += [str(line) for line in _listed(asked[1])]
        return 0
