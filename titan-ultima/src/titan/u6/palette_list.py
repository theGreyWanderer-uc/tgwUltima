"""The palettes an Ultima VI flavor has (``titan._meta.list_palettes`` provider):
``U6PAL``, the one in play, the eight of ``PALETTES.INT`` for the menu, the introduction and
creating a character, and the ending's, ``ENDPAL.LBM``.
"""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes", "palette_files"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PaletteCycle, PaletteInfo
from titan._palettes import listed, palette_file
from titan.u6.palette import U6Palette

PALETTE_COMMAND = ("u6", "palette-export")
CYCLING = (PaletteCycle(0xE0, 28),)
"""Entries 0xE0-0xFB cycle in the game (see :mod:`titan.u6.tile`); titan doesn't
model the order or the speed, so there are no frames."""
_SCENES = (
    "Menu and title",
    "Introduction, the living room",
    "Introduction, the storm",
    "Introduction, the circle of stones",
    "Creating a character, the woods",
    "Creating a character, the gypsy",
    "Creating a character, the potion",
    "The rescue from the gargoyles",
)
"""What each palette of ``PALETTES.INT`` is for."""


def palette_files(root: Path) -> dict[str, tuple[Path, int, str]]:
    """Key -> file, number in it and title of each palette the scenes and the menu have,
    as far as the files are there."""
    places = [(f"index:{n}", "PALETTES.INT", n, t) for n, t in enumerate(_SCENES)]
    places.append(("ending", "ENDPAL.LBM", 0, "Ending"))
    return {
        key: (path, number, title)
        for key, name, number, title in places
        for path in files(root, name)
    }


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    game = palette_file(flavor, config)
    found = []
    if game:
        found.append(
            listed(
                "game",
                "Game palette",
                lambda: U6Palette.from_file(game).colors,
                {"file": str(game), "index": ""},
                (game.name,),
                roles={0xFF: "transparent in masked tiles"},
                cycles=CYCLING,
            )
        )
    install = install_of(flavor, config)
    others = palette_files(install.root) if install else {}
    for key, (path, number, title) in others.items():
        found.append(
            listed(
                key,
                title,
                lambda path=path, number=number: (  # type: ignore[misc]
                    U6Palette.from_file(path, number).colors
                ),
                {
                    "file": str(path),
                    "index": str(number) if key.startswith("index:") else "",
                },
                (path.name,),
            )
        )
    return found


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    install = install_of(flavor, config)
    if install is None or not (
        palette_file(flavor, config) or palette_files(install.root)
    ):
        return None
    return {"file": str(install.root), "index": ""}
