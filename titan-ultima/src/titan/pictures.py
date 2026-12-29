"""Numbered pictures with frames, the same way for every game.

A game's sprites, tiles and gumps come as *picture sets*: the objects of ``SHAPES.VGA``,
the portraits in ``CHARHEAD.GR``, the items of Ultima Online.
:func:`titan._meta.list_pictures` says which sets a flavor has, and opening one gives a
:class:`PictureSet`: what pictures there are, and their frames as images. How a game packs
its pictures, and which tiles make up one object, stays in its own modules.

Each font of a game is a set too, a :class:`Font`: its pictures are its characters, and it
writes texts with them.

Example::

    from titan import _meta

    flavor = _meta.list_flavors("u7bg")[0]
    objects = _meta.list_pictures(flavor)[0].open()
    for picture in objects.pictures[:5]:
        print(picture.index, picture.name, picture.frames)
    objects.frames(150)[0].image.save("150.png")

    export_pictures(objects, Path("out"), [150, 151])
"""

from __future__ import annotations

__all__ = [
    "ColorTable",
    "Font",
    "Frame",
    "Picture",
    "PictureSet",
    "export_pictures",
    "font_sheet",
    "frame_sheet",
]

import csv
import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

from PIL import Image

from titan.errors import InvalidDataError, TitanError

RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Frame:
    """One frame, drawn."""

    image: Image.Image
    """RGBA, transparent where the game shows what's behind."""
    anchor: Optional[tuple[int, int]] = None
    """The pixel the game puts on the thing's place, from the top left (it may lie outside
    the image); ``None`` when the game has no such point. Frames of one picture line up at it."""
    name: str = ""
    """What the game calls this frame where that isn't the picture's name (U7's foods)."""


@dataclass(frozen=True)
class Picture:
    """One picture of a set; empty slots aren't listed."""

    index: int
    """The game's own number for it."""
    name: str = ""
    frames: int = 1
    note: str = ""
    """What is special about it: the mod it's from."""


class ColorTable:
    """Colours as a :class:`titan.protocols.Palette`, such as those of a
    :class:`titan._meta.PaletteInfo`: 256 or, for EGA and CGA, 16 and 4."""

    def __init__(self, colors: Sequence[RGB]) -> None:
        self.colors: Sequence[RGB] = tuple(colors)

    def to_flat_rgb(self) -> bytes:
        return bytes(part for color in self.colors for part in color)

    def to_pil_image(self, swatch_size: int = 16) -> Image.Image:
        """A square for each colour, 16 in a row."""
        width = min(16, len(self.colors))
        size = (width, len(self.colors) // width)
        image = Image.frombytes("RGB", size, self.to_flat_rgb())
        size = (size[0] * swatch_size, size[1] * swatch_size)
        return image.resize(size, Image.Resampling.NEAREST)


class PictureSet:
    """Pictures that belong together, ready to draw. Everything it needs is read when it's
    opened or for the picture asked for, so no file stays open."""

    def __init__(
        self,
        pictures: Iterable[Picture],
        draw: Callable[[int, Optional[ColorTable]], list[Frame]],
    ) -> None:
        self.pictures: tuple[Picture, ...] = tuple(pictures)
        self._by_index = {picture.index: picture for picture in self.pictures}
        self._draw = draw

    def __len__(self) -> int:
        return len(self.pictures)

    def __contains__(self, index: object) -> bool:
        return index in self._by_index

    def picture(self, index: int) -> Picture:
        """The picture numbered *index*; ``IndexError`` when there is none."""
        try:
            return self._by_index[index]
        except KeyError:
            raise IndexError(f"there is no picture {index}") from None

    def frames(self, index: int, palette: Optional[ColorTable] = None) -> list[Frame]:
        """Picture *index*'s frames, in the game's own colours or in *palette*'s where
        the set is drawn with one. ``IndexError`` when there is no such picture,
        ``InvalidDataError`` for a damaged one."""
        self.picture(index)
        try:
            return self._draw(index, palette)
        except TitanError:
            raise
        except (zlib.error, struct.error, IndexError, ValueError) as error:
            raise InvalidDataError(f"picture {index} is damaged ({error})") from error


class Font(PictureSet):
    """A font: each picture is a character, of one frame, and its number is the character's
    code. That is the one of ASCII or Unicode, or what the game has in the place of that
    letter: a rune, a pointing hand. A frame's anchor is the start of the character on the
    line it's written on."""

    def __init__(
        self,
        pictures: Iterable[Picture],
        draw: Callable[[int, Optional[ColorTable]], list[Frame]],
        *,
        height: int,
        advance: Callable[[int], int],
        space: int,
    ) -> None:
        super().__init__(pictures, draw)
        self.height = height
        """How many pixels one line is below the one before."""
        self.space = space
        """The room left for a character the font doesn't have; often that is the space."""
        self._advance = advance
        # Above 127 a game's codes needn't be those of Unicode; the names say.
        self._codes = {p.name: p.index for p in self.pictures if len(p.name) == 1}

    def code(self, character: str) -> int:
        """The number *character* has in this font, if it has it."""
        return self._codes.get(character, ord(character))

    def advance(self, code: int) -> int:
        """How many pixels after the character *code* the next one starts."""
        return self._advance(code) if code in self else self.space

    def write(self, text: str, palette: Optional[ColorTable] = None) -> Image.Image:
        """*text* in this font, as large as it needs to be, on a transparent ground."""
        drawn: dict[int, Frame] = {}
        placed: list[tuple[Image.Image, int, int]] = []
        wide = 1
        lines = text.splitlines() or [""]
        for number, line in enumerate(lines):
            start = 0
            for code in map(self.code, line):
                if code in self:
                    if code not in drawn:
                        drawn[code] = self.frames(code, palette)[0]
                    frame = drawn[code]
                    x, y = frame.anchor or (0, 0)
                    placed.append((frame.image, start - x, number * self.height - y))
                start += self.advance(code)
            wide = max(wide, start)
        left = min((x for _, x, _ in placed), default=0)
        top = min((y for *_, y in placed), default=0)
        right = max((x + image.width for image, x, _ in placed), default=wide)
        bottom = max((y + image.height for image, _, y in placed), default=self.height)
        written = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)))
        for image, x, y in placed:
            written.alpha_composite(image, (x - left, y - top))
        return written


