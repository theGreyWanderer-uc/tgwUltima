"""The pictures an Ultima VIII flavor has (``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["drawn_shapes", "list_pictures"]

from pathlib import Path
from typing import Mapping, Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PictureSetInfo
from titan._palettes import palette_file
from titan._picture_list import Part, joined, listed_names, picture_set
from titan.archives import open_archive
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Frame, Picture, PictureSet
from titan.u8.container_gump import U8_CONTAINER_GUMP_SHAPES
from titan.u8.palette import U8Palette
from titan.u8.shape import U8Shape
from titan.u8.shape_names import load_u8_shape_names


def _window_names() -> dict[int, str]:
    """The windows by the containers whose usecode opens them."""
    names = load_u8_shape_names()
    things: dict[int, list[str]] = {}
    for shape, window in U8_CONTAINER_GUMP_SHAPES.items():
        things.setdefault(window, []).append(names.get(shape, ""))
    return {window: listed_names(names) for window, names in things.items()}


def _open_pointers(path: Path, colors: Path) -> PictureSet:
    """The one shape whose frames are the mouse pointers."""
    palette = U8Palette.from_file(str(colors))
    shape = U8Shape.from_data(path.read_bytes())
    if not shape.frames:
        raise InvalidDataError(f"{path}: not a shape")

    def part(index: int) -> Part:
        frame = shape.frames[index]
        alone = U8Shape()
        alone.frames.append(frame)

        def draw(given: Optional[ColorTable]) -> list[Frame]:
            (image,) = alone.to_pngs(given or palette)  # type: ignore[arg-type]
            return [Frame(image, (frame.xoff, frame.yoff))]

        return Part("", draw)

    return joined(part(index) for index in range(len(shape.frames)))


def drawn_shapes(path: Path) -> dict[int, tuple[bytes, int]]:
    """The shapes in *path* that show something: number -> its data and how many frames."""
    with open_archive(path) as archive:
        data = {entry.index: archive.read(entry.index) for entry in archive.entries}
    counted = (
        (number, record, U8Shape.count_frames(record))
        for number, record in data.items()
    )
    return {number: (record, frames) for number, record, frames in counted if frames}


def _open(path: Path, colors: Path, names: Mapping[int, str]) -> PictureSet:
    palette = U8Palette.from_file(str(colors))
    data = drawn_shapes(path)

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        shape = U8Shape.from_data(data[number][0])
        images = shape.to_pngs(given or palette)  # type: ignore[arg-type]
        return [
            Frame(image, (frame.xoff, frame.yoff))
            for frame, image in zip(shape.frames, images)
        ]

    pictures = (
        Picture(number, names.get(number, ""), frames)
        for number, (_, frames) in data.items()
    )
    return PictureSet(pictures, draw)


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    colors = palette_file(flavor, config)
    if colors is None or install_of(flavor, config) is None:
        return []
    # An object is called after its class in the game's usecode.
    sets = (
        (
            "objects",
            "Objects and people",
            "U8SHAPES.FLX",
            "sprites",
            load_u8_shape_names,
        ),
        ("windows", "Windows and panels", "U8GUMPS.FLX", "gumps", _window_names),
    )
    found = [
        picture_set(
            key,
            title,
            path,
            lambda path=path, names=names: _open(path, colors, names()),  # type: ignore[misc]
            palette="effect:normal",
            subject=subject,
        )
        for key, title, file, subject, names in sets
        for path in files(colors.parent, file)
    ]
    found += [
        picture_set(
            "pointers",
            "Mouse pointers",
            path,
            lambda path=path: _open_pointers(path, colors),  # type: ignore[misc]
            palette="effect:normal",
            subject="gumps",
            noun="pointer",
        )
        for path in files(colors.parent, "U8MOUSE.SHP")
    ]
    return found
