"""Opened sets of 3D models (``titan.models.ModelSet``) and of what moves
(``titan.animations.AnimationSet``): their lists, their thumbnails, and the one that is looked at
(:class:`Show`).

titan draws a 3D model without a graphics card, in 10 to 600 ms by its size on the screen.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from titan_desktop.adapter.cache import MemoryLru
from titan_desktop.adapter.pictures import Drawn
from titan_desktop.adapter.screens import AnimationSet, ModelSet
from titan_desktop.adapter.sounds import playing, set_ids

KEPT_BYTES = 64 * 1024 * 1024  # how much of the thumbnails stays in memory
THUMBNAIL = 128  # width and height of a 3D model's, in pixels: twice its box, for scaled displays
DARK = 40  # of 255: a picture whose lightest and darkest are no further apart shows nothing
A_MINUTE = 59_950  # milliseconds that are written as one


@dataclass(frozen=True)
class Move:
    """Something a figure does."""

    number: int
    name: str = ""
    note: str = ""
    sides: tuple[
        str, ...
    ] = ()  # those it can be seen from, one after the other around it


@dataclass(frozen=True)
class Figure:
    """A line of the list: a 3D model, or someone or something with its moves."""

    number: int
    name: str = ""
    note: str = ""
    moves: tuple[Move, ...] = ()


@dataclass(frozen=True)
class Eye:
    """Where a 3D model is seen from (``titan.models.View``)."""

    turn: float = 30.0  # degrees around it
    tilt: float = 15.0  # degrees above it
    zoom: float = 1.0  # 1 = it just fits, however it's turned


class Show:
    """What the big picture shows: a 3D model at rest, or a figure during one move, each
    of its pictures for some milliseconds (``times``)."""

    def __init__(
        self,
        solid: bool,
        times: Iterable[int],
        draw: Callable[[int, tuple[int, int], Any, int], Any],
        sound: Callable[[], Path] | None = None,
    ) -> None:
        self.solid = solid  # a 3D model: drawn as large as asked, from wherever
        self.times = tuple(times)
        self.sound = sound  # writes the file to play with it; takes a second for the longest films
        self._draw = draw

    def picture(
        self,
        number: int,
        size: tuple[int, int] = (0, 0),
        eye: Eye = Eye(),
        samples: int = 1,
    ) -> Any:
        """Picture *number* as a Pillow image (RGBA). *size*, *eye* and *samples* (1 is quicker
        and coarser, 2 sharp) are for a 3D model."""
        from titan.models import View

        return self._draw(number, size, View(eye.turn, eye.tilt, eye.zoom), samples)


class _Opened:
    """An opened set. Any thread may read: Qt loads thumbnails on one of its own."""

    def __init__(self, entries: Iterable[Figure]) -> None:
        self.entries = tuple(entries)
        self._thumbnails: MemoryLru[Drawn] = MemoryLru(
            100_000, max_weight=KEPT_BYTES, weigh=lambda drawn: drawn.size
        )
        self._reading = threading.Lock()  # one at a time

    def draw(self, number: int, _palette: str = "") -> Drawn:
        """The thumbnail of *number*, for the shelf (``adapter.pictures.shelf``)."""
        found = self._thumbnails.get(number)
        return found or self._thumbnails.get_or_create(
            number, lambda: self._thumbnail(number)
        )

    def _thumbnail(self, number: int) -> Drawn:
        from titan.errors import TitanError
        from titan.pictures import Frame

        try:
            return Drawn((Frame(self._small(number)),))
        except (TitanError, OSError, IndexError) as error:
            return Drawn(error=str(error))

    def _small(self, number: int) -> Any:
        raise NotImplementedError


class Models(_Opened):
    def __init__(self, opened: Any) -> None:
        super().__init__(Figure(e.index, e.name, e.note) for e in opened.entries)
        self._opened = opened

    def read(self, number: int) -> Any:
        with self._reading:
            return self._opened.read(number)

    def _small(self, number: int) -> Any:
        return _show_model(self.read(number)).picture(0, (THUMBNAIL, THUMBNAIL))


class Animations(_Opened):
    def __init__(self, opened: Any) -> None:
        super().__init__(
            Figure(
                f.index,
                f.name,
                f.note,
                tuple(Move(m.index, m.name, m.note, tuple(m.facings)) for m in f.moves),
            )
            for f in opened.figures
        )
        self._opened = opened
        self._id = next(set_ids)
        self._by_number = {figure.number: figure for figure in self.entries}
        self.single = all(
            len(figure.moves) < 2 for figure in self.entries
        )  # nobody has moves to choose from

    def read(self, number: int, move: int, side: str = "") -> Any:
        with self._reading:
            return self._opened.read(number, move, side)

    def show(self, number: int, move: int, animation: Any) -> Show:
        """*animation*, which is what *number* does, for the stage."""
        shown = _show_animation(animation)
        if animation.sound is not None:
            shown.sound = lambda: self._sound((number, move), animation.sound)
        return shown

    def _sound(self, which: tuple[int, int], read: Callable[[], Any]) -> Path:
        key = self._id, which
        found = playing.find(key)
        if found is None:
            turn, sound = playing.turn, read()
            found = playing.put(
                key, "{}_{}.{}".format(*which, sound.extension), sound.data, turn
            )
        return found

    def _small(self, number: int) -> Any:
        """The start of what it does first; of a film that starts with an empty or a dark screen,
        the first of a few pictures with something to see on it."""
        found = []
        for move in self._by_number[number].moves[:3]:
            show = _show_animation(self.read(number, move.number))
            count = len(show.times)
            for at in dict.fromkeys((0, count // 2, count // 4, count - 1)):
                picture = show.picture(at, (THUMBNAIL, THUMBNAIL))
                if show.solid or _contrast(picture) > DARK:
                    return picture
                found.append(picture)
        return max(found, key=_contrast)


def _contrast(picture: Any) -> int:
    return max(high - low for low, high in picture.getextrema())


def _show_model(model: Any) -> Show:
    from titan.models import draw_model

    return Show(
        True,
        (0,),
        lambda _number, size, view, samples: draw_model(
            model, size, view, samples=samples
        ),
    )


def _show_animation(animation: Any) -> Show:
    return Show(
        animation.solid,
        animation.times,
        lambda number, size, view, samples: animation.picture(
            number, size, view, samples=samples
        ),
    )


def open_models(item: ModelSet) -> Models:
    """Read *item*'s list. Takes up to a second for the largest."""
    return Models(item.open())