def font_sheet(
    font: Font,
    codes: Optional[Iterable[int]] = None,
    palette: Optional[ColorTable] = None,
    gap: int = 1,
    report: Optional[Callable[[Picture, InvalidDataError], None]] = None,
) -> tuple[Image.Image, dict[int, tuple[int, int, Frame]]]:
    """The characters *codes* (all for ``None``) in one image, in rows of 16 or, if there are
    many, about as wide as high; and where each one's top left corner is. *report* gets the
    damaged ones instead of an exception."""
    drawn: dict[int, Frame] = {}
    for code in [p.index for p in font.pictures] if codes is None else codes:
        try:
            drawn[code] = font.frames(code, palette)[0]
        except InvalidDataError as error:
            if report is None:
                raise
            report(font.picture(code), error)
    width = max((frame.image.width for frame in drawn.values()), default=0) + gap
    height = max((frame.image.height for frame in drawn.values()), default=0) + gap
    columns = max(16, math.isqrt(len(drawn)))
    rows = math.ceil(len(drawn) / columns)
    columns = min(columns, max(1, len(drawn)))
    size = (max(1, columns * width - gap), max(1, rows * height - gap))
    sheet = Image.new("RGBA", size)
    places = {}
    for number, (code, frame) in enumerate(drawn.items()):
        row, column = divmod(number, columns)
        places[code] = (column * width, row * height, frame)
        sheet.paste(frame.image, places[code][:2])
    return sheet, places


def frame_sheet(frames: Sequence[Frame], gap: int = 1) -> Image.Image:
    """The *frames* in one image, row by row in a grid about as wide as high. Every cell
    has the same size, with the frames' anchors on the same spot."""
    anchors = [frame.anchor or (0, 0) for frame in frames]
    left = max(x for x, _y in anchors)
    top = max(y for _x, y in anchors)
    width = left + max(f.image.width - x for f, (x, _y) in zip(frames, anchors))
    height = top + max(f.image.height - y for f, (_x, y) in zip(frames, anchors))
    columns = math.ceil(math.sqrt(len(frames) * height / width))
    columns = max(1, min(len(frames), columns))
    rows = math.ceil(len(frames) / columns)
    sheet = Image.new(
        "RGBA", (columns * (width + gap) - gap, rows * (height + gap) - gap)
    )
    for number, (frame, (x, y)) in enumerate(zip(frames, anchors)):
        row, column = divmod(number, columns)
        place = (column * (width + gap) + left - x, row * (height + gap) + top - y)
        sheet.paste(frame.image, place)
    return sheet


