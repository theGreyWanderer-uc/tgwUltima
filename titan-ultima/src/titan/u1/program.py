"""What Ultima I keeps in its program ``OUT.EXE``: where the places of the world are and what
they are called, and who is in the towns and castles.

The program isn't packed. Its data start at 0xD480 of what DOS loads; the addresses here count
from there.
"""

from __future__ import annotations

__all__ = ["PLACES", "Person", "Place", "people", "places"]

import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from titan._dos_program import program_image
from titan._early_install import file_in
from titan.errors import InvalidDataError

_DATA = 0xD480
_PLACE_X, _PLACE_Y, _NAMES, _PEOPLE = 0x18C8, 0x191C, 0x307C, 0x31DC
PLACES = 84
_MAPS, _PEOPLE_EACH, _NOBODY = 10, 15, 0xFFFF
_KINDS = ((32, "town"), (40, "castle"), (48, "sign"), (PLACES, "dungeon"))


@dataclass(frozen=True)
class Place:
    """A place of the world, numbered from 1 as the game does."""

    number: int
    name: str
    x: int
    y: int

    @property
    def kind(self) -> str:
        """``"town"``, ``"castle"``, ``"sign"`` or ``"dungeon"``."""
        return next(kind for last, kind in _KINDS if self.number <= last)

    @property
    def layout(self) -> int:
        """Which map of ``TCD.BIN`` a town or castle has: two castles, then eight towns."""
        if self.kind == "castle":
            return (self.number - 1) % 2
        return (self.number - 1) % 8 + 2 if self.kind == "town" else -1


@dataclass(frozen=True)
class Person:
    """Somebody in a town or castle."""

    layout: int
    number: int
    tile: int
    x: int
    y: int
    hits: int


@lru_cache(maxsize=4)
def _image(path: Path, _changed: float) -> bytes:
    image = program_image(path.read_bytes())
    if len(image) < _DATA + _PEOPLE + 8 * _MAPS * _PEOPLE_EACH:
        raise InvalidDataError(f"{path.name} is too short to be the game's")
    return image[_DATA:]


def _data(root: Path) -> bytes:
    path = file_in(root, "OUT.EXE")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'OUT.EXE'}")
    return _image(path, path.stat().st_mtime)


def _text(data: bytes, at: int) -> str:
    end = data.find(b"\0", at)
    return data[at : end if end >= 0 else len(data)].decode("cp437")


def places(root: Path) -> list[Place]:
    """The 84 places of the world, by number."""
    data = _data(root)
    names = struct.unpack_from(f"<{PLACES + 1}H", data, _NAMES)
    return [
        Place(n + 1, _text(data, names[n + 1]), data[_PLACE_X + n], data[_PLACE_Y + n])
        for n in range(PLACES)
    ]


def people(root: Path) -> list[Person]:
    """Who is on each of the ten maps when somebody comes in."""
    data = _data(root)
    found = []
    for layout in range(_MAPS):
        for number in range(_PEOPLE_EACH):
            at = _PEOPLE + 8 * (layout * _PEOPLE_EACH + number)
            tile, x, y, hits = struct.unpack_from("<4H", data, at)
            if tile != _NOBODY:
                found.append(Person(layout, number, tile, x, y, hits))
    return found
