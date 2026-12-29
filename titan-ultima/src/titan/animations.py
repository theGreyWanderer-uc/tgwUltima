"""What moves in a game, the same way for every game.

A game's animations come as *animation sets*: its people and creatures, things that move, its
cutscenes. :func:`titan._meta.list_animations` says which sets a flavor has, and opening one
gives an :class:`AnimationSet`: *figures* that each have *moves* (walk, attack, ...), many of
which can be seen from several sides. :meth:`AnimationSet.read` gives one move as an
:class:`Animation`, whether the game stores pictures or a 3D model with a skeleton.

Example::

    from titan import _meta

    flavor = _meta.list_flavors("uo")[0]
    creatures = _meta.list_animations(flavor)[0].open()
    ogre = creatures.figure(1)
    walk = creatures.read(ogre.index, ogre.moves[0].index)
    walk.picture(0).save("ogre.png")

    export_animations(creatures, Path("out"), [ogre.index])
"""

from __future__ import annotations

__all__ = [
    "COMPASS",
    "Animation",
    "AnimationSet",
    "Figure",
    "Move",
    "export_animations",
    "mirrored",
    "save_gif",
]

import struct
from dataclasses import dataclass
from functools import cached_property
from itertools import accumulate
from pathlib import Path
from typing import (
    Callable,
    Iterable,
    Iterator,
    Literal,
    Mapping,
    Optional,
    Sequence,
    Union,
)

from PIL import Image, ImageOps

from titan._draw3d import Ball, Surface, View, ball_around, draw_surfaces
from titan._files import numbered_name
from titan.audio import SoundFile
from titan.errors import InvalidDataError, TitanError
from titan.pictures import Frame

Detail = Union[str, int, float, bool]

COMPASS = (
    "south",
    "southwest",
    "west",
    "northwest",
    "north",
    "northeast",
    "east",
    "southeast",
)
"""What the sides of a figure on a map are called, by where it looks."""
_ROOM = 1.02
"""How much larger than its poses the space around a 3D figure is, as only some are measured."""
_MEASURED = 9
_SHORTEST = 20
"""The shortest time in milliseconds that programs showing a GIF respect."""


@dataclass(frozen=True)
class Move:
    """One thing a figure does."""

    index: int
    """The game's own number for it, or its place among the figure's moves."""
    name: str = ""
    facings: tuple[str, ...] = ()
    """The sides it can be seen from, the best to start with first; none when there is only
    one, or when it's a 3D model, which can be turned."""
    note: str = ""


@dataclass(frozen=True)
class Figure:
    """Someone or something that moves."""

    index: int
    """The game's own number for it."""
    name: str = ""
    moves: tuple[Move, ...] = ()
    note: str = ""

    def move(self, index: int) -> Move:
        """The move numbered *index*; ``IndexError`` when there is none."""
        for move in self.moves:
            if move.index == index:
                return move
        raise IndexError(f"{self.name or self.index} has no move {index}")


