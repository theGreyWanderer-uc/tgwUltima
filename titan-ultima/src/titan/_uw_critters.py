"""The pictures of the creatures in both Ultima Underworld games, from the folder ``CRIT``.

A creature is drawn as eight pictures from as many sides, and those for each of its moves.
The first game has two pages of them for each creature (``CRnnPAGE.N00`` for what is only
seen from the front, ``.N01`` for the rest), each with its own lists of frames; the second has
up to eight files with frames (``CRnn.pp``), and all lists in ``CR.AN``. Kinds that look the
same but for their colours share these files. The numbers in the files' names are octal.
"""

from __future__ import annotations

__all__ = ["SIDES", "Critter", "read_uw1_critters", "read_uw2_critters"]

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Mapping, Sequence

import numpy as np
from PIL import Image

from titan._archive_list import files
from titan.errors import InvalidDataError
from titan.pictures import Frame
from titan.protocols import Palette
from titan.uw2.gr import decode_rle

SIDES = (
    "back",
    "back right",
    "right",
    "front right",
    "front",
    "front left",
    "left",
    "back left",
)
"""The sides of a creature, in the files' order."""
FIRST_CREATURE = 64
"""What the first kind of creature is as an object."""
_CREATURES = 64
_COLORS = 32
_NONE = 0xFF

_FRONT_MOVES = {
    0x00: "be ready to fight",
    0x01: "bash",
    0x02: "slash",
    0x03: "thrust",
    0x05: "use the other weapon",
    0x07: "come closer in a fight",
    0x0C: "die",
    0x0D: "attack from afar",
}
"""The first game's moves that are only seen from the front."""
_TURNED_MOVES = {0x20: "stand", 0x80: "walk"}
"""Those with a list for each side; what a creature of the last level has besides has no name."""
_MOVES = ("stand", "walk", "be ready to fight", *("attack",) * 4, "die")
"""The second game's."""

Frames = tuple[int, ...]


@dataclass
class Critter:
    """One kind of creature."""

    palette: tuple[int, ...]
    """The colour of each value in its pictures; the first one is transparent."""
    records: Mapping[int, bytes]
    """Its frames as the files have them."""
    moves: dict[int, tuple[str, dict[str, Frames]]] = field(default_factory=dict)
    """The game's number of a move -> its name and its frames by the side; ``""`` when they
    are the same from each."""

    def add(self, number: int, name: str, sides: Mapping[str, Frames]) -> None:
        found = {side: frames for side, frames in sides.items() if frames}
        if not found or any(found == other for _name, other in self.moves.values()):
            return
        if len(set(found.values())) == 1:
            found = {"": next(iter(found.values()))}
        self.moves[number] = name, found

    def frame(self, number: int, palette: Palette) -> Frame:
        record = self.records[number]
        width, height, x, y, kind = record[:5]
        if kind not in (6, 8):
            raise InvalidDataError(
                f"frame {number} is packed in an unknown way, {kind}"
            )
        words = int.from_bytes(record[5:7], "little")
        count = width * height
        data = decode_rle(record[7:], kind, words, count, self.palette)
        # What the last run leaves out is transparent.
        pixels = np.frombuffer(data[:count].ljust(count, b"\0"), np.uint8)
        pixels = pixels.reshape(height, width)
        image = Image.fromarray(pixels)
        image.putpalette(palette.to_flat_rgb())
        image = image.convert("RGBA")
        image.putalpha(Image.fromarray(np.where(pixels, 255, 0).astype(np.uint8)))
        return Frame(image, (x, y))


