"""The places of Ultima V: what ``DATA.OVL``, the program's data, says of them.

The game numbers its places from 1: 32 towns, huts, castles and keeps, then eight dungeons. The
tables here have an entry for each.
"""

from __future__ import annotations

__all__ = ["DUNGEONS", "Place", "WRITING", "read_places", "read_writing"]

import struct
from dataclasses import dataclass
from pathlib import Path

from titan._early_install import file_in
from titan.errors import InvalidDataError

_LOADED_AT = 0x10
"""How far a thing is in the file from where the program has it."""
_FLOORS, _X, _Y = 0x1E1A, 0x1E8A, 0x1EB2
_WRITING = 0x6BB0
CHUNKS = 0x3876
_LEVELS = 16
NO_DUNGEONS = 32

_TOWNS = (
    ("moonglow", "Moonglow"), ("britain", "Britain"), ("jhelom", "Jhelom"),
    ("yew", "Yew"), ("minoc", "Minoc"), ("trinsic", "Trinsic"),
    ("skara-brae", "Skara Brae"), ("new-magincia", "New Magincia"),
    ("fogsbane", "Fogsbane"), ("stormcrow", "Stormcrow"), ("greyhaven", "Greyhaven"),
    ("waveguide", "Waveguide"), ("iolo", "Iolo's Hut"), ("sutek", "Sutek's Hut"),
    ("sinvraal", "Sin'Vraal's Hut"), ("grendel", "Grendel's Hut"),
    ("lord-british", "Lord British's castle"), ("blackthorn", "Blackthorn's palace"),
    ("west-britanny", "West Britanny"), ("north-britanny", "North Britanny"),
    ("east-britanny", "East Britanny"), ("paws", "Paws"), ("cove", "Cove"),
    ("buccaneers-den", "Buccaneer's Den"), ("ararat", "Ararat"),
    ("bordermarch", "Bordermarch"), ("farthing", "Farthing"),
    ("windemere", "Windemere"), ("stonegate", "Stonegate"), ("lycaeum", "The Lycaeum"),
    ("empath-abbey", "Empath Abbey"), ("serpents-hold", "Serpent's Hold"),
)  # fmt: skip
"""Key and name of the 32 places; the file has no name for those from Sutek's hut to
Blackthorn's palace."""
DUNGEONS = {
    "deceit": "Deceit",
    "despise": "Despise",
    "destard": "Destard",
    "wrong": "Wrong",
    "covetous": "Covetous",
    "shame": "Shame",
    "hythloth": "Hythloth",
    "doom": "Doom",
}
_FILES = ("TOWNE", "DWELLING", "CASTLE", "KEEP")
_BASEMENTS = ("yew", "lord-british", "blackthorn", "serpents-hold")
_WRITING_OF = ((0, 1), (1, 1), (2, 0), (2, 1), (3, 4), (7, 3), (10, 1), (11, 0))
"""First text and how many, for each dungeon."""
WRITING = 11
_RUNES = {"[": "TH", "]": "NG", "_": "ST", "\\": "EE", "^": "EA", "@": " "}


@dataclass(frozen=True)
class Place:
    """One of the 32 places with people in them."""

    number: int
    """Counted from 1, as the game does."""
    key: str
    name: str
    x: int
    y: int
    """Where it is in Britannia."""
    file: str
    """Its files without ``.DAT``, ``.NPC`` and ``.TLK``."""
    first: int
    """The first of its floors in the file, 32x32 tiles each."""
    floors: int
    ground: int
    """Which of its floors is the ground floor: ``1`` if there is a basement."""

    @property
    def index(self) -> int:
        """Its number in the files it shares with seven others."""
        return (self.number - 1) % 8

    def floor_name(self, level: int) -> str:
        above = level - self.ground
        if above < 0:
            return "Basement"
        return f"Floor {above}" if above else "Ground floor"


def _data(root: Path) -> bytes:
    path = file_in(root, "DATA.OVL")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'DATA.OVL'}")
    return path.read_bytes()


def _bytes(data: bytes, address: int, count: int) -> bytes:
    found = data[address + _LOADED_AT : address + _LOADED_AT + count]
    if len(found) < count:
        raise InvalidDataError("DATA.OVL is too short")
    return found


def read_places(root: Path) -> list[Place]:
    data = _data(root)
    count = len(_TOWNS)
    grounds = _bytes(data, _FLOORS, count)
    xs, ys = _bytes(data, _X, count), _bytes(data, _Y, count)
    first = [
        ground - (key in _BASEMENTS) for ground, (key, _name) in zip(grounds, _TOWNS)
    ]
    places = []
    for index, (key, name) in enumerate(_TOWNS):
        end = first[index + 1] if index % 8 < 7 else _LEVELS
        places.append(
            Place(
                index + 1,
                key,
                name,
                xs[index],
                ys[index],
                _FILES[index // 8],
                first[index],
                end - first[index],
                grounds[index] - first[index],
            )
        )
    return places


def dungeon_places(root: Path) -> list[tuple[int, int]]:
    """Where the entrances of the eight dungeons are."""
    data = _data(root)
    skip, count = len(_TOWNS), len(DUNGEONS)
    xs, ys = _bytes(data, _X + skip, count), _bytes(data, _Y + skip, count)
    return list(zip(xs, ys))


def world_chunks(root: Path) -> bytes:
    """For each of the 16x16 pieces of Britannia its number in ``BRIT.DAT``, or 255."""
    return _bytes(_data(root), CHUNKS, 256)


def runes(text: str) -> str:
    """What is written in runes, which has signs for some pairs of letters."""
    for sign, letters in _RUNES.items():
        text = text.replace(sign, letters)
    return text


def read_writing(root: Path) -> list[list[str]]:
    """What is written on walls in each of the eight dungeons."""
    data = _data(root)
    at = _WRITING + _LOADED_AT
    texts = []
    for _ in range(WRITING):
        end = data.find(b"\0", at)
        if end < 0:
            raise InvalidDataError("DATA.OVL is too short")
        words = runes(data[at:end].decode("cp437")).split()
        texts.append(" ".join(words).title())
        at = end + 1 + (end + 1 - at) % 2
    return [texts[first : first + count] for first, count in _WRITING_OF]


def offsets(data: bytes, count: int, at: int = 0) -> tuple[int, ...]:
    if len(data) < at + 2 * count:
        raise InvalidDataError("a table of offsets is cut short")
    return struct.unpack_from(f"<{count}H", data, at)
