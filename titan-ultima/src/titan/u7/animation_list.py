"""What moves in an Ultima VII flavor (``titan._meta.list_animations`` provider): its people
and creatures, the things whose pictures or colours change, the effects of its spells, and the
films of its introduction and ending; a mod's over the game's, as Exult shows them.

A person's shape has 16 frames that look north and 16 that look south. The game turns those
over one diagonal for the other two sides. Exult takes a fifth of a second for each step.

A film says how fast it plays, in seventieths of a second. What the program lays over the films
(words, the Guardian's face, fades) and which of them it repeats isn't in them.
"""

from __future__ import annotations

__all__ = ["list_animations"]

import math
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterator, Sequence

import numpy as np
from PIL import Image

from titan._animation_list import animation_set
from titan._flic import read_film
from titan._meta import AnimationSetInfo, Flavor, flavor_config
from titan.animations import Animation, AnimationSet, Figure, Move
from titan.pictures import Frame
from titan.u7.palette_semantics import CYCLE_RANGES
from titan.u7.picture_list import flavor_target, layers, patched_from
from titan.u7.scene_parts import FILM, read_scene_parts
from titan.u7.shape import FIRST_OBJ_SHAPE, U7Shape
from titan.u7.shape_animation import TICK_MS, AniType, simulate_frame_sequence
from titan.u7.shape_browser import ShapeLibrary, load_library
from titan.u7.shape_cycle_scan import ShapeCycleReport

_STEP = 2 * TICK_MS
"""How long a person's or an effect's picture stays."""
_HOUR = 5 * TICK_MS
"""How long to show what stays for an hour."""
_POSE = 10 * TICK_MS
_FACINGS = {"south": 16, "west": 32, "north": 0, "east": 48}
"""The sides of a person, and what each adds to the number of a frame."""
_TURNED = 32
_MOVES = (
    ("walk", (0, 1, 0, 2)),
    ("attack one-handed", (3, 4, 5, 6)),
    ("attack two-handed", (3, 7, 8, 9)),
    ("stand", (0,)),
    ("be ready to fight", (3,)),
    ("sit", (10,)),
    ("bow", (11,)),
    ("kneel", (12,)),
    ("lie", (13,)),
    ("reach up", (14,)),
    ("reach out", (15,)),
)
_SCENE_FILES = {"bg": "ENDGAME.DAT", "si": "INTRO.DAT"}
_INTRODUCTION, _ENDING = 0, 1
_SCENES = {_INTRODUCTION: "Introduction", _ENDING: "Ending"}
_FILMS = {
    "flic1": (_ENDING, "the Guardian at the Black Gate"),
    "flic2": (_ENDING, "the Black Gate shatters"),
    "flic3": (_ENDING, "the hall afterwards"),
    "lblogo": (_INTRODUCTION, "Lord British presents"),
    "castle": (_INTRODUCTION, "lightning over the castle"),
    "sanctum1": (_INTRODUCTION, "someone comes to the sanctum"),
    "sanctum2": (_INTRODUCTION, "the scroll opens"),
    "sanctum3": (_INTRODUCTION, "the Guardian speaks from the scroll"),
    "ship1": (_INTRODUCTION, "the ship sails through the ice"),
    "ship2": (_INTRODUCTION, "the ship comes to the pillars"),
    "pil1": (_INTRODUCTION, "the ship vanishes between the pillars"),
    "u72_logo": (_INTRODUCTION, "title"),
    "avfloat": (_ENDING, "the Avatar in the void"),
    "snake1": (_ENDING, "the serpents wind around the staff"),
    "snake2": (_ENDING, "the serpents on the staff"),
    "avfar": (_ENDING, "the Avatar, far away"),
    "avgrab": (_ENDING, "the Guardian's hand takes the Avatar"),
}
"""The films by their names in the files: where Exult plays them, and what they show."""
_LONGEST = 240
"""How many pictures a thing may have so that its colours and frames both end where they
began; one that would need more ends with its frames."""


