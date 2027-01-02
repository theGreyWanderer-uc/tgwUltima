"""The archives a Savage Empire flavor has (``titan._meta.list_archives`` provider): libraries
that start with their own size. Several hold a single entry."""

from __future__ import annotations

__all__ = ["list_archives"]

import re
from pathlib import Path

from titan._archive_list import files, install_of, listed
from titan._meta import ArchiveInfo, Flavor
from titan.se.game_profile import resolve_savage_directory

_ABOUT = {
    "TALK.LZC": "Conversations",
    "LOOK.LZC": "Object names",
    "FACES.LZC": "Portraits",
    "SAVAGE.FNT": "Font",
    "SYSTEM.LZC": "Font and other parts of the program",
    "MUSIC.LZC": "Music",
    "MAPTILES.VGA": "Tiles",
    "MASKTYPE.VGA": "Tile masks",
    "SECURSOR.PTR": "Mouse pointers",
    "SCREEN.LZC": "The screen around the map",
    "BKGRND.LZC": "Backgrounds of portraits",
    "TITLE.LZC": "Title sequence",
    "INTRO.LZC": "Introduction",
    "CREATE.LZC": "Menu, creating a character, credits",
    "ENDGAME.LZC": "Ending",
    "SAVAGE.PAL": "Palettes of the story",
    "LZMAP": "Map",
    "LZOBJBLK": "Objects on the map",
    "LZDNGBLK": "Objects underground, and the people",
    "SAVAGE.TIM": "Music instruments",
    "TM.DRV": "Music driver",
    "SUPERTM.DRV": "Music driver",
    "STRAX.DRV": "Music driver",
}


def _about(path: Path) -> str:
    if re.fullmatch(r"midgame.\.lzc", path.name, re.IGNORECASE):
        return "Scene"
    return _ABOUT.get(path.name.upper(), "")


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    folder = resolve_savage_directory(install.root)
    found = [*files(folder, *_ABOUT), *files(folder)]
    return listed(dict.fromkeys(found), folder, _about)
