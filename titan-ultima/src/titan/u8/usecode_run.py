"""Run an event of Ultima VIII's usecode as if the player used a thing, to see what it shows.

Books, scrolls, plaques and gravestones have no file of their own: the class of their shape
looks at a book's *quality*, a number every object has, and shows the text for it.
:class:`UsecodeRunner` runs such a class for one quality and collects what it says and shows.

This is no game: there is no world around the thing. The functions of the engine that tell
about the thing itself are answered, all others say 0, every flag is off, and a process that
would run beside the others runs at once. What doesn't end by itself is stopped.

``EUSECODE.FLX`` has the classes (:mod:`titan.u8.flag_uses` describes it). The machine has a
stack of 16-bit values that grows downwards; a function finds its own values below the base
pointer and what it was given from 6 bytes above it on, the thing it's about first, as a
pointer to the thing's number.
"""

from __future__ import annotations

__all__ = [
    "BARK",
    "READERS",
    "Instruction",
    "UsecodeClasses",
    "UsecodeRunner",
    "instructions",
    "names_of_things",
]

import struct
from collections import defaultdict
from pathlib import Path
from typing import Callable, Iterator, Mapping, NamedTuple, Optional

from titan.archives import open_archive
from titan.errors import InvalidDataError
from titan.u8.flag_uses import OPERANDS, PUSH_TEXT

BARK = 0x49
"""The engine's function that has somebody say something, or names a thing one looks at."""
READERS: Mapping[int, str] = {
    0x6E: "book",
    0x6F: "scroll",
    0x70: "gravestone",
    0x71: "plaque",
}
"""The engine's functions that show something to read."""
FIRST_PERSON = 1024
"""Classes from here on are of people and of what has no shape: person 1 has class 1025."""
LOOK, USE = 0, 1
"""Events: the player clicks a thing, or double-clicks it."""

_NAMES_ENTRY, _FIRST_CLASS = 1, 2
_NAMES_START, _NAME_SIZE = 4, 13
EVENT_TABLE, _EVENT_COUNT = 12, 32
_HEADER = EVENT_TABLE + 4 * _EVENT_COUNT
CALL_GAME, CALL, SPAWN = 0x0F, 0x11, 0x57
FUNCTION_ENDS = (0x79, 0x7A)
_GET_SHAPE, _GET_FRAME = 0x0D, 0x0F
_GET_QUALITY, _GET_QUANTITY = 0x11, 0x13

_MEMORY, _STACK_TOP, _THING_PLACE, _THING = 0x10000, 0xF000, 0x100, 1000
_IN_MEMORY, _IN_TEXTS = 1, 2
"""The upper half of a pointer: to a place in memory, or to a text."""
_MOST_STEPS, _MOST_CALLS = 20_000, 12


class Instruction(NamedTuple):
    at: int
    opcode: int
    operands: bytes
    """A text's own bytes, for the instruction that has one."""
    after: int


def instructions(code: bytes, start: int = _HEADER) -> Iterator[Instruction]:
    """What the functions of a class do, from *start* on, one after the other."""
    at = start
    while at < len(code):
        opcode, operands = code[at], at + 1
        if opcode == PUSH_TEXT:
            operands += 2
            end = operands + struct.unpack_from("<H", code, at + 1)[0]
            after = end + 1
        elif opcode in OPERANDS:
            after = end = operands + OPERANDS[opcode]
        else:
            raise InvalidDataError(f"opcode {opcode:02X} isn't known")
        if after > len(code):
            raise InvalidDataError("the class ends within an instruction")
        yield Instruction(at, opcode, code[operands:end], after)
        at = after