class _Shapes:
    """The shapes of one VGA file."""

    def __init__(self, library: ShapeLibrary, patched: str) -> None:
        """*patched*: where a shape comes from that isn't the game's own."""
        self.library = library
        self._patched = patched
        self.shape = lru_cache(maxsize=8)(library.shape)

    @property
    def ids(self) -> list[int]:
        first = FIRST_OBJ_SHAPE if self.library.is_shapes else 0
        return [n for n in self.library.ids if n >= first]

    def figure(self, number: int, moves: Sequence[Move]) -> Figure:
        own = self.library.archive.selected.records if self._patched else []
        mine = number < len(own) and bool(own[number])
        return Figure(
            number,
            self.library.name(number),
            tuple(moves),
            self._patched if mine else "",
        )

    def frame(self, number: int, frame: int, phase: int = 0) -> Frame:
        """*phase*: for how many milliseconds the colours have been moving."""
        found = self.shape(number).frames[frame]
        alone = U7Shape()
        alone.frames.append(found)
        (image,) = self.library.images(alone, number, phase=phase)
        return Frame(image, (found.hotspot_x_from_left, found.hotspot_y_from_top))


def _turned(frame: Frame) -> Frame:
    """*frame* over the diagonal from its top left corner."""
    x, y = frame.anchor or (0, 0)
    return Frame(frame.image.transpose(Image.Transpose.TRANSPOSE), (y, x))


def _shows_something(frame: U7Shape.Frame) -> bool:
    return frame.pixels is not None and bool(np.any(frame.pixels != 255))


def _open_people(shapes: _Shapes) -> AnimationSet:
    """The game doesn't have every picture of every creature: a move is of those it has."""
    library = shapes.library
    figures = []
    has: dict[int, set[int]] = {}
    for number in shapes.ids:
        kind = library.tfa.get(number)
        if kind is None or not (kind.is_human or kind.is_monster):
            continue
        frames = library.shape(number).frames
        has[number] = {n for n, frame in enumerate(frames) if _shows_something(frame)}
        moves = []
        for index, (name, steps) in enumerate(_MOVES):
            own = set(steps) - {_MOVES[0][1][0], _MOVES[1][1][0]} or set(steps)
            facings = tuple(
                side
                for side, first in _FACINGS.items()
                if any(first % _TURNED + step in has[number] for step in own)
            )
            if facings:
                moves.append(Move(index, name, facings))
        if moves:
            figures.append(shapes.figure(number, moves))

    def read(number: int, move: int, side: str) -> Animation:
        first = _FACINGS[side]
        numbers = [first + step for step in _MOVES[move][1]]
        numbers = [n for n in numbers if n % _TURNED in has[number]]
        shown = [shapes.frame(number, n % _TURNED) for n in numbers]
        if first >= _TURNED:
            shown = [_turned(frame) for frame in shown]
        time = _STEP if len(numbers) > 1 else _POSE
        return Animation.of_frames(
            shown,
            [time] * len(shown),
            {"frames": ", ".join(map(str, numbers))},
        )

    return AnimationSet(figures, read)


def _color_steps(report: ShapeCycleReport, frames: Sequence[int]) -> int:
    """After how many ticks the moving colours of *frames* are where they began."""
    used = {i for n in frames for i in report.frames[n].cycle_indices}
    return math.lcm(
        *(r.length for r in CYCLE_RANGES if any(r.start <= i <= r.end for i in used))
    )


def _open_things(shapes: _Shapes) -> AnimationSet:
    library = shapes.library
    reports: dict[int, ShapeCycleReport] = {}
    figures = []
    for number in shapes.ids:
        shape = library.shape(number)
        report = library.report(shape, number)
        changes = report.resolved_animation
        if changes and changes.nframes > 1:
            moves = [Move(0, "")]
        else:
            glowing = report.cycle_frame_indices
            names = library.frame_names
            moves = [
                Move(
                    n,
                    f"frame {n}" if len(shape.frames) > 1 else "",
                    note=names.get(number, n) if names else "",
                )
                for n in glowing
            ]
        if moves:
            reports[number] = report
            figures.append(shapes.figure(number, moves))

    def read(number: int, move: int, _side: str) -> Animation:
        report = reports[number]
        changes = report.resolved_animation
        details: dict[str, str | int | float | bool] = {}
        if changes and changes.nframes > 1:
            order = simulate_frame_sequence(changes, 0, changes.nframes)
            hourly = changes.ani_type is AniType.HOURLY
            time = _HOUR if hourly else TICK_MS * changes.frame_delay
            details["changes"] = changes.ani_type.name.lower().replace("_", " ")
            details["frames"] = f"{min(order)} to {max(order)}"
        else:
            order, time = [move], TICK_MS
            details["frames"] = str(move)
        colors = _color_steps(report, order)
        if colors > 1:
            details["colors"] = "moving"
        elapsed = colors * TICK_MS
        count = math.lcm(len(order) * time, elapsed) // time
        if count > _LONGEST:
            count = len(order)
        shown = {
            at: shapes.frame(number, order[at % len(order)], at * time % elapsed)
            for at in range(count)
        }
        return Animation.of_frames(list(shown.values()), [time] * count, details)

    return AnimationSet(figures, read)


