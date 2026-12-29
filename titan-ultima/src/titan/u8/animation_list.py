"""What moves in an Ultima VIII install (``titan._meta.list_animations`` provider): its people
and creatures by ``ANIM.DAT``, the things ``TYPEFLAG.DAT`` says are animated, and its movies.

The game counts time in thirtieths of a second. A step of a move takes as many as the move's
``repeat`` and one more; things change every sixth, or with every one if they are fast.
"""

from __future__ import annotations

__all__ = ["list_animations"]

from functools import lru_cache
from pathlib import Path
from typing import Iterator, Optional

from PIL import Image

from titan._animation_list import FACING_VIEWER, animation_set, said
from titan._archive_list import files, install_of
from titan._meta import AnimationSetInfo, Flavor
from titan._palettes import palette_file
from titan.animations import Animation, AnimationSet, Figure, Move, mirrored
from titan.archives import open_archive
from titan.pictures import Frame
from titan.u8.anim import DIRECTION_NAMES, U8AnimData
from titan.u8.movie import U8Movie
from titan.u8.palette import U8Palette
from titan.u8.shape import U8Shape
from titan.u8.shape_names import load_u8_shape_names
from titan.u8.typeflag import U8TypeFlags

_TICK = 1000 / 30
_SLOW_THING = 6
"""How many ticks pass between two pictures of most animated things."""
_FAST, _STILL_FIRST = 1, 6
"""Kinds of animated things: one that changes with every tick, and one whose first picture is
how it looks when it doesn't move."""
_ANIMATED = (1, 2, 3, 4, 6)
_NAMES = {"N": "north", "S": "south", "E": "east", "W": "west"}
_UNNAMED = {1: "Avatar"}
"""Who has no name in the list of the shapes' names."""
_MOVIES = {"INTRO": "Introduction", "ENDGAME": "Ending"}


class _Shapes:
    """The frames of ``U8SHAPES.FLX``, drawn one at a time: some have a thousand."""

    def __init__(self, path: Path, colors: Path) -> None:
        self._palette = U8Palette.from_file(str(colors))
        with open_archive(path) as archive:
            self._data = {e.index: archive.read(e.index) for e in archive.entries}
        self._shape = lru_cache(maxsize=4)(self._read)

    def _read(self, number: int) -> U8Shape:
        return U8Shape.from_data(self._data[number])

    def count(self, number: int) -> int:
        return U8Shape.count_frames(self._data.get(number, b""))

    def frame(self, number: int, frame: int) -> Frame:
        found = self._shape(number).frames[frame]
        alone = U8Shape()
        alone.frames.append(found)
        (image,) = alone.to_pngs(self._palette)
        return Frame(image, (found.xoff, found.yoff))


def _facing(name: str) -> str:
    """``"NE"`` -> ``"northeast"``."""
    return "".join(_NAMES[letter] for letter in name)


def _open_creatures(shapes_file: Path, colors: Path, table: Path) -> AnimationSet:
    shapes = _Shapes(shapes_file, colors)
    names = load_u8_shape_names()
    moves: dict[int, list[Move]] = {}
    table_data = U8AnimData.from_file(table)
    for action in table_data.iter_actions():
        frames = {step.frame for side in action.directions for step in side}
        if max(frames) < shapes.count(action.shape_num):
            moves.setdefault(action.shape_num, []).append(
                Move(action.action_num, said(action.name), FACING_VIEWER)
            )
    directions = {_facing(name): n for n, name in enumerate(DIRECTION_NAMES)}

    def read(number: int, move: int, side: str) -> Animation:
        action = table_data.get_action(number, move)
        assert action is not None
        steps = action.directions[directions[side]]
        shown = [shapes.frame(number, step.frame) for step in steps]
        shown = [mirrored(f) if s.flipped else f for f, s in zip(shown, steps)]
        time = round((action.repeat + 1) * _TICK)
        details: dict[str, str | int | float] = {"frames": len(steps)}
        if goes := sum(step.movement_world_units for step in steps):
            details["goes"] = f"{goes} units"
        if flags := action.flag_names():
            details["flags"] = ", ".join(map(said, flags))
        return Animation.of_frames(shown, [time] * len(steps), details)

    return AnimationSet(
        (
            Figure(n, names.get(n, "") or _UNNAMED.get(n, ""), tuple(found))
            for n, found in sorted(moves.items())
        ),
        read,
    )


