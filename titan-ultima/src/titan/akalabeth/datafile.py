"""Datafiles of the Allegro library, which Akalabeth has one of: ``AK.DAT``, with its longer
texts and two fonts.

The whole file is packed (``slh!``, LZSS with a window of 4 KB). Inside are objects: what is
known of each (its name, when it was made), four letters that say what kind it is, and its
bytes.
"""

from __future__ import annotations

__all__ = ["Datafile", "DatafileObject", "count_objects", "unpacked"]

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from titan.errors import InvalidDataError

PACKED, _OBJECTS, _PROPERTY = b"slh!", b"ALL.", b"prop"
_WINDOW, _LONGEST, _SHORTEST = 4096, 18, 3


@dataclass(frozen=True)
class DatafileObject:
    """One object of a datafile."""

    kind: str
    """``"DATA"``, ``"FONT"``, ``"info"``, ..."""
    properties: Mapping[str, str]
    data: bytes

    @property
    def name(self) -> str:
        return self.properties.get("NAME", "")


def unpacked(data: bytes, most: Optional[int] = None) -> bytes:
    """What *data* is unpacked, or the first *most* bytes of that: eight times a byte as it is
    or a piece of the last 4 KB, as the bits of the byte before them say."""
    window = bytearray(_WINDOW)
    put = _WINDOW - _LONGEST
    out = bytearray()

    def keep(value: int) -> None:
        nonlocal put
        out.append(value)
        window[put] = value
        put = (put + 1) % _WINDOW

    at = 0
    while at < len(data) and (most is None or len(out) < most):
        flags = data[at]
        at += 1
        for bit in range(8):
            if flags >> bit & 1:
                for value in data[at : at + 1]:
                    keep(value)
                at += 1
                continue
            if at + 1 >= len(data):
                break
            low, high = data[at : at + 2]
            at += 2
            start = low | (high & 0xF0) << 4
            # Byte by byte: a piece can go on into what it makes itself.
            for step in range((high & 15) + _SHORTEST):
                keep(window[(start + step) % _WINDOW])
    return bytes(out if most is None else out[:most])


def _opened(data: bytes, most: Optional[int] = None) -> bytes:
    return unpacked(data[4:], most) if data[:4] == PACKED else data


def count_objects(data: bytes) -> Optional[int]:
    """How many objects the datafile *data* says it has; ``None`` when it isn't one."""
    head = _opened(data[:64], 8)
    if len(head) < 8 or head[:4] != _OBJECTS:
        return None
    return int.from_bytes(head[4:8], "big")


class Datafile:
    """The objects of a datafile, in their order."""

    def __init__(self, data: bytes) -> None:
        count = count_objects(data)
        if count is None:
            raise InvalidDataError("not a datafile of the Allegro library")
        data = _opened(data)
        self.objects: list[DatafileObject] = []
        at, properties = 8, dict[str, str]()
        try:
            while len(self.objects) < count:
                kind = data[at : at + 4]
                if kind == _PROPERTY:
                    name, size = struct.unpack_from(">4sI", data, at + 4)
                    at += 12 + size
                    text = data[at - size : at]
                    properties[name.decode("latin-1")] = text.decode("latin-1")
                    continue
                size, whole = struct.unpack_from(">2i", data, at + 4)
                at += 12
                held = data[at : at + abs(size)]
                at += abs(size)
                if at > len(data):
                    raise InvalidDataError(
                        "the datafile ends in the middle of an object"
                    )
                self.objects.append(
                    DatafileObject(
                        kind.decode("latin-1").strip(),
                        properties,
                        unpacked(held, whole) if size < 0 else held,
                    )
                )
                properties = {}
        except struct.error as error:
            raise InvalidDataError("the datafile ends too early") from error

    @classmethod
    def from_file(cls, path: str | Path) -> Datafile:
        return cls(Path(path).read_bytes())

    def find(self, name: str) -> Optional[DatafileObject]:
        """The object called *name*, whatever its case."""
        return next(
            (one for one in self.objects if one.name.casefold() == name.casefold()),
            None,
        )
