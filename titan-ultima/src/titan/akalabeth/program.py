"""Akalabeth's program, ``AK.EXE``: what is in it, and where.

The version for DOS is a 32-bit program made with DJGPP. It is wrapped with WDOSX, which packs
it in pieces of 4096 bytes, and still has the names of its functions. The game keeps next to
nothing in files of its own: its texts are in here, the letters it writes with, and its
pictures, which are drawn line by line (:mod:`titan.akalabeth.drawings`).
"""

from __future__ import annotations

__all__ = ["Program", "read_program", "unpack_program", "unpacked"]

import struct
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Iterator, Mapping

from titan._early_install import file_in
from titan.errors import InvalidDataError, UnsupportedError

_CHUNK = 4096
_ENTRY = b"WFSE"
_MAIN = b"WdosxMain"
_LARGEST = 4 << 20
"""More than any version of the program unpacks to."""
_LONG_MATCH = 0x781
"""From this far back on, a repeat is one byte longer than it says."""
_I386 = 0x14C
_SYMBOL, _SECTION = 18, 40


def unpacked(data: bytes, size: int, at: int = 0) -> tuple[bytes, int]:
    """*size* bytes of what WDOSX packed from *at* on, and where the packed bytes end.

    Single bits say what comes next: 0 a byte as it is, 1 a repeat of what was there before,
    with its length and how far back in a code of as many bits as the number needs.
    """
    out = bytearray(data[at : at + 1])
    at += 1
    bits = 0x80

    def bit() -> int:
        nonlocal bits, at
        bits <<= 1
        if not bits & 0xFF:
            bits = data[at] << 1 | 1
            at += 1
        found = bits >> 8 & 1
        bits &= 0xFF
        return found

    def number() -> int:
        value = 1
        while True:
            value = value << 1 | bit()
            if not bit():
                return value

    back, after_byte = 0, True
    try:
        while len(out) < size:
            if not bit():
                out.append(data[at])
                at += 1
                after_byte = True
                continue
            length = number()
            far = number() - 2 - after_byte
            after_byte = False
            if far >= 0:
                for _ in range(6):
                    far = far << 1 | bit()
                back = far + 1
                length += back >= _LONG_MATCH
            if not 0 < back <= len(out) or length > size - len(out):
                raise InvalidDataError("the program is damaged: a repeat of nothing")
            for _ in range(length):
                out.append(out[-back])
    except IndexError:
        raise InvalidDataError("the program is damaged: it ends too early") from None
    return bytes(out), at


