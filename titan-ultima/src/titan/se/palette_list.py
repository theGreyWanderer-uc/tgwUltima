"""The palettes a Savage Empire flavor has (``titan._meta.list_palettes`` provider): the one in
play, whose colours move, and those of its menu and story (:mod:`titan.se.palette`)."""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes", "scene_palettes"]

from pathlib import Path
from typing import Callable, Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PaletteInfo
from titan._palettes import cycle_frames, listed, palette_file
from titan.errors import InvalidDataError
from titan.md.palette_list import CYCLING, STEPS
from titan.se.game_profile import resolve_savage_directory
from titan.se.palette import (
    SCENE_PALETTES,
    build_savage_palette,
    read_savage_palettes,
)
from titan.u6.palette import U6Palette

PALETTE_COMMAND = ("se", "palette-export")


def _root(flavor: Flavor, config: dict) -> Optional[Path]:
    install = install_of(flavor, config)
    try:
        return resolve_savage_directory(install.root) if install else None
    except ValueError:
        return None


def _nth(path: Path, number: int) -> U6Palette:
    palettes = read_savage_palettes(path)
    if number >= len(palettes):
        raise InvalidDataError(f"{path}: there is no palette {number}")
    return palettes[number]


def scene_palettes(root: Path) -> dict[str, tuple[Path, Callable[[], U6Palette]]]:
    """Key -> file and reader of each palette of the menu and the story, when their file is
    there."""
    return {
        key: (path, lambda path=path, number=number: _nth(path, number))  # type: ignore[misc]
        for path in files(root, "SAVAGE.PAL")
        for number, key in enumerate(SCENE_PALETTES)
    }


def _game_palette(path: Path) -> PaletteInfo:
    args = {"file": str(path), "index": ""}
    try:
        base = U6Palette.from_file(path)
    except (OSError, ValueError) as error:
        return PaletteInfo(
            "game", "Game palette", args=args, notes=(path.name,), error=str(error)
        )
    steps = (build_savage_palette(base, tick).colors for tick in range(1, STEPS + 1))
    return listed(
        "game",
        "Game palette",
        lambda: base.colors,
        args,
        (path.name,),
        roles={255: "pulses through greys"},
        cycles=CYCLING,
        frames=cycle_frames(base.colors, steps),
    )


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    path = palette_file(flavor, config)
    root = _root(flavor, config)
    found = [_game_palette(path)] if path else []
    scenes = scene_palettes(root) if root else {}
    for number, (key, (file, read)) in enumerate(scenes.items()):
        found.append(
            listed(
                key,
                SCENE_PALETTES[key],
                lambda read=read: read().colors,  # type: ignore[misc]
                {"file": str(file), "index": str(number)},
                (file.name,),
            )
        )
    return found


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    path = _root(flavor, config) or palette_file(flavor, config)
    return {"file": str(path), "index": ""} if path else None
