"""Ultima Online gumps: windows, buttons and the clothes on the paper doll."""

from __future__ import annotations

__all__ = ["UOGumpDecoder", "UOGumpSource"]

import struct
import zlib
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np
from PIL import Image

from titan.errors import InvalidDataError
from titan.uo.indexed import UOIndexEntry
from titan.uo.render import MulIndexReader, color16_image
from titan.uo.uop import UOPArchive, UOPEntry

MAX_SIZE = 4096
MAX_GUMPS = 0x10000


class UOGumpDecoder:
    """Decode gumpart entries into RGBA images."""

    @staticmethod
    def decode(entry: UOIndexEntry) -> Image.Image | None:
        pixels = UOGumpDecoder.decode_pixels(
            entry.data, entry.extra >> 16, entry.extra & 0xFFFF
        )
        return None if pixels is None else color16_image(pixels)

    @staticmethod
    def decode_pixels(data: bytes, width: int, height: int) -> np.ndarray | None:
        """The 16-bit colours, 0 = transparent; ``None`` when the data doesn't fill
        *height* rows of *width* pixels. A row is pairs of a colour and how often it
        comes; first there is where each row starts, in units of a pair."""
        if not (0 < width <= MAX_SIZE and 0 < height <= MAX_SIZE):
            return None
        if len(data) < height * 4:
            return None
        pair_count = len(data) // 4
        pairs = np.frombuffer(data, "<u2", pair_count * 2).reshape(-1, 2)
        starts = np.frombuffer(data, "<u4", height).tolist()
        rows = np.zeros((height, width), np.uint16)
        for y, (start, end) in enumerate(zip(starts, [*starts[1:], pair_count])):
            row = pairs[start : min(end, start + width)]
            stops = np.cumsum(row[:, 1], dtype=np.int64)
            count = int(np.searchsorted(stops, width)) + 1
            runs = row[:count, 1]
            if count > len(row) or stops[count - 1] != width or not runs.all():
                return None
            rows[y] = np.repeat(row[:count, 0], runs)
        return rows


class UOGumpSource:
    """A client's gumps, read one at a time: there are 80 to 160 MB of them."""

    def __init__(
        self,
        numbers: Iterable[int],
        read: Callable[[int], Optional[tuple[bytes, int, int]]],
    ) -> None:
        self.numbers = tuple(numbers)
        """The gumps there are, without the ones of no width and height."""
        self._read = read

    @classmethod
    def from_uop(cls, path: str | Path) -> UOGumpSource:
        archive = UOPArchive(path)
        entries = archive.numbered("build/gumpartlegacymul", ".tga", MAX_GUMPS)

        def read(number: int) -> Optional[tuple[bytes, int, int]]:
            data = archive.read_entry(entries[number])
            if len(data) < 8:
                return None
            width, height = struct.unpack_from("<II", data)
            return data[8:], width, height

        def is_empty(entry: UOPEntry) -> bool:
            try:
                return archive.read_entry(entry)[:8] == bytes(8)
            except (zlib.error, InvalidDataError):
                return False

        # A gump that is left out has an entry all the same, of the least size there is.
        least = min(
            (entry.decompressed_length for entry in entries.values()), default=0
        )
        numbers = [
            number
            for number, entry in entries.items()
            if entry.decompressed_length > least or not is_empty(entry)
        ]
        return cls(numbers, read)

    @classmethod
    def from_mul(cls, mul: str | Path, index: str | Path) -> UOGumpSource:
        reader = MulIndexReader(Path(mul), Path(index))

        def read(number: int) -> Optional[tuple[bytes, int, int]]:
            data, extra = reader(number), reader.extra(number)
            return None if data is None else (data, extra >> 16, extra & 0xFFFF)

        return cls((n for n in range(len(reader)) if reader.extra(n)), read)

    def get(self, number: int) -> np.ndarray | None:
        """The gump's 16-bit colours, 0 = transparent; ``None`` when it's damaged."""
        found = self._read(number)
        return None if found is None else UOGumpDecoder.decode_pixels(*found)
