"""The archives an Ultima VIII flavor has (``titan._meta.list_archives`` provider): the
Flex files in the ``STATIC``, ``USECODE`` and ``SOUND`` folders of its language."""

from __future__ import annotations

__all__ = ["list_archives"]

import re
from pathlib import Path

from titan._archive_list import child, files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_ABOUT = {
    "U8SHAPES.FLX": "Sprites",
    "U8GUMPS.FLX": "Windows and panels",
    "U8FONTS.FLX": "Fonts",
    "GLOB.FLX": "Globs: groups of map objects",
    "SOUND.FLX": "Sound effects",
    "MUSIC.FLX": "Music",
    "EUSECODE.FLX": "Usecode",
    "FUSECODE.FLX": "Usecode, French",
    "GUSECODE.FLX": "Usecode, German",
}


def _about(path: Path) -> str:
    if re.fullmatch(r"[a-z]\d+\.flx", path.name, re.IGNORECASE):
        return "Speech"
    return _ABOUT.get(path.name.upper(), "")


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    static = next(
        (
            path.parent
            for key, path in install.resources.items()
            if path.parent.name.casefold() == "static"
        ),
        install.root,
    )
    usecode = install.resources.get("usecode")
    folders = [
        static,
        usecode.parent if usecode else child(static.parent, "usecode"),
        child(static.parent, "sound"),
    ]
    paths = [path for folder in folders for path in files(folder, "*.flx")]
    return listed(dict.fromkeys(paths), install.root, _about)