def _groups(entry: U8TypeFlags.ShapeEntry, count: int) -> Iterator[range]:
    """The frames a thing shows in turn; one with several looks has a group for each."""
    size = entry.animdata if entry.animdata > 1 else count
    for first in range(0, count, size):
        last = min(count, first + size)
        yield range(first + (entry.animtype == _STILL_FIRST), last)


def _open_things(shapes_file: Path, colors: Path, flags: Path) -> AnimationSet:
    shapes = _Shapes(shapes_file, colors)
    names = load_u8_shape_names()
    found: dict[int, tuple[U8TypeFlags.ShapeEntry, list[range]]] = {}
    for entry in U8TypeFlags.from_file(str(flags)):
        if entry.animtype in _ANIMATED:
            groups = list(_groups(entry, shapes.count(entry.shape_num)))
            groups = [group for group in groups if len(group) > 1]
            if groups:
                found[entry.shape_num] = entry, groups

    def read(number: int, move: int, _side: str) -> Animation:
        entry, groups = found[number]
        frames = groups[move]
        ticks = 1 if entry.animtype == _FAST else _SLOW_THING
        return Animation.of_frames(
            [shapes.frame(number, frame) for frame in frames],
            [round(ticks * _TICK)] * len(frames),
            {"frames": f"{frames[0]} to {frames[-1]}"},
        )

    def moves(groups: list[range]) -> Iterator[Move]:
        for n, group in enumerate(groups):
            name = f"frames {group[0]} to {group[-1]}" if len(groups) > 1 else ""
            yield Move(n, name)

    return AnimationSet(
        (
            Figure(number, names.get(number, ""), tuple(moves(groups)))
            for number, (_entry, groups) in found.items()
        ),
        read,
    )


def _open_movies(paths: list[Path]) -> AnimationSet:
    def title(path: Path) -> str:
        name = path.stem.upper()
        return next((t for key, t in _MOVIES.items() if name.endswith(key)), path.stem)

    @lru_cache(maxsize=1)
    def read(number: int, _move: int, _side: str) -> Animation:
        movie = U8Movie.from_file(paths[number])
        steps = movie.steps()

        def draw(at: int) -> Image.Image:
            step = steps[at]
            if step.picture is not None:
                return movie.film.image(step.picture)
            color = (255, 255, 255, 255) if step.white else (0, 0, 0, 255)
            return Image.new("RGBA", (320, 200), color)

        details: dict[str, str | int | float] = {"pictures": len(movie.film)}
        if movie.subtitles:
            details["says"] = " / ".join(movie.subtitles)
        return Animation((step.milliseconds for step in steps), draw, details=details)

    return AnimationSet(
        (Figure(n, title(path), (Move(0),), path.name) for n, path in enumerate(paths)),
        read,
    )


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    colors = palette_file(flavor, config)
    if colors is None or install_of(flavor, config) is None:
        return []

    def file(name: str) -> Optional[Path]:
        return next(iter(files(colors.parent, name)), None)

    shapes, table, flags = map(file, ("U8SHAPES.FLX", "ANIM.DAT", "TYPEFLAG.DAT"))
    found = []
    if shapes and table:
        found.append(
            animation_set(
                "creatures",
                "People & creatures",
                table,
                lambda: _open_creatures(shapes, colors, table),
                noun="shape",
            )
        )
    if shapes and flags:
        found.append(
            animation_set(
                "things",
                "Things",
                flags,
                lambda: _open_things(shapes, colors, flags),
                noun="shape",
            )
        )
    if movies := files(colors.parent, "*INTRO.SKF", "*ENDGAME.SKF"):
        found.append(
            animation_set(
                "cutscenes",
                "Cutscenes",
                movies[0],
                lambda: _open_movies(movies),
                "Speed estimated from what is said",
                noun="cutscene",
            )
        )
    return found
