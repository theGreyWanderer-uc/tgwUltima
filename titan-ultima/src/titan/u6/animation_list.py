"""What moves in an Ultima VI install (``titan._meta.list_animations`` provider).

The files say which tiles are pictures of the same thing at other times (``ANIMDATA``) and
which colours move. How a creature walks is in the program: its object has a few frames for
each side, north first and on clockwise, and a large creature is several objects next to each
other. Martian Dreams and Savage Empire work the same way and use :func:`engine_animations` too.

The game doesn't keep time: it goes on with every turn of its loop. A twentieth of a second
for one is what Nuvie takes.
"""

from __future__ import annotations

__all__ = [
    "CREATURES",
    "PEOPLE",
    "WALK",
    "Gait",
    "Part",
    "engine_animations",
    "list_animations",
]

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Collection, Iterator, Mapping, NamedTuple, Sequence

import numpy as np

from titan._animation_list import animation_set
from titan._archive_list import files, install_of
from titan._meta import AnimationSetInfo, Flavor
from titan.animations import Animation, AnimationSet, Figure, Move
from titan.pictures import Frame
from titan.u6.game_profile import U6_PROFILE, U6GameProfile
from titan.u6.look import U6ObjectNames
from titan.u6.object import read_basetile
from titan.u6.palette import MOVING_COLORS, U6Palette
from titan.u6.picture_list import GROUND_TILES, Cell, object_frames, tile_frame
from titan.u6.tile import U6AnimData, U6AnimEntry, U6Tiles
from titan.u6.tileflag import U6TileFlags

_TICK = 50
_STEP = 200
"""How long a creature's picture stays."""
_POSE = 1000
_COLOR_TICKS = 8
"""After how many turns the moving colours are where they began."""
_FACINGS = {"south": 2, "west": 3, "north": 0, "east": 1}
_AHEAD = ((0, -1), (1, 0), (0, 1), (-1, 0))
"""Where the next square is, by the side a creature looks to: north, east, south, west."""


class Part(NamedTuple):
    """One of the objects a creature is made of."""

    frame: int = 0
    """Which of the object's frames its own begin with."""
    ahead: int = 0
    """How many squares it is ahead of the creature's place."""
    right: int = 0
    object: int = 0
    """Its object when that isn't the creature's."""
    along: int = 0
    """How many squares further south it is, or further east if the creature looks east or west:
    for a half whose place is the same whichever end the head is at."""
    still: bool = False
    """Whether it always has the same frame."""


@dataclass(frozen=True)
class Gait:
    """One move of a creature."""

    name: str
    frames: tuple[int, ...]
    stride: int = 0
    """How many frames there are for each side; 0 when it looks the same from each."""
    parts: tuple[Part, ...] = (Part(),)


WALK = (Gait("walk", (0, 1), 2),)
"""Two frames for each side."""
_THREE = (Gait("walk", (0, 1, 2, 1), 3),)
PEOPLE = (Gait("walk", (0, 1, 2, 1), 4), Gait("sit", (3,), 4))
_STAND = (Gait("stand", (0,), 1),)
_MOVE = (Gait("move", (0, 1, 2, 3)),)
_DRAGON = tuple(
    Part(8 * n, ahead, right)
    for n, (ahead, right) in enumerate(((0, 0), (1, 0), (-1, 0), (0, -1), (0, 1)))
)
_AROUND = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
_HYDRA, _HYDRA_ARMS = 374, 425
_RIDDEN, _HORSE = 431, 430


def _long(back: int = 0) -> tuple[Gait, ...]:
    """A creature two squares long; *back* is the object with its other half."""
    return (Gait("walk", (0, 1), 2, (Part(), Part(8, ahead=-1, object=back))),)


