"""Runs small parts of Akalabeth's program, to see what they draw.

The game has no pictures in its files: functions of its program draw them, line by line.
:class:`Machine` does what such a function says and hands every call to one of the program's
drawing functions to titan. It knows only the instructions that those functions are made of,
about sixty of them, and has nothing but the program's own memory: it can reach no file and no
device, and stops after :data:`STEPS`.
"""

from __future__ import annotations

__all__ = ["STEPS", "Machine"]

import math
import struct
from typing import Callable, Mapping, Optional

from titan.errors import InvalidDataError, UnsupportedError

STEPS = 400_000
"""The most instructions one call may take; the longest of the game takes some 20,000."""
_ROOM = 0x20000
"""Bytes after the program, for what it works on and for the stack."""
_BACK = 0xFFFFFFF0
"""Where a call from titan returns to."""
_MASK = 0xFFFFFFFF
_EAX, _ECX, _EDX, _EBX, _ESP, _EBP, _ESI, _EDI = range(8)

Hook = Callable[["Machine"], Optional[float]]
"""Does a function's work in its place: an ``int`` it gives is the function's answer as a
whole number, a ``float`` one as a fraction."""


def _signed(value: int) -> int:
    return value - (1 << 32) if value & 0x80000000 else value


class Machine:
    """A processor of 1985 with the program in its memory. *hooks* are the functions titan does
    itself, by address."""

    def __init__(self, memory: bytes, hooks: Mapping[int, Hook]) -> None:
        self.memory = bytearray(memory) + bytes(_ROOM)
        self.free = (len(memory) + 15) & ~15
        """The first address that nothing uses yet; :meth:`room` moves it."""
        self._hooks = dict(hooks)
        self._registers = [0] * 8
        self._registers[_ESP] = len(self.memory) - 16
        self._fractions: list[float] = []
        self._rounding = 0x37F
        self._at = 0
        self._zero = self._negative = self._overflow = self._carry = False

    # -- what titan uses ------------------------------------------------------------------

    def room(self, size: int) -> int:
        """The address of *size* bytes for titan to use."""
        at = self.free
        self.free = (at + size + 15) & ~15
        return at

    def word(self, at: int) -> int:
        """The whole number at the address *at*."""
        return _signed(self._load(at))

    def put(self, at: int, value: int) -> None:
        self._store(at, value & _MASK)

    def argument(self, number: int) -> int:
        """Argument *number* of the function a hook stands for, from 0."""
        return self.word(self._registers[_ESP] + 4 + 4 * number)

    def fraction(self, number: int) -> float:
        """The same for a fraction, which has the room of two arguments."""
        at = self._registers[_ESP] + 4 + 4 * number
        return struct.unpack_from("<d", self.memory, at)[0]

    def call(self, address: int, *arguments: int) -> int:
        """Run the function at *address* to its end; what it answers."""
        stack = self._registers[_ESP]
        for value in reversed(arguments):
            self._push(value)
        self._push(_BACK)
        self._at = address
        try:
            for _ in range(STEPS):
                if self._at == _BACK:
                    self._registers[_ESP] = stack
                    return _signed(self._registers[_EAX])
                hook = self._hooks.get(self._at)
                if hook is None:
                    self._step()
                else:
                    self._answer(hook(self))
                    self._at = self._pop()
        except (struct.error, IndexError, ZeroDivisionError, OverflowError) as error:
            raise InvalidDataError(f"the program is damaged: {error}") from error
        raise InvalidDataError("the program is damaged: a part of it doesn't end")

    def _answer(self, value: Optional[float]) -> None:
        if isinstance(value, float):
            self._fractions.append(value)
        elif value is not None:
            self._registers[_EAX] = int(value) & _MASK

    # -- memory and registers ---------------------------------------------------------------

    def _load(self, at: int) -> int:
        """The number in a register, for ``~register``, or at an address."""
        if at < 0:
            return self._registers[~at]
        return struct.unpack_from("<I", self.memory, at)[0]

    def _store(self, at: int, value: int) -> None:
        if at < 0:
            self._registers[~at] = value & _MASK
        else:
            struct.pack_into("<I", self.memory, at, value & _MASK)

    def _load_byte(self, at: int) -> int:
        if at < 0:  # al, cl, dl, bl, and ah, ch, dh, bh
            return self._registers[~at & 3] >> (8 if ~at & 4 else 0) & 0xFF
        return self.memory[at]

    def _store_byte(self, at: int, value: int) -> None:
        if at < 0:
            up = 8 if ~at & 4 else 0
            kept = self._registers[~at & 3] & ~(0xFF << up)
            self._registers[~at & 3] = kept | (value & 0xFF) << up
        else:
            self.memory[at] = value & 0xFF

    def _push(self, value: int) -> None:
        self._registers[_ESP] -= 4
        self._store(self._registers[_ESP], value)

    def _pop(self) -> int:
        self._registers[_ESP] += 4
        return self._load(self._registers[_ESP] - 4)

    # -- reading instructions -----------------------------------------------------------------

    def _next_byte(self) -> int:
        self._at += 1
        return self.memory[self._at - 1]

    def _next_small(self) -> int:
        value = self._next_byte()
        return value - 256 if value > 127 else value

    def _next_word(self) -> int:
        self._at += 4
        return _signed(struct.unpack_from("<I", self.memory, self._at - 4)[0])

    def _operands(self) -> tuple[int, int]:
        """The register an instruction names (or what kind of it this is), and its other
        operand: an address, or ``~register``."""
        byte = self._next_byte()
        mode, register, other = byte >> 6, byte >> 3 & 7, byte & 7
        if mode == 3:
            return register, ~other
        registers = self._registers
        if other == 4:
            scaled = self._next_byte()
            index, base = scaled >> 3 & 7, scaled & 7
            at = self._next_word() if base == 5 and mode == 0 else registers[base]
            if index != 4:
                at += registers[index] << (scaled >> 6)
        elif other == 5 and mode == 0:
            at = self._next_word()
        else:
            at = registers[other]
        if mode == 1:
            at += self._next_small()
        elif mode == 2:
            at += self._next_word()
        return register, at & _MASK

    # -- arithmetic ---------------------------------------------------------------------------

    def _flags(self, value: int, carry: bool = False, overflow: bool = False) -> int:
        value &= _MASK
        self._zero, self._negative = value == 0, bool(value >> 31)
        self._carry, self._overflow = carry, overflow
        return value

    def _alu(self, kind: int, a: int, b: int) -> int:
        """add, or, adc, sbb, and, sub, xor, cmp: in the order the processor numbers them."""
        a, b = a & _MASK, b & _MASK
        if kind == 0:
            total = a + b
            over = bool(~(a ^ b) & (a ^ total) & 0x80000000)
            return self._flags(total, total > _MASK, over)
        if kind in (5, 7):
            total = a - b
            over = bool((a ^ b) & (a ^ total) & 0x80000000)
            return self._flags(total, a < b, over)
        if kind in (1, 4, 6):
            return self._flags(a | b if kind == 1 else a & b if kind == 4 else a ^ b)
        raise self._unknown()

    def _holds(self, condition: int) -> bool:
        """Whether *condition*, as jumps number them, is so."""
        less = self._negative != self._overflow
        found = (
            self._overflow,
            self._carry,
            self._zero,
            self._carry or self._zero,
            self._negative,
            None,  # parity, which no function of the game asks for
            less,
            less or self._zero,
        )[condition >> 1]
        if found is None:
            raise self._unknown()
        return found != bool(condition & 1)

    def _unknown(self) -> UnsupportedError:
        return UnsupportedError(
            f"the program isn't the version titan knows: it does something else at "
            f"{self._at:#x}"
        )

    # -- instructions -------------------------------------------------------------------------

    def _step(self) -> None:
        code = self._next_byte()
        registers = self._registers
        if code < 0x40 and code & 7 < 6:
            self._two_operands(code >> 3, code & 7)
        elif 0x40 <= code < 0x50:  # inc, dec; the carry stays as it was
            carry, register = self._carry, code & 7
            kind = 0 if code < 0x48 else 5
            registers[register] = self._alu(kind, registers[register], 1)
            self._carry = carry
        elif 0x50 <= code < 0x58:
            self._push(registers[code & 7])
        elif 0x58 <= code < 0x60:
            registers[code & 7] = self._pop()
        elif code in (0x68, 0x6A):
            self._push(self._next_word() if code == 0x68 else self._next_small())
        elif 0x70 <= code < 0x80:
            self._jump(self._holds(code & 15), self._next_small())
        elif code in (0x80, 0x81, 0x83):
            kind, at = self._operands()
            if code == 0x80:
                value = self._next_small()
                if kind != 7:
                    raise self._unknown()
                given = self._load_byte(at)
                self._alu(7, given - 256 if given > 127 else given, value)
            else:
                value = self._next_word() if code == 0x81 else self._next_small()
                result = self._alu(kind, self._load(at), value)
                if kind != 7:
                    self._store(at, result)
        elif code in (0x84, 0x85):  # test
            register, at = self._operands()
            if code == 0x84:
                value = self._load_byte(at) & self._load_byte(~register)
                self._flags(value)
            else:
                self._alu(4, self._load(at), registers[register])
        elif code in (0x88, 0x8A):
            register, at = self._operands()
            if code == 0x88:
                self._store_byte(at, self._load_byte(~register))
            else:
                self._store_byte(~register, self._load_byte(at))
        elif code == 0x89:
            register, at = self._operands()
            self._store(at, registers[register])
        elif code == 0x8B:
            register, at = self._operands()
            registers[register] = self._load(at)
        elif code == 0x8D:  # lea
            register, at = self._operands()
            registers[register] = at
        elif code in (0x90, 0xFC):  # nothing; strings go up, which they do anyway
            pass
        elif code == 0x99:  # cdq
            registers[_EDX] = _MASK if registers[_EAX] >> 31 else 0
        elif code == 0xA1:
            registers[_EAX] = self._load(self._next_word())
        elif code == 0xA3:
            self._store(self._next_word(), registers[_EAX])
        elif 0xB0 <= code < 0xB8:
            self._store_byte(~(code & 7), self._next_byte())
        elif 0xB8 <= code < 0xC0:
            registers[code & 7] = self._next_word() & _MASK
        elif code in (0xC1, 0xD1):
            kind, at = self._operands()
            self._shift(kind, at, self._next_byte() & 31 if code == 0xC1 else 1)
        elif code == 0xC3:
            self._at = self._pop()
        elif code == 0xC7:
            _, at = self._operands()
            self._store(at, self._next_word())
        elif code == 0xC9:  # leave
            registers[_ESP] = registers[_EBP]
            registers[_EBP] = self._pop()
        elif 0xD8 <= code < 0xE0:
            self._with_fractions(code)
        elif code == 0xE8:
            far = self._next_word()
            self._push(self._at)
            self._at = self._at + far & _MASK
        elif code in (0xE9, 0xEB):
            self._jump(True, self._next_word() if code == 0xE9 else self._next_small())
        elif code == 0xF3 and self._next_byte() == 0xA5:  # rep movsd
            self._copy(registers[_ECX])
        elif code == 0xF7:
            self._divide()
        elif code == 0xFF:
            self._with_one()
        elif code == 0x0F:
            self._longer()
        else:
            raise self._unknown()

    def _two_operands(self, kind: int, form: int) -> None:
        registers = self._registers
        if form == 5:
            value = self._alu(kind, registers[_EAX], self._next_word())
            if kind != 7:
                registers[_EAX] = value
            return
        if form == 4:
            raise self._unknown()
        register, at = self._operands()
        if form in (0, 2):  # a byte each; only "and" and "or" are made of these
            if kind not in (1, 4, 6):
                raise self._unknown()
            into, other = (at, ~register) if form == 0 else (~register, at)
            value = self._alu(kind, self._load_byte(into), self._load_byte(other))
            self._store_byte(into, value)
            return
        into, other = (at, ~register) if form == 1 else (~register, at)
        value = self._alu(kind, self._load(into), self._load(other))
        if kind != 7:
            self._store(into, value)

    def _jump(self, does: bool, far: int) -> None:
        if does:
            self._at = self._at + far & _MASK

    def _shift(self, kind: int, at: int, by: int) -> None:
        value = self._load(at)
        if kind == 4:
            value <<= by
        elif kind == 5:
            value >>= by
        elif kind == 7:
            value = _signed(value) >> by
        else:
            raise self._unknown()
        self._store(at, self._flags(value))

    def _copy(self, count: int) -> None:
        source, target = self._registers[_ESI], self._registers[_EDI]
        size = 4 * count
        if max(source, target) + size > len(self.memory):
            raise InvalidDataError("the program is damaged: it copies what isn't there")
        self.memory[target : target + size] = self.memory[source : source + size]
        self._registers[_ESI], self._registers[_EDI] = source + size, target + size
        self._registers[_ECX] = 0

    def _divide(self) -> None:
        kind, at = self._operands()
        registers = self._registers
        value = _signed(self._load(at))
        if kind == 3:
            self._store(at, self._alu(5, 0, value))
        elif kind == 7:
            whole = registers[_EDX] << 32 | registers[_EAX]
            whole -= 1 << 64 if whole >> 63 else 0
            result = abs(whole) // abs(value)
            result = result if (whole < 0) == (value < 0) else -result
            registers[_EAX] = result & _MASK
            registers[_EDX] = whole - result * value & _MASK
        else:
            raise self._unknown()

    def _with_one(self) -> None:
        kind, at = self._operands()
        value = self._load(at)
        if kind in (0, 1):
            carry = self._carry
            self._store(at, self._alu(5 if kind else 0, value, 1))
            self._carry = carry
        elif kind == 2:
            self._push(self._at)
            self._at = value
        elif kind == 4:
            self._at = value
        elif kind == 6:
            self._push(value)
        else:
            raise self._unknown()

    def _longer(self) -> None:
        code = self._next_byte()
        if 0x80 <= code < 0x90:
            self._jump(self._holds(code & 15), self._next_word())
            return
        register, at = self._operands()
        if 0x90 <= code < 0xA0:
            self._store_byte(at, self._holds(code & 15))
        elif code == 0xAF:
            product = _signed(self._registers[register]) * _signed(self._load(at))
            self._registers[register] = product & _MASK
        elif code == 0xB6:
            self._registers[register] = self._load_byte(at)
        else:
            raise self._unknown()

    def _with_fractions(self, code: int) -> None:
        """What the part of the processor for fractions does. Its numbers have a few more
        digits than Python's, which makes no difference to the game's."""
        kind, at = self._operands()
        stack = self._fractions
        if at < 0:
            if code == 0xD9 and kind == 5 and at == ~0:
                stack.append(1.0)
                return
            if code != 0xDE or kind in (2, 3):
                raise self._unknown()
            last = stack.pop()
            place = len(stack) - 1 - (~at - 1)
            stack[place] = self._combined(kind, stack[place], last)
        elif (code, kind) == (0xD9, 5):
            self._rounding = self._load(at) & 0xFFFF
        elif (code, kind) == (0xD9, 7):
            kept = self._load(at) & ~0xFFFF
            self._store(at, kept | self._rounding)
        elif (code, kind) == (0xDB, 0):
            stack.append(float(_signed(self._load(at))))
        elif (code, kind) == (0xDB, 3):
            value = stack.pop()
            cut = self._rounding >> 10 & 3 == 3
            self._store(at, math.trunc(value) if cut else round(value))
        elif (code, kind) == (0xDD, 0):
            stack.append(struct.unpack_from("<d", self.memory, at)[0])
        elif (code, kind) == (0xDD, 3):
            struct.pack_into("<d", self.memory, at, stack.pop())
        elif code == 0xDC and kind in (0, 1, 4, 6):
            value = struct.unpack_from("<d", self.memory, at)[0]
            order = {0: 0, 1: 1, 4: 5, 6: 7}[kind]
            stack[-1] = self._combined(order, stack[-1], value)
        else:
            raise self._unknown()

    @staticmethod
    def _combined(kind: int, a: float, b: float) -> float:
        """*a* with *b*, as the instructions that take both off the stack number it."""
        return {
            0: lambda: a + b,
            1: lambda: a * b,
            4: lambda: b - a,
            5: lambda: a - b,
            6: lambda: b / a,
            7: lambda: a / b,
        }[kind]()
