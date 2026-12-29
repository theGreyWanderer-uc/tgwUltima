"""The fonts an Ultima VII flavor has (a ``titan._meta.list_pictures`` provider): the shapes of
``FONTS.VGA``, a frame for each character, a mod's over the game's, and those of the main
menu."""

from __future__ import annotations

__all__ = ["list_fonts"]

from functools import partial
from pathlib import Path
from typing import Optional

from titan._font_list import font_set, line_height, make_font
from titan._meta import OWN_PALETTE, Flavor, PictureSetInfo
from titan.archives import open_archive
from titan.errors import InvalidDataError, TitanError
from titan.fonts.presets import FONT_SHAPES
from titan.pictures import ColorTable, Font, Frame
from titan.protocols import Palette
from titan.u7.archive_targets import ArchiveTarget
from titan.u7.palette import U7Palette
from titan.u7.picture_list import (
    MENU_FONTS,
    MENU_PALETTE,
    SI_MENU_PALETTE,
    flavor_target,
    is_font,
    layers,
    patched_from,
)
from titan.u7.shape import U7Shape
from titan.u7.shape_browser import load_palette


def _font(data: bytes, palette: Palette, lead: int = 0) -> Font:
    """The font whose shape is *data*. The game puts its characters *lead* pixels further
    apart than they are wide (closer, where that's negative)."""
    if not is_font(data):
        raise InvalidDataError("this shape isn't a font")
    shape = U7Shape.from_data(data)
    frames = shape.frames

    def draw(code: int, given: Optional[ColorTable]) -> Frame:
        alone = U7Shape()
        alone.frames.append(frames[code])
        (image,) = alone.to_pngs(given or palette)
        return Frame(
            image, (frames[code].hotspot_x_from_left, frames[code].hotspot_y_from_top)
        )

    height = line_height((f.height, f.hotspot_y_from_top) for f in frames)
    # In some fonts the space, and what they lack, is a single pixel.
    codes = [n for n, f in enumerate(frames) if f.width > 1 or f.height > 1]
    return make_font(
        codes,
        draw,
        lambda code: max(0, frames[code].width + lead),
        height=height,
        space=max(1, frames[32].width + lead) if 32 in codes else height // 2,
    )


def _read(path: Path, number: int) -> bytes:
    with open_archive(path) as archive:
        return archive.read(number)


def _numbers(path: Path) -> list[int]:
    """The shapes the file has."""
    try:
        with open_archive(path) as archive:
            return [entry.index for entry in archive.entries]
    except (OSError, TitanError):
        return []


def _open(path: Path, number: int, target: ArchiveTarget) -> Font:
    palette, _ = load_palette(target)
    return _font(
        _read(path, number), palette, FONT_SHAPES.get(number, {}).get("h_lead", 0)
    )


def _open_menu(path: Path, number: int, colors: Path, lead: int) -> Font:
    """*colors* has the menu's palette: Serpent Isle's is among the menu's pictures too."""
    if colors.suffix.casefold() == ".flx":
        palette = U7Palette.from_raw_bytes(_read(path, SI_MENU_PALETTE))
    else:
        palette = U7Palette.from_file(str(colors), palette_index=MENU_PALETTE[1])
    return _font(_read(path, number), palette, lead)


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    target = flavor_target(flavor, config)
    if target is None or target.static is None:
        return []
    game = "bg" if flavor.game_id == "u7bg" else "si"
    where = patched_from(flavor)
    shapes: dict[int, tuple[Path, str]] = {}
    paths, over = layers(target, "FONTS.VGA")
    for path in paths:
        note = where if over and path == paths[-1] else ""
        shapes.update((number, (path, note)) for number in _numbers(path))
    found = [
        font_set(
            f"font-{number}",
            FONT_SHAPES.get(number, {}).get("name", f"Font {number}"),
            path,
            partial(_open, path, number, target),
            f"Shape {number}",
            note,
            FONT_SHAPES.get(number, {}).get("usage", ""),
            palette="slot:0",
        )
        for number, (path, note) in sorted(shapes.items())
    ]
    menu, over = layers(target, "MAINSHP.FLX")
    items = {number: path for path in menu for number in _numbers(path)}
    colors = items.get(SI_MENU_PALETTE)
    if game == "bg":
        colors = next(iter(layers(target, MENU_PALETTE[0])[0][-1:]), None)
    for number, (key, title, lead) in MENU_FONTS[game].items():
        if number in items and colors:
            path = items[number]
            found.append(
                font_set(
                    key,
                    title,
                    path,
                    partial(_open_menu, path, number, colors, lead),
                    f"Shape {number}",
                    where if over and path == menu[-1] else "",
                    palette=OWN_PALETTE,
                )
            )
    if game == "si":
        # Font 0 once more, with a few of its characters drawn otherwise.
        for path in layers(target, "FONT0000.VGA")[0][-1:]:
            found.append(
                font_set(
                    "font0000",
                    "Normal yellow, second version",
                    path,
                    partial(_open, path, 0, target),
                    palette="slot:0",
                )
            )
    return found