class UsecodeClasses:
    """The classes of an ``EUSECODE.FLX``, by number. One for a thing has its shape's."""

    def __init__(self, names: Mapping[int, str], code: Mapping[int, bytes]) -> None:
        self.names = names
        self.code = code

    @classmethod
    def from_file(cls, path: str | Path) -> UsecodeClasses:
        with open_archive(Path(path)) as archive:
            there = {entry.index for entry in archive.entries}
            if _NAMES_ENTRY not in there:
                raise InvalidDataError(f"{path}: not Ultima VIII's usecode")
            names = archive.read(_NAMES_ENTRY)
            code = {
                index - _FIRST_CLASS: archive.read(index)
                for index in sorted(there)
                if index >= _FIRST_CLASS
            }
        return cls(
            {
                n: names[_NAMES_START + n * _NAME_SIZE :][:_NAME_SIZE]
                .split(b"\0")[0]
                .decode("cp437")
                for n in code
            },
            {n: found for n, found in code.items() if len(found) >= _HEADER},
        )

    def event(self, number: int, event: int) -> Optional[int]:
        """Where in class *number* the function for *event* starts; ``None`` without one."""
        code = self.code.get(number)
        if code is None:
            return None
        (place,) = struct.unpack_from("<I", code, EVENT_TABLE + 4 * event)
        return place + EVENT_TABLE if place else None

    def readers(self) -> list[int]:
        """The classes that show something to read when their things are used, themselves or
        through a function of another class."""
        calls: dict[int, set[int]] = defaultdict(set)
        found: set[int] = set()
        for number, code in self.code.items():
            for item in instructions(code):
                if item.opcode == CALL_GAME:
                    if int.from_bytes(item.operands[1:3], "little") in READERS:
                        found.add(number)
                elif item.opcode == CALL:
                    calls[number].add(int.from_bytes(item.operands[:2], "little"))
                elif item.opcode == SPAWN:
                    calls[number].add(int.from_bytes(item.operands[2:4], "little"))
        near = found | {n for n, called in calls.items() if called & found}
        return sorted(n for n in near if self.event(n, USE) is not None)

    def readings(self) -> Iterator[tuple[int, int, str]]:
        """Every text there is to read, shown or not: the class it's in, the function of the
        engine that shows it, and what it says."""
        for number, code in self.code.items():
            said = b""
            for item in instructions(code):
                if item.opcode == PUSH_TEXT:
                    said = item.operands
                elif item.opcode == CALL_GAME:
                    function = int.from_bytes(item.operands[1:3], "little")
                    if function in READERS and said:
                        yield number, function, said.decode("cp437")
                    said = b""


class _Stop(Exception):
    pass


def _signed(value: int, bits: int = 16) -> int:
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


_SUMS: Mapping[int, Callable[[int, int], int]] = {
    0x14: lambda a, b: a + b,
    0x1C: lambda a, b: a - b,
    0x1E: lambda a, b: a * b,
    0x20: lambda a, b: int(a / b) if b else 0,
    0x22: lambda a, b: a % b if b else 0,
}
_TESTS: Mapping[int, Callable[[int, int], int]] = {
    0x24: lambda a, b: a == b,
    0x28: lambda a, b: a < b,
    0x2A: lambda a, b: a <= b,
    0x2C: lambda a, b: a > b,
    0x2E: lambda a, b: a >= b,
    0x32: lambda a, b: bool(a and b),
    0x34: lambda a, b: bool(a or b),
    0x36: lambda a, b: a != b,
}
"""What to do with two values, by the opcode for 16 bits; the one for 32 is one higher."""
_BITS: Mapping[int, Callable[[int, int], int]] = {
    0x39: lambda a, b: a & b,
    0x3A: lambda a, b: a | b,
    0x3C: lambda a, b: a << (b & 15),
    0x3D: lambda a, b: a >> (b & 15),
}


