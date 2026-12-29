"""How Ultima IV packs its pictures.

Each is a whole screen of 320x200 pixels. ``AVATAR.EXE``, the game, stores its own in runs: the
byte 2, a count and a value, or a byte that stands for itself. For CGA the same pictures are as
PCPaint wrote them (``.PIC``). ``TITLE.EXE``, the introduction, packs both sorts with LZW: codes
of 12 bits whose numbers come from a hash of what they stand for, so a program that unpacks has
to work them out in the same way.

Nothing in a file says which of the two it is; a picture that is a whole screen after one of
them is.
"""

from __future__ import annotations

__all__ = ["read_screen", "unpack_codes", "unpack_pcpaint", "unpack_runs"]

import struct
from pathlib import Path

import numpy as np

from titan._dos_pixels import (
    CGA,
    EGA,
    SCREEN,
    cga_screen,
    packed2,
    packed4,
    painted,
    rows_of,
)
from titan.errors import InvalidDataError
from titan.pictures import ColorTable

_RUN = 2
_EGA_SIZE, _CGA_SIZE = SCREEN[0] * SCREEN[1] // 2, 16384
_PCPAINT = 0x1234
_BSAVE = 7
"""How long the header is that BASIC puts before a saved piece of memory."""
_BITS, _FULL, _STEP = 12, 0xCCC, 0x1FD
_CODES = 1 << _BITS


def unpack_runs(data: bytes, size: int) -> bytes:
    """*data* without its runs, up to *size* bytes."""
    out, at = bytearray(), 0
    while at < len(data) and len(out) < size:
        if data[at] == _RUN and at + 2 < len(data):
            out += bytes([data[at + 2]]) * (data[at + 1] or 256)
            at += 3
        else:
            out.append(data[at])
            at += 1
    return bytes(out)


def _second(byte: int, before: int) -> int:
    """Where a string goes when its first place is taken: the middle of a square."""
    number = ((byte << 1) + before) | 0x800
    square = number * number
    carry = int(square > 0xFFFF)
    for _ in range(2):
        square = square << 1 | carry
        carry, square = square >> 32 & 1, square & 0xFFFFFFFF
    return square >> 8 & (_CODES - 1)


def unpack_codes(data: bytes, size: int) -> bytes:
    """*data* packed with the LZW of ``TITLE.EXE``, up to *size* bytes."""
    codes = [
        (data[at] << 8 | data[at + 1]) >> 4
        if half == 0
        else (data[at] & 15) << 8 | data[at + 1]
        for at, half in (
            (number * _BITS // 8, number % 2)
            for number in range(len(data) * 8 // _BITS)
        )
        if at + 1 < len(data)
    ]
    if not codes:
        return b""
    known: dict[int, tuple[int, int]] = {}

    def text(code: int) -> bytes:
        found = bytearray()
        while code > 0xFF:
            if code not in known or len(found) > _CODES:
                raise InvalidDataError("a packed picture is damaged")
            byte, code = known[code]
            found.append(byte)
        found.append(code)
        found.reverse()
        return bytes(found)

    def place(byte: int, before: int) -> int:
        def free(number: int) -> bool:
            return number > 0xFF and known.get(number, (byte, before)) == (byte, before)

        number = (byte << 4 ^ before) & (_CODES - 1)
        if not free(number):
            number = _second(byte, before)
            while not free(number):
                number = (number + _STEP) & (_CODES - 1)
        return number

    reader = iter(codes)
    before = next(reader)
    out = bytearray([before & 0xFF])
    before &= 0xFF
    for code in reader:
        if len(out) >= size:
            break
        if code > 0xFF and code not in known:
            string = text(before)
            string += string[:1]
        else:
            string = text(code)
        out += string
        known[place(string[0], before)] = (string[0], before)
        if len(known) > _FULL:
            known.clear()
            code = next(reader, 0) & 0xFF
            out.append(code)
        before = code
    return bytes(out)


def unpack_pcpaint(data: bytes) -> np.ndarray:
    """The colour numbers of a CGA picture as PCPaint wrote it, line by line."""
    if len(data) < 17 or struct.unpack_from("<H", data)[0] != _PCPAINT:
        raise InvalidDataError("this is no picture of PCPaint's")
    width, height = struct.unpack_from("<2H", data, 2)
    more = struct.unpack_from("<H", data, 15)[0]
    at = 19 + more
    if not 0 < width <= 640 or not 0 < height <= 400:
        raise InvalidDataError(f"a picture can't be {width}x{height}")
    line = (width + 3) // 4
    out = bytearray()
    blocks = struct.unpack_from("<H", data, 17 + more)[0] if len(data) >= at else 0
    for _ in range(blocks):
        if at + 5 > len(data):
            raise InvalidDataError("a picture of PCPaint's ends too soon")
        packed, plain, marker = struct.unpack_from("<2HB", data, at)
        end, at = at + packed, at + 5
        start = len(out)
        while at < min(end, len(data)):
            if data[at] != marker:
                out.append(data[at])
                at += 1
            elif at + 2 < len(data) and data[at + 1]:
                out += bytes([data[at + 2]]) * data[at + 1]
                at += 3
            elif at + 4 < len(data):
                count = struct.unpack_from("<H", data, at + 2)[0]
                out += bytes([data[at + 4]]) * count
                at += 5
            else:
                raise InvalidDataError("a picture of PCPaint's ends too soon")
        if len(out) - start != plain:
            raise InvalidDataError("a picture of PCPaint's is damaged")
        at = end
    return packed2(rows_of(bytes(out), line, height)[::-1])


def read_screen(path: Path) -> np.ndarray:
    """The colour numbers of a picture: 16 colours for ``.EGA``, four for ``.PIC``."""
    data = path.read_bytes()
    if path.suffix.upper() == ".PIC":
        if data[:2] == struct.pack("<H", _PCPAINT):
            return unpack_pcpaint(data)
        screen = unpack_codes(data, _BSAVE + _CGA_SIZE)
        return cga_screen(screen[_BSAVE:])
    line = SCREEN[0] // 2
    for unpack in (unpack_runs, unpack_codes):
        screen = unpack(data, _EGA_SIZE + 1)
        if len(screen) == _EGA_SIZE:
            return packed4(rows_of(screen, line, SCREEN[1]))
    raise InvalidDataError(f"{path.name} isn't a whole screen")


def screen_colors(path: Path) -> ColorTable:
    """The colours a picture is for."""
    return ColorTable(CGA if path.suffix.upper() == ".PIC" else EGA)


def screen_image(path: Path):
    """The picture in *path*, in the colours it is for."""
    return painted(read_screen(path), screen_colors(path))