CREATURES: dict[int, tuple[Gait, ...]] = {
    **dict.fromkeys(
        (342, 346, 348, 349, 350, 351, 358, 361, 367, 368, 369, 370, 371, 372, 424),
        WALK,
    ),
    **dict.fromkeys(
        (343, 344, 345, 347, 352, 353, 355, 356, 357, 359, 360, 364, 373), _MOVE
    ),
    **dict.fromkeys((354, 388), _STAND),
    **dict.fromkeys((362, 363), _THREE),
    **dict.fromkeys((*range(376, 388), 409, 410), PEOPLE),
    365: (Gait("move", (0, 1)),),
    _HYDRA: (
        Gait(
            "move",
            (0, 1, 2, 3),
            0,
            (
                Part(),
                *(
                    Part(4 * n, -y, x, _HYDRA_ARMS)  # north is ahead
                    for n, (x, y) in enumerate(_AROUND)
                ),
            ),
        ),
    ),
    392: (Gait("play", (0, 1), 2),),
    411: (Gait("fly", (0, 1), 2, _DRAGON),),
    **dict.fromkeys((426, 427, 428, 429, _HORSE), _long()),
    _RIDDEN: _long(_HORSE),
}
"""Object number -> how it moves."""


class _Engine:
    """What the files of a game with this engine say about its pictures."""

    def __init__(
        self,
        folder: Path,
        look: U6ObjectNames,
        colors: Callable[[int], U6Palette],
        profile: U6GameProfile,
        still: Collection[int],
    ) -> None:
        self.tiles = U6Tiles.from_directory(folder, profile=profile)
        self.basetile = read_basetile(folder / "BASETILE")
        flags = U6TileFlags.from_file(folder / "TILEFLAG")
        self.frames = object_frames(self.basetile, flags)
        self._look = look
        self._colors = colors
        self._changes = {
            entry.placeholder_tile: entry
            for path in files(folder, "ANIMDATA")
            for entry in U6AnimData.from_file(path).entries
            if entry.and_mask and entry.placeholder_tile not in still
        }

    def name(self, tile: int) -> str:
        entry = self._look.get_entry(tile)
        return entry.singular() if entry else ""

    def _tiles_of(self, tile: int) -> Iterator[int]:
        """The tiles that *tile* stands for."""
        entry = self._changes.get(tile)
        if entry is None:
            yield tile
            return
        for frame in range((entry.and_mask >> entry.shift) + 1):
            yield entry.first_frame_tile + frame

    def ticks(self, cells: Sequence[Cell]) -> tuple[int, int, bool]:
        """After how many ticks *cells* look as they did, how many each picture stays, and
        whether it's their colours that move; 0 ticks when they always look the same."""
        entries: list[U6AnimEntry] = []
        glows = False
        for _x, _y, tile in cells:
            entries += filter(None, [self._changes.get(tile)])
            for shown in self._tiles_of(tile):
                glows |= _glows(self.tiles.to_array(shown))
        if not (entries or glows):
            return 0, 0, False
        period = max(1 << entry.and_mask.bit_length() for entry in entries or [_NEVER])
        stays = min(1 << entry.shift for entry in entries or [_NEVER])
        if glows:
            return max(period, _COLOR_TICKS), 1, True
        return period, stays, False

    def frame(self, cells: Sequence[Cell], tick: int = 0) -> Frame:
        now = [
            (x, y, entry.resolve(tick) if (entry := self._changes.get(tile)) else tile)
            for x, y, tile in cells
        ]
        return tile_frame(self.tiles, now, self._colors(tick))

    def animation(self, cells: Sequence[Cell]) -> Animation:
        period, stays, glows = self.ticks(cells)
        count = period // stays
        details: dict[str, str | int | float | bool] = {}
        if glows:
            details["colors"] = "moving"
        return Animation.of_frames(
            [self.frame(cells, n * stays) for n in range(count)],
            [stays * _TICK] * count,
            details,
        )


_NEVER = U6AnimEntry(0, 0, 0, 0)


def _glows(pixels: np.ndarray) -> bool:
    first, last = MOVING_COLORS[0][0], MOVING_COLORS[-1][0] + MOVING_COLORS[-1][1]
    return bool(np.any((pixels >= first) & (pixels < last)))


def _placed(cells: Sequence[Cell], part: Part, side: int) -> Iterator[Cell]:
    ahead_x, ahead_y = _AHEAD[side]
    right_x, right_y = _AHEAD[(side + 1) % 4]
    x = part.ahead * ahead_x + part.right * right_x + part.along * abs(ahead_x)
    y = part.ahead * ahead_y + part.right * right_y + part.along * abs(ahead_y)
    for dx, dy, tile in cells:
        yield x + dx, y + dy, tile


