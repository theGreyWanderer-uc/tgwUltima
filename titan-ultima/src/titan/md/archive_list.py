"""The archives a Martian Dreams flavor has (``titan._meta.list_archives`` provider):
its libraries, each starting with its own size. Several hold a single entry."""

from __future__ import annotations

__all__ = ["list_archives"]

import re
from pathlib import Path

from titan._archive_list import files, install_of, listed
from titan._meta import ArchiveInfo, Flavor
from titan.md.game_profile import resolve_martian_directory

_ABOUT = {
    "TALK.LZC": "Conversations",
    "MDTEXT.LZC": "Books and signs",
    "LOOK.LZC": "Object names",
    "MDFACES.LZC": "Portraits",
    "FONTS.LZC": "Fonts",
    "MUSIC.LZC": "Music",
    "MDD_MUS.LZC": "Music",
    "STRX_MUS.LZC": "Music",
    "MAPTILES.VGA": "Tiles",
    "MASKTYPE.VGA": "Tile masks",
    "MDCURSOR.PTR": "Mouse pointers",
    "LZMAP": "Map",
    "LZOBJBLK": "Objects on the map",
    "LZDNGBLK": "Objects in the dungeons",
    "SCENETXT.LZC": "Text of the scenes",
    "MD.TIM": "Music instruments",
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
    folder = resolve_martian_directory(install.root)
    found = [*files(folder, *_ABOUT), *files(folder)]
    return listed(dict.fromkeys(found), folder, _about)