def export_pictures(
    pictures: PictureSet,
    folder: Path,
    indices: Optional[Iterable[int]] = None,
    *,
    palette: Optional[ColorTable] = None,
    sheet: bool = False,
    scale: int = 1,
    report: Optional[Callable[[Picture, InvalidDataError], None]] = None,
) -> list[Path]:
    """Write pictures *indices* (all of them for ``None``) into *folder* as PNG: one file
    per frame (``0150_00.png``), or with *sheet* one per picture (``0150.png``), each pixel
    *scale* times as large. ``pictures.csv`` lists them with their names and anchors.

    A :class:`Font`'s characters are files of their own (``0065.png``), or with *sheet* all
    in one (``font.png``); the table has where each is on that, and how far on the next
    character starts.

    A damaged picture raises ``InvalidDataError``; with *report*, that gets it and the rest
    is still written. Returns the files written.
    """
    chosen = (
        pictures.pictures
        if indices is None
        else [pictures.picture(index) for index in indices]
    )
    if isinstance(pictures, Font):
        return _export_font(pictures, folder, chosen, palette, sheet, scale, report)
    digits = max(4, len(str(max((p.index for p in pictures.pictures), default=0))))
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    rows: list[tuple[object, ...]] = []
    columns = (
        "file",
        "number",
        "frame",
        "name",
        "width",
        "height",
        "anchor_x",
        "anchor_y",
    )
    for picture in chosen:
        try:
            frames = pictures.frames(picture.index, palette)
        except InvalidDataError as error:
            if report is None:
                raise
            report(picture, error)
            continue
        stem = f"{picture.index:0{digits}d}"
        images = [frame_sheet(frames)] if sheet else [frame.image for frame in frames]
        places = max(2, len(str(len(images) - 1)))
        for number, image in enumerate(images):
            end = "" if sheet else f"_{number:0{places}d}"
            path = folder / f"{stem}{end}.png"
            image = _enlarged(image, scale)
            image.save(path)
            written.append(path)
            frame = Frame(image) if sheet else frames[number]
            x, y = frame.anchor or ("", "")
            rows.append(
                (path.name, picture.index, "" if sheet else number)
                + (frame.name or picture.name, frame.image.width, frame.image.height, x, y)
            )  # fmt: skip
    return written + _write_table(folder, columns, rows)


def _enlarged(image: Image.Image, scale: int) -> Image.Image:
    if scale == 1:
        return image
    size = (image.width * scale, image.height * scale)
    return image.resize(size, Image.Resampling.NEAREST)


def _write_table(
    folder: Path, columns: Sequence[str], rows: Sequence[Sequence[object]]
) -> list[Path]:
    """``pictures.csv``, unless it would be empty."""
    if not rows:
        return []
    table = folder / "pictures.csv"
    with table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)
    return [table]


def _export_font(
    font: Font,
    folder: Path,
    chosen: Sequence[Picture],
    palette: Optional[ColorTable],
    sheet: bool,
    scale: int,
    report: Optional[Callable[[Picture, InvalidDataError], None]],
) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    columns = ("file", "number", "name", "x", "y", "width", "height")
    columns += ("anchor_x", "anchor_y", "advance")
    codes = [picture.index for picture in chosen]
    image, places = font_sheet(font, codes, palette, report=report)
    if not places:
        return []
    written = []
    if sheet:
        written.append(folder / "font.png")
        _enlarged(image, scale).save(written[0])
    digits = max(4, len(str(max(places))))
    rows: list[tuple[object, ...]] = []
    for code, (x, y, frame) in places.items():
        if not sheet:
            x = y = 0
            written.append(folder / f"{code:0{digits}d}.png")
            _enlarged(frame.image, scale).save(written[-1])
        anchor = frame.anchor or (0, 0)
        name = written[-1].name
        rows.append(
            (name, code, font.picture(code).name, x, y, *frame.image.size)
            + (*anchor, font.advance(code))
        )
    return written + _write_table(folder, columns, rows)
