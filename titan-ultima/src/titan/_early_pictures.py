"""What the ``picture_list`` and ``font_list`` modules of Ultima I to V share.

What is drawn for EGA has a set of its own, and the same for CGA another beside it, with
``-cga`` at the end of its key (:data:`CARDS`).
"""

from __future__ import annotations

__all__ = [
    "CARDS",
    "Drawn",
    "drawn_part",
    "figure_pictures",
    "framed_part",
    "letters_of",
    "sheet_pictures",
]

from typing import Callable, Iterable, Mapping, NamedTuple, Optional, Sequence

import numpy as np

from titan._dos_pixels import CGA, EGA, Sheet, painted
from titan._font_list import make_font, stencil
from titan._picture_list import Part
from titan.pictures import ColorTable, Font, Frame, Picture, PictureSet


class Drawn(NamedTuple):
    """A graphics card, and what goes with its pictures."""

    key: str
    """At the end of a set's key."""
    title: str
    """At the end of its title."""
    palette: str
    colors: ColorTable


CARDS = {
    "ega": Drawn("", "", "ega", ColorTable(EGA)),
    "cga": Drawn("-cga", " (CGA)", "cga", ColorTable(CGA)),
}


def sheet_pictures(sheet: Sheet, names: Mapping[int, str]) -> PictureSet:
    """Every picture of *sheet* with one frame."""
    return PictureSet(
        (Picture(number, names.get(number, "")) for number in range(len(sheet))),
        lambda number, given: [Frame(sheet.image(number, given))],
    )


def figure_pictures(
    sheet: Sheet, figures: Mapping[int, tuple[str, Sequence[int]]]
) -> PictureSet:
    """Pictures of *sheet* that belong together as the frames of one: number -> name and the
    numbers of its frames."""
    there = {
        number: (name, frames)
        for number, (name, frames) in figures.items()
        if max(frames) < len(sheet)
    }
    return PictureSet(
        (
            Picture(number, name, len(frames))
            for number, (name, frames) in there.items()
        ),
        lambda number, given: [
            Frame(sheet.image(frame, given)) for frame in there[number][1]
        ],
    )


def framed_part(
    name: str,
    frames: Sequence[tuple[np.ndarray, Optional[np.ndarray]]],
    colors: ColorTable,
    note: str = "",
) -> Part:
    """A picture whose *frames* are pixels, and where each is see-through."""
    return Part(
        name,
        lambda given: [
            Frame(painted(pixels, given or colors, clear)) for pixels, clear in frames
        ],
        len(frames),
        note,
    )


def drawn_part(
    name: str, read: Callable[[], np.ndarray], colors: ColorTable, note: str = ""
) -> Part:
    """A picture of one frame that is read only when it's shown."""
    return Part(
        name, lambda given: [Frame(painted(read(), given or colors))], note=note
    )


def letters_of(
    pictures: Iterable[np.ndarray], first: int = 0, colors: Optional[ColorTable] = None
) -> Font:
    """A font whose letters are *pictures*, from the code *first* on: each as wide as it is
    drawn. With *colors* they are colour numbers, else they are true where there is ink.
    One that is no pixels wide isn't there."""
    drawn = {first + n: pixels for n, pixels in enumerate(pictures) if pixels.size}

    def draw(code: int, given: Optional[ColorTable]) -> Frame:
        if colors is None:
            return Frame(stencil(drawn[code]))
        return Frame(painted(drawn[code], given or colors, drawn[code] == 0))

    height = max((len(pixels) for pixels in drawn.values()), default=8)
    space = drawn.get(ord(" "))
    return make_font(
        drawn,
        draw,
        lambda code: drawn[code].shape[1],
        height=height,
        space=height // 2 if space is None else space.shape[1],
    )
