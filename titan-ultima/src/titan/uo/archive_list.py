"""The archives an Ultima Online client has (``titan._meta.list_archives`` provider):
its UOP files. The older ``.mul`` files, with their entries' places in an ``.idx``
beside them, aren't listed."""

from __future__ import annotations

__all__ = ["list_archives"]

import re
from pathlib import Path

from titan._archive_list import files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_ABOUT = {
    "ARTLEGACYMUL.UOP": "Ground tiles and items",
    "GUMPARTLEGACYMUL.UOP": "Windows and panels",
    "SOUNDLEGACYMUL.UOP": "Sounds",
    "ANIMATIONSEQUENCE.UOP": "Which animation each body uses",
    "TILEART.UOP": "Item details",
    "MULTICOLLECTION.UOP": "Houses and boats",
}


def _about(path: Path) -> str:
    facet = re.fullmatch(r"map(\d)(x?)legacymul", path.stem, re.IGNORECASE)
    if facet:
        return f"Facet {facet[1]} terrain" + (" (alternate)" if facet[2] else "")
    if re.fullmatch(r"animationframe\d+", path.stem, re.IGNORECASE):
        return "Animation frames"
    return _ABOUT.get(path.name.upper(), "")


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    return listed(files(install.root, "*.uop"), install.root, _about)
