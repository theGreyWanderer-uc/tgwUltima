"""Films of DeluxePaint Animation (``.ANM``), which both Ultima Underworld games use for
their cutscenes.

After a header of 128 bytes come 128 about moving colours, 256 colours (blue, green, red and
an unused byte) and a table of 256 pages: the first record, how many there are and their
size. Every page has 64 KiB of the file: its own line of the table again, two empty bytes, the
length of each record, then the records. A record is a picture: the pixels that differ
from the one before it.
"""

from __future__ import annotations

__all__ = ["read_film"]

import struct
from typing import Optional

import numpy as np

from titan._film import Film
from titan.errors import InvalidDataError

_COLORS, _PAGES, _DATA, _PAGE_SIZE = 256, 1280, 2816, 0x10000


def _changed(data: bytes, before: Optional[np.ndarray], size: int) -> np.ndarray:
    """The pixels after a record's changes: runs of pixels to copy, to fill and to leave."""
    pixels = np.zeros(size, np.uint8) if before is None else before.reshape(-1).copy()
    at = here = 0
    while at < len(data):
        operation = data[at]
        at += 1
        copied = filled = left = 0
        if operation == 0:
            filled = data[at]
            at += 1
        elif operation < 0x80:
            copied = operation
        elif operation > 0x80:
            left = operation & 0x7F
        else:
            (operation,) = struct.unpack_from("<H", data, at)
            at += 2
            if operation == 0:
                break
            if operation < 0x8000:
                left = operation
            elif operation < 0xC000:
                copied = operation & 0x3FFF
            else:
                filled = operation & 0x3FFF
        if here + copied + filled > size:
            raise InvalidDataError("a film's picture has too many pixels")
        if copied:
            pixels[here : here + copied] = np.frombuffer(data, np.uint8, copied, at)
            at += copied
        elif filled:
            pixels[here : here + filled] = data[at]
            at += 1
        here += copied + filled + left
    return pixels


def read_film(data: bytes) -> tuple[Film, int]:
    """The film in *data*, and how many pictures it shows in a second."""
    if len(data) < _DATA or data[:4] != b"LPF " or data[16:20] != b"ANIM":
        raise InvalidDataError("not a film of DeluxePaint Animation")
    (pages,) = struct.unpack_from("<H", data, 6)
    width, height = struct.unpack_from("<2H", data, 20)
    count, speed = struct.unpack_from("<IH", data, 64)
    records: dict[int, bytes] = {}
    for page in range(pages):
        first, held, _size = struct.unpack_from("<3H", data, _PAGES + 6 * page)
        held &= 0x3FFF  # the rest says whether one goes on in the next page
        start = _DATA + page * _PAGE_SIZE
        lengths = struct.unpack_from(f"<{held}H", data, start + 8)
        at = start + 8 + 2 * held
        for number, length in enumerate(lengths, first):
            records[number] = data[at : at + length]
            at += length
    # In a film that goes round, the last record only leads back to the first picture.
    count = min(count, len(records)) - bool(data[26] and data[27])
    colors = np.frombuffer(data, np.uint8, 1024, _COLORS).reshape(256, 4)
    palette = colors[:, 2::-1].tobytes()

    def change(number: int, before: Optional[np.ndarray]) -> np.ndarray:
        record = records[number]
        if len(record) < 4:
            packed = b""
        else:
            more = struct.unpack_from("<H", record, 2)[0] if record[1] else 0
            packed = record[4 + more + more % 2 :]
        return _changed(packed, before, width * height).reshape(height, width)

    return Film(count, change, lambda _number: palette), max(1, speed)
