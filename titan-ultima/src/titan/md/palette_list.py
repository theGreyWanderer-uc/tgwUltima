"""The palettes a Martian Dreams flavor has (``titan._meta.list_palettes`` provider):
``MDPAL``, the one in play, with the VGA colour cycling of :mod:`titan.md.palette`, and those
of its scenes, which are the palettes of pictures nothing shows (:mod:`titan.u6.palette`).
"""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes", "palette_files"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PaletteCycle, PaletteInfo
from titan._palettes import cycle_frames, listed, palette_file
from titan.md.game_profile import resolve_martian_directory
from titan.md.palette import build_martian_palette
from titan.u6.palette import U6Palette

PALETTE_COMMAND = ("md", "palette-export")
CYCLING = tuple(
    PaletteCycle(start, length)
    for start, length in ((224, 8), (232, 8), (240, 4), (244, 4), (248, 4), (255, 1))
)
STEPS = 16
"""After 16 updates every range and the grey pulse are back where they started."""


def _root(flavor: Flavor, config: dict) -> Optional[Path]:
    install = install_of(flavor, config)
    try:
        return resolve_martian_directory(install.root) if install else None
    except ValueError:
        return None


def palette_files(root: Path) -> dict[str, tuple[Path, str]]:
    """Key -> file and title of each palette the scenes and the menu have, as far as the
    files are there."""
    return {
        key: (path, title)
        for key, name, title in (
            ("title", "STRAX.PAL", "Title sequence, the beginning"),
            ("scenes", "MD_TITLE.PAL", "Menu, introduction and ending"),
        )
        for path in files(root, name)
    }


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    path = palette_file(flavor, config)
    root = _root(flavor, config)
    return (_game_palette(path) if path else []) + [
        listed(
            key,
            title,
            lambda path=path: U6Palette.from_file(path).colors,  # type: ignore[misc]
            {"file": str(path)},
            (path.name,),
        )
        for key, (path, title) in (palette_files(root) if root else {}).items()
    ]


def _game_palette(path: Path) -> list[PaletteInfo]:
    args = {"file": str(path)}
    try:
        base = U6Palette.from_file(path)
    except (OSError, ValueError) as error:
        return [
            PaletteInfo(
                "game", "Game palette", args=args, notes=(path.name,), error=str(error)
            )
        ]
    return [
        listed(
            "game",
            "Game palette",
            lambda: base.colors,
            args,
            (path.name,),
            roles={255: "pulses through greys"},
            cycles=CYCLING,
            # the game's updates count from 1; 0 is the palette as stored
            frames=cycle_frames(
                base.colors,
                (
                    build_martian_palette(base, tick).colors
                    for tick in range(1, STEPS + 1)
                ),
            ),
        )
    ]


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    path = palette_file(flavor, config)
    root = _root(flavor, config)
    if root is None:
        return {"file": str(path)} if path else None
    return {"file": str(root)}
