"""The fonts of Ultima V: Lazarus (a ``titan._meta.list_pictures`` provider): Dungeon Siege's
and the mod's. ``ui/fonts`` declares each with its texture, the height of a line and the first
character; the characters lie in rows on the texture
(:mod:`titan.dungeon_siege.font_remaster`)."""

from __future__ import annotations

__all__ = ["list_fonts"]

import re
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image

from titan._archive_list import install_of
from titan._font_list import font_set, make_font
from titan._meta import Flavor, PictureSetInfo
from titan._placed_list import titled
from titan.dungeon_siege.font_remaster import cut_stock_font
from titan.dungeon_siege.gas import GasSection, parse_gas
from titan.dungeon_siege.tank import TankSet
from titan.errors import InvalidDataError, TitanError
from titan.pictures import ColorTable, Font, Frame

_TANKS = ("logic", "objects", "britannia_logic", "lazarus_logic")
_TANKS += ("britannia_art", "lazarus_art")
_FOLDER, _TEXTURES = "ui/fonts/", "art/bitmaps/gui/fonts/"
_NAME = re.compile(r"^(?:b_gui_fnt_|font_)?(\d+)p[_-](.+)$", re.IGNORECASE)


def _texture(block: GasSection) -> str:
    return f"{_TEXTURES}{block.get('texture').lower()}.raw"


def _open(files: TankSet, block: GasSection) -> Font:
    try:
        first, end = int(block.get("startrange", "32")), block.get("endrange")
        font = cut_stock_font(
            files.read(_texture(block)),
            block.get("texture"),
            first_char=first,
            line_height=int(block.get("height")),
            end=int(end) if end else None,
        )
    except ValueError as error:
        raise InvalidDataError(f"{block.name}: {error}") from error
    widths = {code: cell.shape[1] for code, (_, _, cell) in font.cells.items()}

    def draw(code: int, _palette: Optional[ColorTable]) -> Frame:
        return Frame(Image.fromarray(font.cells[code][2].copy(), "RGBA"))

    return make_font(
        font.cells,
        draw,
        widths.__getitem__,
        height=font.height,
        space=widths.get(32, max(1, font.height // 3)),
        encoding="cp1252",
    )


def _declared(files: TankSet) -> Iterable[tuple[str, GasSection]]:
    """The fonts whose texture is there, by name."""
    found: dict[str, tuple[str, GasSection]] = {}
    for path in sorted(files):
        if path.startswith(_FOLDER) and path.endswith(".gas"):
            for block in parse_gas(files.read(path)).sections(type="font"):
                if block.get("texture") and _texture(block) in files:
                    found[block.name.lower()] = path, block
    return [found[name] for name in sorted(found)]


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    paths = [
        install.resources[name]
        for name in _TANKS
        if install and name in install.resources and install.resources[name].is_file()
    ]
    if not paths:
        return []
    fonts = []
    try:
        with TankSet(paths) as files:
            for _, block in _declared(files):
                named = _NAME.match(block.name)
                points, name = named.groups() if named else ("", block.name)
                tank = files.owner(_texture(block))
                assert tank is not None
                fonts.append(
                    font_set(
                        f"{name}-{points}".lower() if points else name.lower(),
                        f"{titled(name)}, {points} points" if points else titled(name),
                        Path(tank.path),
                        lambda block=block: _open(files, block),  # type: ignore[misc]
                        block.get("texture"),
                    )
                )
    except (OSError, TitanError):
        return []
    return fonts