class Animation:
    """One move, ready to show: pictures of one size, each for its time, over and over."""

    def __init__(
        self,
        times: Iterable[int],
        draw: Optional[Callable[[int], Image.Image]] = None,
        pose: Optional[Callable[[int], tuple[Surface, ...]]] = None,
        details: Optional[Mapping[str, Detail]] = None,
        *,
        sound: Optional[Callable[[], SoundFile]] = None,
        video: Optional[Callable[[Path], Path]] = None,
    ) -> None:
        """*times*: how long each picture is shown, in milliseconds. *draw* gives the picture
        with a number, all of the same size; or *pose* the 3D model as it is then."""
        self.times = tuple(times)
        self.details: Mapping[str, Detail] = dict(details or {})
        """The rest that titan knows, by the words the game's formats use."""
        self.sound = sound
        """Gives what is heard with it, as one file that starts with the first picture;
        ``None`` when that's nothing titan knows of."""
        self.video = video
        """For a film that is a file of its own: writes it, with its sound, as a video that
        today's players know. Takes the path without an extension, returns the one with it."""
        self._draw = draw
        self._pose = pose

    @classmethod
    def of_frames(
        cls,
        frames: Sequence[Frame],
        times: Iterable[int],
        details: Optional[Mapping[str, Detail]] = None,
    ) -> Animation:
        """The *frames* one after the other, with their anchors on the same spot."""
        anchors = [frame.anchor or (0, 0) for frame in frames]
        left = max((x for x, _y in anchors), default=0)
        top = max((y for _x, y in anchors), default=0)
        size = (
            max((f.image.width - x for f, (x, _) in zip(frames, anchors)), default=0),
            max((f.image.height - y for f, (_, y) in zip(frames, anchors)), default=0),
        )

        def draw(number: int) -> Image.Image:
            canvas = Image.new("RGBA", (max(1, left + size[0]), max(1, top + size[1])))
            x, y = anchors[number]
            canvas.paste(frames[number].image, (left - x, top - y))
            return canvas

        return cls(times, draw, details=details)

    def __len__(self) -> int:
        return len(self.times)

    @property
    def solid(self) -> bool:
        """Whether it's a 3D model, which can be looked at from any side."""
        return self._pose is not None

    @cached_property
    def _ball(self) -> Ball:
        """What every picture of the 3D model has to hold, so that it keeps its size."""
        assert self._pose is not None
        step = max(1, len(self) // _MEASURED)
        around = ball_around(
            surface.positions
            for number in range(0, len(self), step)
            for surface in self._pose(number)
        )
        return Ball(around.center, around.radius * _ROOM)

    def surfaces(self, number: int) -> tuple[Surface, ...]:
        """The 3D model as it is in picture *number*; nothing when it's no 3D model."""
        return self._pose(number) if self._pose else ()

    def picture(
        self,
        number: int,
        size: tuple[int, int] = (512, 512),
        view: View = View(),
        *,
        samples: int = 2,
    ) -> Image.Image:
        """Picture *number*, transparent around the figure. *size*, *view* and *samples* are
        for a 3D model (:func:`titan.models.draw_model`)."""
        if self._pose is None:
            assert self._draw is not None
            return self._draw(number)
        return draw_surfaces(
            self._pose(number), size, view, ball=self._ball, samples=samples
        )


class AnimationSet:
    """Figures that belong together. No file stays open."""

    def __init__(
        self,
        figures: Iterable[Figure],
        read: Callable[[int, int, str], Animation],
    ) -> None:
        self.figures: tuple[Figure, ...] = tuple(figures)
        self._by_index = {figure.index: figure for figure in self.figures}
        self._read = read

    def __len__(self) -> int:
        return len(self.figures)

    def __contains__(self, index: object) -> bool:
        return index in self._by_index

    def figure(self, index: int) -> Figure:
        """The figure numbered *index*; ``IndexError`` when there is none."""
        try:
            return self._by_index[index]
        except KeyError:
            raise IndexError(f"there is no figure {index}") from None

    def read(self, index: int, move: int, facing: str = "") -> Animation:
        """Move number *move* of figure *index*, seen from *facing* (the first of its sides
        for ``""``). ``IndexError`` when there is no such figure, move or side,
        ``InvalidDataError`` for a damaged one."""
        found = self.figure(index).move(move)
        if facing and facing not in found.facings:
            raise IndexError(f"{found.name or move} isn't to be seen from {facing!r}")
        try:
            animation = self._read(index, move, facing or "".join(found.facings[:1]))
        except TitanError:
            raise
        except (IndexError, KeyError, ValueError, struct.error) as error:
            raise InvalidDataError(
                f"move {move} of figure {index} is damaged ({error})"
            ) from error
        if not len(animation):
            raise InvalidDataError(f"move {move} of figure {index} is empty")
        return animation


def mirrored(frame: Frame) -> Frame:
    """*frame* the other way around, for the sides a game doesn't store."""
    x, y = frame.anchor or (0, 0)
    return Frame(
        ImageOps.mirror(frame.image),
        (frame.image.width - x, y) if frame.anchor else None,
    )


def save_gif(pictures: Iterable[Image.Image], times: Sequence[int], path: Path) -> None:
    """Write *pictures* as an animated GIF, each shown for its of *times* (milliseconds). GIF
    knows no half-transparent pixels: they become one or the other."""
    # GIF counts in hundredths of a second: what is lost on one picture goes to the next.
    ends = [round(end, -1) for end in accumulate(times)]
    paletted = map(_paletted, pictures)
    next(paletted).save(
        path,
        save_all=True,
        append_images=paletted,
        duration=[max(_SHORTEST, b - a) for a, b in zip([0, *ends], ends)],
        loop=0,
        disposal=2,
        transparency=255,
        optimize=False,
    )


def _paletted(picture: Image.Image) -> Image.Image:
    """*picture* in at most 255 colours; 255 is transparent."""
    picture = picture.convert("RGBA")
    holes = picture.getchannel("A").point(lambda alpha: 255 if alpha < 128 else 0)
    colors = picture.convert("RGB").quantize(255, dither=Image.Dither.NONE)
    colors.paste(255, mask=holes)
    colors.info["transparency"] = 255
    return colors


def _enlarged(
    animation: Animation, size: int, scale: int, view: View
) -> Iterator[Image.Image]:
    """The pictures of *animation* as they are written, one at a time: some have thousands."""
    for number in range(len(animation)):
        picture = animation.picture(number, (size, size), view)
        if scale > 1 and not animation.solid:
            picture = ImageOps.scale(picture, scale, Image.Resampling.NEAREST)
        yield picture


def export_animations(
    animations: AnimationSet,
    folder: Path,
    figures: Optional[Iterable[int]] = None,
    *,
    moves: Optional[Iterable[int]] = None,
    facing: str = "",
    kind: Optional[Literal["gif", "png"]] = None,
    size: int = 320,
    scale: int = 1,
    view: View = View(),
    report: Optional[Callable[[Figure, Move, InvalidDataError], None]] = None,
) -> list[Path]:
    """Write moves of *figures* (all of them for ``None``) into *folder*, which gets a folder
    for each: one animated GIF for each move, or with ``"png"`` a picture for each step. A
    film that is a file of its own (:attr:`Animation.video`) stays a video with its sound, if
    *kind* doesn't say otherwise.

    *moves* are numbers of the moves to write (all for ``None``). *facing* is the one side to
    write; ``""`` writes each side. A move that isn't to be seen from there is left out. 3D
    figures are drawn from *view* into pictures of *size* pixels; other pictures get *scale*
    times as large. A damaged move raises ``InvalidDataError``; with *report*, that gets it and
    the rest is still written. Returns the files written.
    """
    chosen = (
        animations.figures
        if figures is None
        else [animations.figure(index) for index in dict.fromkeys(figures)]
    )
    wanted = None if moves is None else set(moves)
    digits = max(4, len(str(max((f.index for f in animations.figures), default=0))))
    written: list[Path] = []
    for figure in chosen:
        inside = folder / numbered_name(figure.index, figure.name, digits)
        for move in figure.moves:
            if wanted is not None and move.index not in wanted:
                continue
            for side in move.facings or ("",):
                if facing and side and side != facing:
                    continue
                try:
                    animation = animations.read(figure.index, move.index, side)
                except InvalidDataError as error:
                    if report is None:
                        raise
                    report(figure, move, error)
                    continue
                pictures = _enlarged(animation, size, scale, view)
                stem = numbered_name(move.index, f"{move.name} {side}".strip(), 2)
                inside.mkdir(parents=True, exist_ok=True)
                if kind is None and animation.video is not None:
                    written.append(animation.video(inside / stem))
                    continue
                if kind != "png":
                    path = inside / f"{stem}.gif"
                    save_gif(pictures, animation.times, path)
                    written.append(path)
                    continue
                places = max(2, len(str(len(animation) - 1)))
                for number, picture in enumerate(pictures):
                    path = inside / f"{stem}_{number:0{places}d}.png"
                    picture.save(path)
                    written.append(path)
    return written