def _open_effects(shapes: _Shapes) -> AnimationSet:
    library = shapes.library
    counts = {
        n: U7Shape.count_frames_from_data(library.archive.effective.records[n])
        for n in shapes.ids
    }
    seen = [
        n
        for n, count in counts.items()
        if count > 1 and any(map(_shows_something, library.shape(n).frames))
    ]

    def read(number: int, _move: int, _side: str) -> Animation:
        shown = [shapes.frame(number, n) for n in range(counts[number])]
        return Animation.of_frames(
            shown, [_STEP] * len(shown), {"frames": f"0 to {len(shown) - 1}"}
        )

    return AnimationSet((shapes.figure(n, (Move(0),)) for n in seen), read)


def _open_scenes(paths: Sequence[Path]) -> AnimationSet:
    """The films of the game's file, and those a mod has in their place."""
    films: dict[int, tuple[str, bytes]] = {}
    for path in paths:
        films.update(read_scene_parts(path.read_bytes(), FILM))
    moves: dict[int, list[Move]] = {scene: [] for scene in _SCENES}
    for number, (name, _data) in sorted(films.items()):
        scene, title = _FILMS.get(name, (_INTRODUCTION, name))
        moves[scene].append(Move(number, title, note=name))

    @lru_cache(maxsize=1)
    def read(_scene: int, number: int, _side: str) -> Animation:
        film, time = read_film(films[number][1])
        times = [time] * len(film) if len(film) > 1 else [_POSE]
        return Animation(times, film.image, details={"pictures": len(film)})

    return AnimationSet(
        (Figure(n, _SCENES[n], tuple(own)) for n, own in moves.items() if own), read
    )


_SETS: tuple[tuple[str, str, str, Callable[[_Shapes], AnimationSet]], ...] = (
    ("creatures", "People & creatures", "SHAPES.VGA", _open_people),
    ("things", "Things", "SHAPES.VGA", _open_things),
    ("effects", "Effects", "SPRITES.VGA", _open_effects),
)


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    target = flavor_target(flavor, config)
    if target is None or target.static is None:
        return []
    game = "bg" if flavor.game_id == "u7bg" else "si"
    exult = flavor_config(flavor, config).get("exult", {}).get("paths", {})
    bundle = exult.get(f"{game}_flx")

    def found() -> Iterator[AnimationSetInfo]:
        for key, title, name, opened in _SETS:
            paths, over = layers(target, name)
            if not paths:
                continue
            patched = patched_from(flavor) if over else ""

            def load(
                path: Path = paths[-1],
                patched: str = patched,
                opened: Callable[[_Shapes], AnimationSet] = opened,
            ) -> AnimationSet:
                library = load_library(target, game, path, exult_flx=bundle)
                return opened(_Shapes(library, patched))

            yield animation_set(
                key,
                title,
                paths[-1],
                load,
                patched.replace("From", "With changes from", 1),
                noun="shape",
            )
        paths, over = layers(target, _SCENE_FILES[game])
        if paths:
            yield animation_set(
                "cutscenes",
                "Cutscenes",
                paths[-1],
                lambda: _open_scenes(paths),
                patched_from(flavor).replace("From", "With changes from", 1)
                if over
                else "",
                noun="cutscene",
            )

    return list(found())
