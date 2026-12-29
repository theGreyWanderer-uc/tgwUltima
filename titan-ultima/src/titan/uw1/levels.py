"""The levels of Ultima Underworld I (``DATA/LEV.ARK``) and what draws their maps.

Five kinds of block, one of each for all of the nine levels: the level itself, its
animations, which textures it uses, the automap and its notes. The file that comes with the
game has the first three.

A level is stored as the second game's is (:mod:`titan.uw2.level`): 64 by 64 tiles, then the
objects. The two differ in the textures. Here walls and floors are in files of their own,
``W64.TR`` and ``F32.TR``, and a level picks 48 of the walls and 10 of the floors; its
ceiling is the last of the floors. ``TERRAIN.DAT`` says things about the walls first and
about the floors from its 256th word on, and titan numbers the textures the same way: a
floor's number is :data:`FIRST_FLOOR` more than its place in ``F32.TR``.
"""

from __future__ import annotations

__all__ = [
    "ABYSS",
    "FIRST_FLOOR",
    "LEVELS",
    "UW1Levels",
    "extract_levels",
    "level_title",
    "parse_uw1_level",
    "parse_uw1_textures",
    "world_name",
]

import json
import struct
from pathlib import Path
from typing import Iterable

from PIL import Image

from titan._archive_list import files
from titan.errors import InstallNotFoundError, InvalidDataError
from titan.uw1.ark import UW1ArkArchive
from titan.uw1.palette import UW1Palette
from titan.uw1.texture import UW1TextureArchive, data_directory
from titan.uw2.instances import FIRST_GAME
from titan.uw2.level import (
    ANIMATION_OVERLAY_OFFSET,
    DOOR_TEXTURE_BASE,
    LEVEL_BLOCK_MIN_SIZE,
    parse_level,
)
from titan.uw2.map_pipeline import LevelSource, MapRenderAssets, read_render_assets

LEVELS = 9
FIRST_FLOOR = 256
"""What is added to a texture's place in ``F32.TR``, to tell it from the walls'."""

WALLS = 48
FLOORS = 10
TEXTURES_SIZE = 0x7A
"""A word for each of the level's walls and floors, then a byte for each of its 6 doors."""
LEVEL_SIZE = ANIMATION_OVERLAY_OFFSET
"""In the second game the animations follow in the same block."""
_ANIMATIONS, _TEXTURES = LEVELS, 2 * LEVELS
"""The blocks before the first level's animations, and before its textures."""

ABYSS = "The Stygian Abyss"
_VOID = "The Ethereal Void"


def level_title(level: int) -> str:
    return f"Level {level}"


def world_name(level: int) -> str:
    """The ninth level is where the game ends, not a part of the dungeon."""
    return _VOID if level == LEVELS else ABYSS


def parse_uw1_textures(block: bytes) -> dict:
    """Which textures a level uses, as :func:`titan.uw2.level.mapped_texture` reads them."""
    if len(block) < TEXTURES_SIZE:
        raise InvalidDataError(
            f"a level's textures take {TEXTURES_SIZE} bytes, not {len(block)}"
        )
    numbers = struct.unpack_from(f"<{WALLS + FLOORS}H", block)
    floors = [FIRST_FLOOR + number for number in numbers[WALLS:]]
    doors = list(block[(WALLS + FLOORS) * 2 : TEXTURES_SIZE])
    return {
        "raw_size": len(block),
        "entries": list(numbers[:WALLS]),
        "floor_entries": floors,
        "door_raw": doors,
        "door_resolved": [door + DOOR_TEXTURE_BASE for door in doors],
        "ceiling_texture_runtime": floors[-1],
    }


def parse_uw1_level(
    level: int, block: bytes, textures: bytes, animations: bytes = b""
) -> dict:
    """A level as :func:`titan.uw2.level.parse_level` gives it. Its ``slot_index`` is the
    game's own number for the level, from 1."""
    if len(block) < LEVEL_SIZE:
        raise InvalidDataError(
            f"level {level} takes {len(block)} bytes; it needs {LEVEL_SIZE}"
        )
    whole = (block[:LEVEL_SIZE] + animations).ljust(LEVEL_BLOCK_MIN_SIZE, b"\0")
    return {
        **parse_level(level, whole, parse_uw1_textures(textures)),
        "game": FIRST_GAME,
        "level_id_1based": level,
        "world_name": world_name(level),
        "level_name": level_title(level),
        "decoded_level_block_size": len(block),
    }


class UW1Levels(LevelSource):
    """The levels in an install's folder, or in its ``DATA`` folder."""

    slots = range(1, LEVELS + 1)

    def __init__(self, install: str | Path) -> None:
        self.data = data_directory(install)
        if not files(self.data, "W64.TR"):
            raise InstallNotFoundError(f"Ultima Underworld I isn't in {install}")

    def _file(self, name: str) -> Path:
        found = files(self.data, name)
        if not found:
            raise FileNotFoundError(f"File not found: {self.data / name}")
        return found[0]

    def load_levels(self, slots: Iterable[int]) -> list[dict]:
        archive = UW1ArkArchive.from_file(self._file("LEV.ARK"))
        if archive.entry_count < _TEXTURES + LEVELS:
            raise InvalidDataError(
                f"LEV.ARK has {archive.entry_count} blocks; "
                f"{LEVELS} levels need {_TEXTURES + LEVELS}"
            )
        levels = []
        for level in sorted(set(slots)):
            if level not in self.slots:
                raise ValueError(f"the levels are 1 to {LEVELS}, not {level}")
            block, textures = (
                archive.read(level - 1),
                archive.read(_TEXTURES + level - 1),
            )
            if block and textures:
                animations = archive.read(_ANIMATIONS + level - 1) or b""
                levels.append(parse_uw1_level(level, block, textures, animations))
        return levels

    def _palette(self) -> UW1Palette:
        return UW1Palette.from_file(self._file("PALS.DAT"))

    def load_terrain_images(self) -> dict[int, Image.Image]:
        palette = self._palette()
        return {
            first + texture.index: texture.to_image(palette)
            for first, name in ((0, "W64.TR"), (FIRST_FLOOR, "F32.TR"))
            for texture in UW1TextureArchive.from_file(self._file(name)).textures
        }

    def load_render_assets(self) -> MapRenderAssets:
        program = files(self.data.parent, "UW.EXE")
        return read_render_assets(
            self.data,
            program[0] if program else self.data.parent / "UW.EXE",
            self._palette(),
            self.load_terrain_images(),
        )


def extract_levels(
    source: UW1Levels, output: str | Path, levels: Iterable[int]
) -> list[Path]:
    """Write each level as ``level_001.json``, with all titan reads of it."""
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for level in source.load_levels(levels):
        path = folder / f"level_{level['slot_index']:03d}.json"
        path.write_text(json.dumps(level, indent=2), encoding="utf-8")
        written.append(path)
    return written