def _record(data: bytes, offset: int) -> bytes:
    """The frame at *offset*: width, height, its anchor, how it's packed, and the words."""
    words = int.from_bytes(data[offset + 5 : offset + 7], "little")
    return data[offset : offset + 7 + (5 * words + 7) // 8]


def _frames(listed: bytes) -> Frames:
    return tuple(frame for frame in listed if frame != _NONE)


def _kinds(table: bytes) -> Iterator[tuple[int, int, int]]:
    """Kind of creature, its files and which of their palettes it has."""
    for number in range(min(_CREATURES, len(table) // 2)):
        creature, palette = table[2 * number : 2 * number + 2]
        if creature != _NONE:
            yield FIRST_CREATURE + number, creature, palette


@dataclass
class _Page:
    """One ``CRnnPAGE.Npp``: lists of frames, colours and frames."""

    slots: dict[int, Frames]
    palettes: list[bytes]
    records: list[bytes]

    @classmethod
    def parse(cls, data: bytes) -> _Page:
        base, count = data[:2]
        at = 2 + count
        lists = [
            _frames(data[at + 1 + 8 * n : at + 9 + 8 * n]) for n in range(data[at])
        ]
        slots = {
            base + slot: lists[number]
            for slot, number in enumerate(data[2:at])
            if number != _NONE
        }
        at += 1 + 8 * data[at]
        palettes = [
            data[at + 1 + _COLORS * n : at + 1 + _COLORS * (n + 1)]
            for n in range(data[at])
        ]
        at += 1 + _COLORS * data[at]
        offsets = struct.unpack_from(f"<{data[at]}H", data, at + 2)
        return cls(slots, palettes, [_record(data, offset) for offset in offsets])


def read_uw1_critters(folder: Path) -> dict[int, Critter]:
    """The first game's creatures, by their numbers as objects."""
    names = 32 * 8  # what the files hold, in eight bytes each
    table = files(folder, "ASSOC.ANM")[0].read_bytes()[names:]
    pages: dict[int, list[_Page]] = {}
    found = {}
    for kind, creature, palette in _kinds(table):
        if creature not in pages:
            paths = files(folder, f"CR{creature:02o}PAGE.N0[01]")
            pages[creature] = [_Page.parse(path.read_bytes()) for path in paths]
        records: dict[int, bytes] = {}
        slots: dict[int, Frames] = {}
        colors = b""
        for page in pages[creature]:
            first = len(records)
            slots |= {
                slot: tuple(first + frame for frame in frames)
                for slot, frames in page.slots.items()
            }
            records |= {first + n: record for n, record in enumerate(page.records)}
            colors = page.palettes[palette]
        critter = Critter(tuple(colors), records)
        turned = sorted({slot & ~7 for slot in slots if slot >= min(_TURNED_MOVES)})
        named = [slot for slot in _TURNED_MOVES if slot in turned]
        for slot in (*named, *(slot for slot in turned if slot not in named)):
            sides = {side: slots.get(slot + n, ()) for n, side in enumerate(SIDES)}
            critter.add(slot, _TURNED_MOVES.get(slot, "other"), sides)
        for slot, name in _FRONT_MOVES.items():
            critter.add(slot, name, {"": slots.get(slot, ())})
        found[kind] = critter
    return found


def read_uw2_critters(folder: Path) -> dict[int, Critter]:
    """The second game's creatures, by their numbers as objects."""
    table, lists = (files(folder, name)[0].read_bytes() for name in ("AS.AN", "CR.AN"))
    shared: dict[int, tuple[bytes, dict[int, bytes]]] = {}
    found = {}
    for kind, creature, palette in _kinds(table):
        if creature not in shared:
            shared[creature] = _read_frames(files(folder, f"CR{creature:02o}.[0-7]*"))
        colors, records = shared[creature]
        colors = colors[_COLORS * palette : _COLORS * (palette + 1)]
        critter = Critter(tuple(colors), records)
        for move, name in enumerate(_MOVES):
            sides = {}
            for n, side in enumerate(SIDES):
                at = 512 * creature + 64 * move + 8 * n
                listed = lists[at : at + 8]
                sides[side] = _frames(listed[: min(7, listed[7])])
            critter.add(move, name, sides)
        found[kind] = critter
    return found


def _read_frames(paths: Sequence[Path]) -> tuple[bytes, dict[int, bytes]]:
    """The four palettes and the frames in a creature's files. Each file has the palettes, and
    places in its table for all frames; the others' are 0."""
    header, table = 4 * _COLORS, 256
    palettes = b""
    records: dict[int, bytes] = {}
    for path in paths:
        data = path.read_bytes()
        palettes = palettes or data[:header]
        offsets = struct.unpack_from(f"<{table}H", data, header)
        records |= {n: _record(data, at) for n, at in enumerate(offsets) if at}
    return palettes, records