def unpack_program(data: bytes) -> bytes:
    """The 32-bit program in ``AK.EXE``, as its makers' linker wrote it."""
    if data[:2] != b"MZ":
        raise InvalidDataError("not a program for DOS")
    at = data.find(_ENTRY)
    while at >= 0:
        if data[at + 16 : at + 16 + len(_MAIN)] == _MAIN and at + 32 <= len(data):
            break
        at = data.find(_ENTRY, at + 1)
    else:
        raise UnsupportedError(
            "the program isn't packed with WDOSX, as the version for DOS that titan knows is"
        )
    whole, size = struct.unpack_from("<2I", data, at + 4)
    count = -(-size // _CHUNK)
    table = at + 32
    start = table + 4 * count
    if not size or size > _LARGEST or start > len(data) or at + whole > len(data):
        raise InvalidDataError("the program is damaged: it has no room for its pieces")
    starts = [start + found for found in struct.unpack_from(f"<{count}I", data, table)]
    out = bytearray()
    for first, after in zip(starts, (*starts[1:], at + whole)):
        wanted = min(_CHUNK, size - len(out))
        if after - first == wanted:  # packing didn't make it smaller
            out += data[first:after]
            continue
        piece, end = unpacked(data, wanted, first)
        if end != after:
            raise InvalidDataError(
                "the program is damaged: a piece has the wrong length"
            )
        out += piece
    return bytes(out)


@dataclass(frozen=True)
class Program:
    """The unpacked program in memory."""

    memory: bytes = field(repr=False)
    """Everything at its address, from 0 on, up to the end of its data."""
    code: range
    """The addresses of its functions, and of the texts between them."""
    names: Mapping[str, int] = field(repr=False)
    """The address of each function and variable, by the name the compiler gave it."""
    texts: tuple[int, ...] = field(repr=False)
    """Where the constants are that the compiler put between the functions, in order."""

    def find(self, name: str) -> int:
        """The address of *name*. A method's has its class and arguments after it, so that is
        ``"drawworld__7akworld"`` here; the underscore in front is left out too."""
        for known in (name, f"_{name}"):
            if known in self.names:
                return self.names[known]
        found = [at for known, at in self.names.items() if known.startswith(f"_{name}")]
        if len(found) != 1:
            raise UnsupportedError(f"the program has no function {name}")
        return found[0]

    def text(self, at: int) -> str:
        """The text at the address *at*."""
        end = self.memory.find(b"\0", at)
        return self.memory[at : end if end >= 0 else None].decode("cp437")

    def function(self, name: str) -> range:
        """The addresses of the code of the function *name*: up to the next one, or to the
        constants of that, which the compiler put in front of it."""
        at = self.find(name)
        return range(at, self._after(at))

    def texts_used(self, name: str) -> Iterator[str]:
        """What the function *name* writes, in the order of its code, each text once. Lists of
        texts are followed."""
        seen = set()
        for at in self._constants(self.function(name)):
            for text_at in self._listed(at) or (at,):
                if text_at not in seen:
                    seen.add(text_at)
                    text = self.text(text_at)
                    if text.strip() and text.isprintable() and text.isascii():
                        yield text

    def lists_used(self, name: str) -> list[list[str]]:
        """The lists of texts that the function *name* uses, each whole, with its blank
        lines."""
        places = dict.fromkeys(self._constants(self.function(name)))
        found = (self._listed(at) for at in places)
        return [[self.text(at) for at in listed] for listed in found if listed]

    def _after(self, at: int) -> int:
        """Where what is at *at* ends: where the next function or constant starts."""
        places = self._starts
        place = bisect_right(places, at)
        return places[place] if place < len(places) else self.code.stop

    @cached_property
    def _starts(self) -> list[int]:
        return sorted({*self.names.values(), *self.texts})

    def _constants(self, body: range) -> Iterator[int]:
        """The constants that the code in *body* has the addresses of."""
        known = set(self.texts)
        for at in range(body.start, body.stop - 3):
            (value,) = struct.unpack_from("<I", self.memory, at)
            if value in known:
                yield value

    def _listed(self, at: int) -> list[int]:
        """The texts of the list at *at*; none when that isn't a list of addresses."""
        known = set(self.texts)
        found = []
        for place in range(at, self._after(at) - 3, 4):
            (value,) = struct.unpack_from("<I", self.memory, place)
            if value not in known:
                break
            found.append(value)
        return found


def _loaded(image: bytes) -> Program:
    """The program of a COFF file: its sections at their addresses, and its symbols."""
    if len(image) < 20:
        raise InvalidDataError("the program is damaged: it is too short")
    machine, sections, _, symbols_at, count, optional, _ = struct.unpack_from(
        "<2H3I2H", image
    )
    strings = symbols_at + count * _SYMBOL
    if machine != _I386 or not sections or strings > len(image):
        raise InvalidDataError("the program is damaged: it isn't one for DJGPP")
    memory, code, first_data = bytearray(), range(0), 0
    for number in range(sections):
        at = 20 + optional + number * _SECTION
        name = image[at : at + 8].rstrip(b"\0")
        address, size, where = struct.unpack_from("<3I", image, at + 12)
        end = address + size
        if end > _LARGEST or (where and where + size > len(image)):
            raise InvalidDataError("the program is damaged: a part of it is missing")
        memory.extend(bytes(max(0, end - len(memory))))
        if where:
            memory[address:end] = image[where : where + size]
        if name == b".text":
            code, first_data = range(address, end), number + 1
    names: dict[str, int] = {}
    texts = set()
    number = 0
    while number < count:
        at = symbols_at + number * _SYMBOL
        value, section, _, kind, more = struct.unpack_from("<IhH2B", image, at + 8)
        number += 1 + more
        if section < 1:
            continue
        if image[at : at + 4] == bytes(4):
            start = strings + struct.unpack_from("<I", image, at + 4)[0]
            label = image[start : image.find(b"\0", start)]
        else:
            label = image[at : at + 8].rstrip(b"\0")
        if section == first_data and label.startswith(b"LC"):
            texts.add(value)
        elif kind in (2, 3) and not label.startswith(b"."):
            names.setdefault(label.decode("latin-1"), value)
    return Program(bytes(memory), code, names, tuple(sorted(texts)))


@lru_cache(maxsize=2)
def _read(path: Path, _changed: float) -> Program:
    return _loaded(unpack_program(path.read_bytes()))


def read_program(root: Path) -> Program:
    """The program of the game in the folder *root*."""
    path = file_in(root, "AK.EXE")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'AK.EXE'}")
    return _read(path, path.stat().st_mtime)