class UsecodeRunner:
    """Runs the functions of *classes*."""

    def __init__(self, classes: UsecodeClasses) -> None:
        self.classes = classes
        self._items: dict[int, dict[int, Instruction]] = {}

    def run(
        self, number: int, event: int, quality: int, frame: int = 0, quantity: int = 0
    ) -> list[tuple[int, str]]:
        """What happens to be said and shown when *event* happens to a thing of class *number*
        with *quality*: the engine's function (:data:`BARK`, :data:`READERS`) and the text. Some
        go by the *frame* that shows the thing, or by how many it is."""
        start = self.classes.event(number, event)
        if start is None:
            return []
        self._thing = {
            _GET_SHAPE: number,
            _GET_FRAME: frame,
            _GET_QUALITY: quality,
            _GET_QUANTITY: quantity,
        }
        self._memory = bytearray(_MEMORY)
        self._sp = self._bp = _STACK_TOP
        self._texts: list[str] = [""]
        self._result = 0
        self._steps = 0
        self._shown: list[tuple[int, str]] = []
        self._memory[_THING_PLACE : _THING_PLACE + 2] = struct.pack("<H", _THING)
        self._push(_IN_MEMORY << 16 | _THING_PLACE, 4)
        try:
            self._call(number, start, 0)
        except _Stop:
            pass
        return self._shown

    # The stack.
    def _push(self, value: int, size: int = 2) -> None:
        self._sp = (self._sp - size) % _MEMORY
        self._write(self._sp, value, size)

    def _pop(self, size: int = 2) -> int:
        value = self._read(self._sp, size)
        self._sp = (self._sp + size) % _MEMORY
        return value

    def _read(self, place: int, size: int = 2) -> int:
        return int.from_bytes(self._memory[place : place + size], "little")

    def _write(self, place: int, value: int, size: int = 2) -> None:
        if place + size <= _MEMORY:
            data = (value & ((1 << 8 * size) - 1)).to_bytes(size, "little")
            self._memory[place : place + size] = data

    def _text(self, text: str) -> int:
        """The number of a new text."""
        self._texts.append(text)
        return len(self._texts) - 1

    def _said(self, number: int) -> str:
        return self._texts[number] if number < len(self._texts) else ""

    def _code(self, number: int) -> dict[int, Instruction]:
        if number not in self._items:
            code = self.classes.code.get(number, b"")
            self._items[number] = {item.at: item for item in instructions(code)}
        return self._items[number]

    def _call(self, number: int, start: int, depth: int) -> None:
        """Run the function at *start* of class *number*, with what it's given on the
        stack."""
        code = self._code(number)
        if start not in code or depth > _MOST_CALLS:
            raise _Stop
        sp, bp = self._sp, self._bp
        self._push(0, 4)  # where to go on, which is known here
        at = start
        while (item := code.get(at)) is not None:
            self._steps += 1
            if self._steps > _MOST_STEPS:
                raise _Stop
            opcode, operands, at = item.opcode, item.operands, item.after
            here = (self._bp + _signed(operands[0], 8)) % _MEMORY if operands else 0
            if opcode in (0x50, 0x79, 0x7A):
                break
            if opcode == PUSH_TEXT:
                self._push(self._text(operands.decode("cp437")))
            elif opcode == 0x5A:  # begin, with room for the function's own values
                self._push(self._bp)
                self._bp = self._sp
                for _ in range(operands[0]):
                    self._push(0, 1)
            elif opcode == 0x0A:
                self._push(_signed(operands[0], 8))
            elif opcode == 0x0B:
                self._push(int.from_bytes(operands, "little"))
            elif opcode == 0x0C:
                self._push(int.from_bytes(operands, "little"), 4)
            elif opcode == 0x00:
                self._write(here, self._pop(), 1)
            elif opcode in (0x01, 0x02):
                self._write(here, self._pop(2 * opcode), 2 * opcode)
            elif opcode == 0x3E:
                self._push(self._read(here, 1))
            elif opcode in (0x3F, 0x41, 0x42, 0x43):
                self._push(self._read(here))
            elif opcode == 0x40:
                self._push(self._read(here, 4), 4)
            elif opcode == 0x4B:
                self._push(_IN_MEMORY << 16 | here, 4)
            elif opcode == 0x4C:
                place = self._pop(4) % _MEMORY
                self._push(self._read(place, operands[0]), operands[0])
            elif opcode == 0x4D:
                place = self._pop(4) % _MEMORY
                self._write(place, self._pop(operands[0]), operands[0])
            elif opcode == 0x6B:
                self._push(_IN_TEXTS << 16 | self._pop(), 4)
            elif opcode == 0x69:
                self._push(_IN_TEXTS << 16 | self._read(here), 4)
            elif opcode == 0x6E:
                self._sp = (self._sp - _signed(operands[0], 8)) % _MEMORY
            elif opcode == 0x6F:
                place = (self._sp - _signed(operands[0], 8)) % _MEMORY
                self._push(_IN_MEMORY << 16 | place, 4)
            elif opcode == 0x59:  # which process this is
                self._push(1)
            elif opcode == 0x5D:
                self._push(self._result & 0xFF)
            elif opcode == 0x5E:
                self._push(self._result)
            elif opcode == 0x5F:
                self._push(self._result, 4)
            elif opcode == 0x60:
                self._push(_signed(self._pop()), 4)
            elif opcode == 0x61:
                self._push(self._pop(4))
            elif opcode == 0x12:
                self._result = self._pop()
            elif opcode in (0x08, 0x13):
                self._result = self._pop(4)
            elif opcode == 0x54:  # wait for a process, which has ended here
                process = self._pop()
                self._pop()
                self._push(process)
            elif opcode == 0x16:
                last, first = self._said(self._pop()), self._said(self._pop())
                self._push(self._text(first + last))
            elif opcode == 0x26:
                self._push(int(self._said(self._pop()) == self._said(self._pop())))
            elif opcode in (0x30, 0x31):
                self._push(int(not self._pop(4 if opcode & 1 else 2)))
            elif opcode == 0x3B:
                self._push(~self._pop())
            elif opcode in _BITS:
                b, a = self._pop(), self._pop()
                self._push(_BITS[opcode](a, b))
            elif opcode & 0xFE in _SUMS or opcode & 0xFE in _TESTS:
                size = 4 if opcode & 1 else 2
                b, a = (_signed(self._pop(size), 8 * size) for _ in range(2))
                if opcode & 0xFE in _SUMS:
                    self._push(_SUMS[opcode & 0xFE](a, b), size)
                else:
                    self._push(int(_TESTS[opcode & 0xFE](a, b)))
            elif (
                opcode == 0x4E or opcode == 0x73
            ):  # a flag; whether a search found more
                self._push(0)
            elif opcode == 0x4F:
                self._pop()
            elif opcode == 0x51:
                if not self._pop():
                    at += struct.unpack("<h", operands)[0]
            elif opcode == 0x52:
                at += struct.unpack("<h", operands)[0]
            elif opcode == CALL_GAME:
                self._ask(operands[0], int.from_bytes(operands[1:3], "little"))
            elif opcode == CALL:
                called, place = struct.unpack("<HH", operands)
                self._call(called, place + EVENT_TABLE, depth + 1)
            elif opcode == SPAWN:
                called, place = struct.unpack("<HH", operands[2:6])
                thing, after = self._pop(4), self._sp
                self._push(thing, 4)
                self._call(called, place + EVENT_TABLE, depth + 1)
                self._sp, self._result = after, 2
            # What is left frees texts, waits, or searches the world.
        self._sp, self._bp = sp, bp

    def _ask(self, size: int, function: int) -> None:
        """The engine's *function*, with *size* bytes of parameters on the stack."""
        self._result = self._thing.get(function, 0)
        if function != BARK and function not in READERS:
            return
        for place in range(self._sp, self._sp + size - 2, 2):
            pointer = self._read(place, 4)
            if pointer >> 16 == _IN_TEXTS:
                self._shown.append((function, self._said(pointer & 0xFFFF)))
                return


def names_of_things(classes: UsecodeClasses) -> dict[int, str]:
    """What the game says when one looks at a thing, by the number of its shape."""
    runner = UsecodeRunner(classes)
    found = {}
    for number in classes.code:
        if number < FIRST_PERSON:
            said = [text for how, text in runner.run(number, LOOK, 0) if how == BARK]
            if said:
                found[number] = " ".join(said[0].split())
    return found
