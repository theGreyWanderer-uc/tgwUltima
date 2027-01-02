"""Ultima V: Lazarus files: what an install needs, and whether it's the known release.

Lazarus is a total conversion of the first *Dungeon Siege*. It needs the base
game's engine, logic, art, terrain and sound, plus eight tanks (Dungeon Siege's
archive format) of its own: the map and ``lazarus_*`` from Team Lazarus, and
``britannia_*`` from Project Britannia.

A tank's header names it (title and version, UTF-16), so :func:`read_tank`
recognizes one without reading the rest. :func:`verify_install` also hashes the
files whose released contents are known.
"""

from __future__ import annotations

__all__ = [
    "ENGINE_BUILD",
    "GAME_FILES",
    "LAZARUS_FILES",
    "LAZARUS_RELEASE",
    "FileCheck",
    "LazarusReport",
    "TankInfo",
    "own_tanks",
    "read_tank",
    "user_data_folder",
    "verify_install",
]

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from titan._files import sha256_file
from titan._meta import Installation
from titan.errors import InvalidDataError

ENGINE_BUILD = "DS1-1486"
"""The one ``DungeonSiege.exe`` build engine addresses and patches are known for
(FileVersion 1.11.1.1486)."""
LAZARUS_RELEASE = "1.20"
"""The final Lazarus release; its tank headers say ``1.2``."""

GAME_FILES: dict[str, tuple[str, bool]] = {
    "exe": ("DungeonSiege.exe", True),
    "logic": ("Resources/Logic.dsres", True),
    "objects": ("Resources/Objects.dsres", True),
    "terrain": ("Resources/Terrain.dsres", True),
    "sound": ("Resources/Sound.dsres", True),
    "voices": ("Resources/Voices.dsres", True),
    "devlogic": ("Resources/DevLogic.dsres", False),
    "world": ("Maps/World.dsmap", False),
    "mpworld": ("Maps/MpWorld.dsmap", False),
}
"""Resource key -> (path in the Dungeon Siege folder, whether Lazarus needs it).
The campaign maps aren't needed, but show the base game is the full retail one."""

LAZARUS_FILES: dict[str, str] = {
    "map": "Lazarus.dsmap",
    "lazarus_logic": "lazarus_logic.dsres",
    "lazarus_art": "lazarus_art.dsres",
    "lazarus_sound": "lazarus_sound.dsres",
    "lazarus_movies": "lazarus_movies.dsres",
    "britannia_logic": "britannia_logic.dsres",
    "britannia_art": "britannia_art.dsres",
    "britannia_sound": "britannia_sound.dsres",
}
"""Resource key -> file name in the Lazarus folder's ``resources``. All are needed."""


def own_tanks(tanks: Mapping[str, Path]) -> set[Path]:
    """Those of *tanks* (resource key -> path) that are Lazarus's own. The game reads them
    together with Dungeon Siege's, so only the tank a file is in says whose it is."""
    return {path for key, path in tanks.items() if key in LAZARUS_FILES}


KNOWN_SHA256: dict[str, str] = {
    # Dungeon Siege build 1486
    "exe": "c408ef77b39484d8ad82ba17859cf1e60b24d3baf6d429283a52b886d67f33ab",
    "logic": "9ff10eaf12f4bb232d4051da84546b4693d3ed8c0a660b4ea541dbe173a79a95",
    # Lazarus 1.20
    "map": "78a2d32b4eda1c4f0c12afc3ced309e2b1fe1743c708cf0f8c3300ce26ce9f89",
    "lazarus_logic": "30bba747fcdd38a4ffa0c5d2fa7234b5bc33def3e83b7f63db43dce1bbb3b19b",
    "lazarus_art": "7aaa86ebbd7ccc5d0be4f456c14c9c661604400479b44117f647f5b57e9e3d4e",
    "lazarus_sound": "e1ecb9d8c4c07a29837d1a85dd01db69de9e3a9dd13f4eccbd5b11d2e9c58965",
    "lazarus_movies": "3bdf5c6093ab57cda0fdb70c116a50b9ebc5e219c180f90a40da5fb57e8e01b6",
    "britannia_logic": "a97caeb79df4fa5b4576e66010b60d00365cfdbf1ed2045f05c9add13d16937d",
    "britannia_art": "b20e8863a260cd866ed95295cc3655644b693b48b1b2c61a64bc771c1961a85c",
    "britannia_sound": "592b434a1debd2ae2e4a6d1701a44b5ffd994f7f327e12121bdaa6e800236cd3",
}


# --- tank headers ------------------------------------------------------------