def open_animations(item: AnimationSet) -> Animations:
    """Read who is in *item* and what they do. Takes up to a second for the largest."""
    return Animations(item.open())


def _details(details: Any, *shown: str) -> list[dict]:
    """The rest titan knows, but for what is *shown* already, as ``name`` and ``value``."""
    return [
        {"name": name.replace("_", " ").capitalize(), "value": str(value)}
        for name, value in details.items()
        if name not in shown
    ]


def _measure(side: float) -> str:
    return f"{side:,.0f}" if side >= 100 else f"{side:.3g}"


def look_at_model(models: Models, entry: Figure) -> dict:
    """What the page shows of *entry*: its ``facts``, ``details``, and the ``show``."""
    model = models.read(entry.number)
    facts = [
        " × ".join(map(_measure, model.size)) + " (width, height, depth)",
        f"{model.triangles:,} triangle" + ("" if model.triangles == 1 else "s"),
    ]
    return {
        "number": entry.number,
        "name": entry.name,
        "note": entry.note,
        "facts": facts,
        "details": _details(model.details, "triangles"),
        "show": _show_model(model),
    }


def seconds_text(milliseconds: float) -> str:
    """``"0.8 s"``, ``"1:19 min"``."""
    return (
        f"{milliseconds / 1000:.1f} s"
        if milliseconds < A_MINUTE
        else f"{_minutes(milliseconds)} min"
    )


def place_text(at: float, length: float) -> str:
    """Where in something so long one is: ``"0.4 / 0.8 s"``, ``"0:07 / 1:19 min"``."""
    place = f"{at / 1000:.1f}" if length < A_MINUTE else _minutes(at)
    return f"{place} / {seconds_text(length)}"


def _minutes(milliseconds: float) -> str:
    seconds = round(milliseconds / 1000)
    return f"{seconds // 60}:{seconds % 60:02}"


def look_at_move(
    animations: Animations, entry: Figure, move: Move, side: str = ""
) -> dict:
    """What the page shows of *entry* while it does *move*, seen from *side*."""
    animation = animations.read(entry.number, move.number, side)
    show = animations.show(entry.number, move.number, animation)
    count = len(show.times)
    facts = [
        f"{count:,} pictures, {seconds_text(sum(show.times))}"
        if count > 1
        else "1 picture"
    ]
    return {
        "number": entry.number,
        "name": entry.name,
        "note": entry.note,
        "move": move.name,
        "facts": facts,
        "moveNote": move.note,
        "details": _details(animation.details),
        "show": show,
    }


def side_after(sides: tuple[str, ...], side: str, right: int) -> str:
    """The side that shows when the figure is turned *right* times to the right, as the mouse
    drags it. Named after where the figure looks (south, southwest, ...), its sides go to the left;
    named after what is seen of it (front, front right, ...), to the right."""
    if not sides:
        return ""
    step = right if "front" in sides else -right
    return sides[(sides.index(side) + step) % len(sides)]


def written(figures: Iterable[Figure], moves: frozenset[int] | None, side: str) -> int:
    """How many animations an export of *figures* writes: of *moves* (``None`` = all), seen from
    *side* (``""`` = from each)."""
    return sum(
        1
        if side and side in move.sides
        else 0
        if side and move.sides
        else max(1, len(move.sides))
        for figure in figures
        for move in figure.moves
        if moves is None or move.number in moves
    )
