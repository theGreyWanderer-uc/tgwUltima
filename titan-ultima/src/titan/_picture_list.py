"""What the games' picture lists share.

Each game's ``picture_list`` module (a ``titan._meta.list_pictures`` provider) says which
picture sets an install has and how to open them; these helpers build the sets.
"""

from __future__ import annotations

__all__ = [
    "Part",
    "joined",
    "listed_names",
    "more_files",
    "part_name",
    "picture_set",
    "shape_frames",
    "shape_parts",
]

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterable, Optional

from titan._meta import PictureSetInfo
from titan.pictures import ColorTable, Frame, Picture, PictureSet

if TYPE_CHECKING:
    from titan.protocols import Palette
    from titan.u7.shape import U7Shape

_NOUNS = {
    "sprites": "sprite",
    "tiles": "texture",
    "gumps": "gump",
    "scenes": "picture",
    "fonts": "character",
}


def picture_set(
    key: str,
    title: str,
    path: Path,
    load: Callable[[], PictureSet],
    *notes: str,
    palette: str = "",
    subject: str = "sprites",
    noun: str = "",
) -> PictureSetInfo:
    """The set *key* found in *path*, for the export command every game has for *subject*
    (:data:`titan._meta.PICTURE_COMMANDS`)."""
    return PictureSetInfo(
        key,
        title,
        path,
        load,
        subject=subject,
        noun=noun or _NOUNS[subject],
        palette=palette,
        args={"picture_set": key, "numbers": "", "palette_name": ""},
        notes=(path.name, *filter(None, notes)),
    )


@dataclass(frozen=True)
class Part:
    """A picture of a set that has no numbers of its own (:func:`joined`)."""

    name: str
    draw: Callable[[Optional[ColorTable]], list[Frame]]
    frames: int = 1
    note: str = ""


def joined(parts: Iterable[Part]) -> PictureSet:
    """The pictures of several files as one set, numbered from 0 in the order given."""
    found = list(parts)
    return PictureSet(
        (Picture(n, p.name, p.frames, p.note) for n, p in enumerate(found)),
        lambda number, given: found[number].draw(given),
    )


def part_name(path: Path, number: int, count: int) -> str:
    """What a picture is called after its place: ``"COMPASS.GR, 3"``."""
    return path.name if count == 1 else f"{path.name}, {number}"


def more_files(count: int) -> str:
    """The note of a set from *count* files more than the one it names first."""
    return f"And {count} more file{'s' if count > 1 else ''}" if count else ""


def listed_names(names: Iterable[str], shown: int = 3) -> str:
    """The first few of *names*, without repeats: ``"Aleena, Cecilia, Marna and 3 more"``."""
    distinct = list(dict.fromkeys(filter(None, names)))
    more = len(distinct) - shown
    text = ", ".join(distinct[:shown])
    return f"{text} and {more} more" if more > 0 else text


def shape_parts(
    shape: U7Shape, palette: Palette, name: Callable[[int], str]
) -> list[Part]:
    """The frames of a shape that holds several pictures, such as all mouse pointers."""

    def part(index: int) -> Part:
        alone = type(shape)()
        alone.frames.append(shape.frames[index])
        return Part(name(index), lambda given: shape_frames(alone, given or palette))

    return [part(index) for index in range(len(shape.frames))]


def shape_frames(shape: U7Shape, palette: Palette) -> list[Frame]:
    """The frames of a picture stored as Ultima VII stores them, which Martian Dreams'
    figures and portraits are too."""
    return [
        Frame(image, (frame.hotspot_x_from_left, frame.hotspot_y_from_top))
        for frame, image in zip(shape.frames, shape.to_pngs(palette))
    ]