_TANK_MAGIC = b"DSigTank"
_VERSION_AT = 0x130
_TITLE_AT = 0x1F8
_AUTHOR_AT = 0x2C0
_HEADER_END = 0x324


@dataclass(frozen=True)
class TankInfo:
    """What a tank's header says about it."""

    title: str
    """``"Ultima V: Lazarus"``, ``"Dungeon Siege Core: Sound Assets"``, ..."""
    version: str
    """The version its builder gave it (``"1.2"``); empty in the base game's tanks."""
    author: str


def read_tank(path: Path) -> TankInfo:
    """Read the header of a tank (``.dsres`` or ``.dsmap``).

    :class:`~titan.errors.InvalidDataError` when the file isn't one.
    """
    with open(path, "rb") as stream:
        header = stream.read(_HEADER_END)
    if not header.startswith(_TANK_MAGIC) or len(header) < _HEADER_END:
        raise InvalidDataError(f"{path}: not a Dungeon Siege tank")

    def text(start: int, end: int) -> str:
        return header[start:end].decode("utf-16-le", "replace").split("\0", 1)[0]

    return TankInfo(
        title=text(_TITLE_AT, _AUTHOR_AT),
        version=text(_VERSION_AT, _TITLE_AT),
        author=text(_AUTHOR_AT, _HEADER_END),
    )


# --- verification --------------------------------------------------------------


@dataclass(frozen=True)
class FileCheck:
    """One file of the install."""

    key: str
    path: Optional[Path]
    required: bool
    status: str
    """``"verified"`` (the known release's contents), ``"unrecognized"`` (readable,
    but other contents), ``"present"`` (readable; titan knows no hash for it),
    ``"missing"`` or ``"invalid"`` (not a tank)."""
    sha256: str = ""
    """Set for files with a known hash."""

    @property
    def ok(self) -> bool:
        return self.status not in ("missing", "invalid") or (
            self.status == "missing" and not self.required
        )


@dataclass(frozen=True)
class LazarusReport:
    """What :func:`verify_install` found."""

    root: Path
    lazarus: Optional[Path]
    version: str
    """The version the Lazarus map's header gives (``"1.2"`` for 1.20)."""
    files: tuple[FileCheck, ...]

    @property
    def complete(self) -> bool:
        """Every needed file is there and readable."""
        return all(item.ok for item in self.files)

    @property
    def engine_build(self) -> str:
        """:data:`ENGINE_BUILD` when ``DungeonSiege.exe`` is exactly that build, else
        ``""``: anything tied to engine addresses must refuse to run."""
        exe = next((item for item in self.files if item.key == "exe"), None)
        return ENGINE_BUILD if exe and exe.status == "verified" else ""

    @property
    def release(self) -> str:
        """:data:`LAZARUS_RELEASE` when all eight tanks are that release's, else ``""``."""
        tanks = [item for item in self.files if item.key in LAZARUS_FILES]
        known = len(tanks) == len(LAZARUS_FILES) and all(
            item.status == "verified" for item in tanks
        )
        return LAZARUS_RELEASE if known else ""


def verify_install(install: Installation) -> LazarusReport:
    """Check every file of *install*, hashing those titan knows (about 550 MB)."""
    needed = {key: required for key, (_, required) in GAME_FILES.items()}
    needed.update(dict.fromkeys(LAZARUS_FILES, True))
    files = []
    for key, required in needed.items():
        path = install.resources.get(key)
        digest = ""
        if path is None:
            status = "missing"
        else:
            status = "present"
            try:
                if key != "exe":
                    read_tank(path)
            except InvalidDataError:
                status = "invalid"
            if status != "invalid" and key in KNOWN_SHA256:
                digest = sha256_file(path)
                known = digest == KNOWN_SHA256[key]
                status = "verified" if known else "unrecognized"
        files.append(FileCheck(key, path, required, status, digest))
    return LazarusReport(
        install.root,
        install.resources.get("lazarus"),
        install.settings.get("version", ""),
        tuple(files),
    )


# --- the player's own files ------------------------------------------------------


def user_data_folder() -> Path:
    """``Documents/Dungeon Siege``: the game's settings, saves, screenshots and logs.

    The game creates it on its first run, so a missing folder means it was never
    started, not that it's broken. Dungeon Siege and Lazarus share it.
    """
    from titan._stores import _registry_values

    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    for values in _registry_values(key):  # Documents can be moved (OneDrive, say)
        documents = values.get("Personal")
        if isinstance(documents, str) and documents:
            return Path(os.path.expandvars(documents)) / "Dungeon Siege"
    return Path.home() / "Documents" / "Dungeon Siege"