def _open_creatures(
    engine: _Engine, creatures: Mapping[int, tuple[Gait, ...]]
) -> AnimationSet:
    def cells(number: int, gait: Gait, side: int, frame: int) -> list[Cell]:
        found: list[Cell] = []
        for part in gait.parts:
            which = part.frame + (0 if part.still else side * gait.stride + frame)
            found += _placed(engine.frames[part.object or number][which], part, side)
        return found

    def complete(number: int, gait: Gait) -> bool:
        most = (3 * gait.stride if gait.stride else 0) + max(gait.frames)
        return all(
            part.frame + (0 if part.still else most)
            < len(engine.frames.get(part.object or number, ()))
            for part in gait.parts
        )

    def read(number: int, move: int, side: str) -> Animation:
        gait = creatures[number][move]
        shown = [
            engine.frame(cells(number, gait, _FACINGS.get(side, 0), frame))
            for frame in gait.frames
        ]
        time = _STEP if len(shown) > 1 else _POSE
        first = _FACINGS.get(side, 0) * gait.stride
        details: dict[str, str | int | float | bool] = {
            "frames": ", ".join(str(first + frame) for frame in gait.frames)
        }
        if len(gait.parts) > 1:
            details["parts"] = len(gait.parts)
        return Animation.of_frames(shown, [time] * len(shown), details)

    figures = []
    for number, gaits in sorted(creatures.items()):
        moves = tuple(
            Move(n, gait.name, tuple(_FACINGS) if gait.stride else ())
            for n, gait in enumerate(gaits)
            if complete(number, gait)
        )
        if moves:
            name = engine.name(engine.basetile[number])
            figures.append(Figure(number, name, moves))
    return AnimationSet(figures, read)


def _open_things(engine: _Engine, creatures: Collection[int]) -> AnimationSet:
    figures = []
    for number, frames in engine.frames.items():
        if number in creatures:
            continue
        moves = tuple(
            Move(n, f"frame {n}" if len(frames) > 1 else "")
            for n, cells in enumerate(frames)
            if engine.ticks(cells)[0]
        )
        if moves:
            name = engine.name(engine.basetile[number])
            figures.append(Figure(number, name, moves))
    return AnimationSet(
        figures,
        lambda number, move, _side: engine.animation(engine.frames[number][move]),
    )


def _open_ground(engine: _Engine) -> AnimationSet:
    return AnimationSet(
        (
            Figure(tile, engine.name(tile), (Move(0),))
            for tile in range(GROUND_TILES)
            if engine.ticks([(0, 0, tile)])[0]
        ),
        lambda number, _move, _side: engine.animation([(0, 0, number)]),
    )


def engine_animations(
    folder: Path,
    look: Callable[[], U6ObjectNames],
    colors: Callable[[], Callable[[int], U6Palette]],
    creatures: Mapping[int, tuple[Gait, ...]],
    profile: U6GameProfile = U6_PROFILE,
    still: Collection[int] = (),
) -> list[AnimationSetInfo]:
    """*look* reads the names, *colors* what gives the palette after so many turns of the
    game's loop. *still* are the tiles whose other pictures aren't for another time."""
    if not (files(folder, "OBJTILES.VGA") and files(folder, "BASETILE")):
        return []

    def engine() -> _Engine:
        return _Engine(folder, look(), colors(), profile, still)

    speed = "The files don't say how fast"
    return [
        animation_set(
            "creatures",
            "People & creatures",
            folder / "OBJTILES.VGA",
            lambda: _open_creatures(engine(), creatures),
            speed,
            noun="object",
        ),
        animation_set(
            "things",
            "Things",
            folder / "ANIMDATA",
            lambda: _open_things(engine(), creatures),
            speed,
            noun="object",
        ),
        animation_set(
            "ground",
            "Ground and walls",
            folder / "ANIMDATA",
            lambda: _open_ground(engine()),
            speed,
            noun="tile",
        ),
    ]


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    colors = files(root, "U6PAL")
    if not colors:
        return []
    return engine_animations(
        root,
        lambda: U6ObjectNames.from_file(root / "LOOK.LZD"),
        lambda: U6Palette.from_file(colors[0]).after,
        CREATURES,
    )
