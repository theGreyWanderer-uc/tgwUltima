"""The archives an Ultima IX flavor has (``titan._meta.list_archives`` provider): every
FLX file in its ``static``, ``sound`` and ``runtime`` folders, whatever its extension."""

from __future__ import annotations

__all__ = ["list_archives"]

from pathlib import Path

from titan._archive_list import child, files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_ABOUT = {
    "SAPPEAR.FLX": "3D models",
    "ANIM.FLX": "Animations",
    "BITMAP16.FLX": "Textures (16-bit)",
    "BITMAPC.FLX": "Textures (compressed)",
    "BITMAPSH.FLX": "Textures (paletted)",
    "SDINFO16.FLX": "Texture details (16-bit)",
    "SDINFOC.FLX": "Texture details (compressed)",
    "SDINFO.FLX": "Texture details (paletted)",
    "TEXTURE16.9": "Ground textures (16-bit)",
    "TEXTURE16.14": "Ground textures (16-bit)",
    "TEXTURE8.9": "Ground textures (paletted)",
    "TEXTURE8.14": "Ground textures (paletted)",
    "TEXT.FLX": "Conversation text",
    "BOOKS-EN.FLX": "Books",
    "MISCTEXT.FLX": "Messages",
    "TYPENAME.FLX": "Object type names",
    "TRIGGERS.FLX": "Triggers",
    "ACTIVITY.FLX": "NPC activities",
    "NPC.FLX": "NPCs",
    "AREAS.FLX": "Gameplay areas",
    "SPACES.FLX": "Enclosed spaces",
    "TREEDAT.FLX": "Map partitions",
    "SFX.FLX": "Sound effects",
    "SFXASSOC.FLX": "Sound effect links",
    "SFXCAT.FLX": "Sound effect categories",
    "SFXENV.FLX": "Reverb presets",
    "SFXTMPL.FLX": "Sound effect templates",
    "SPEECH.FLX": "Speech",
    "MUSIC.FLX": "Music",
}
_REPLACED = {"tbrk": "TEXT.FLX", "mbrk": "MISCTEXT.FLX", "tnbrk": "TYPENAME.FLX"}
_DIALECTS = {
    ".vl": "Valley-Speak",
    ".br": "Swedish Chef",
    ".ns": "NewSpeak",
    ".fn": "BrokenFin",
}
"""The joke languages: each has its own copy of three text files."""


def _about(path: Path) -> str:
    replaced = _REPLACED.get(path.stem.casefold())
    dialect = _DIALECTS.get(path.suffix.casefold())
    if replaced and dialect:
        return f"{_ABOUT[replaced]}, {dialect}"
    return _ABOUT.get(path.name.upper(), "")


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    paths = [
        path
        for name in ("static", "sound", "runtime")
        for path in files(child(install.root, name))
    ]
    return [i for i in listed(paths, install.root, _about) if i.format in ("flx", "")]
