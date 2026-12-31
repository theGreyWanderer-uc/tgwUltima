"""Find Savage Empire installs, and what titan reads of them."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from titan._meta import Installation
from titan._stores import guess_roots
from titan.se.game_profile import resolve_savage_directory

SE_RESOURCE_NAMES = {
    "palette": "SEPAL",
    "map": "MAP",
    "lzmap": "LZMAP",
    "chunks": "CHUNKS",
    "maptiles": "MAPTILES.VGA",
    "objtiles": "OBJTILES.VGA",
    "tileindx": "TILEINDX.VGA",
    "masktype": "MASKTYPE.VGA",
    "tileflag": "TILEFLAG",
    "basetile": "BASETILE",
    "animdata": "ANIMDATA",
    "lzobjblk": "LZOBJBLK",
    "lzdngblk": "LZDNGBLK",
    "talk": "TALK.LZC",
    "look": "LOOK.LZC",
    "font": "SAVAGE.FNT",
    "faces": "FACES.LZC",
    "schedule": "SCHEDULE",
    "music": "MUSIC.LZC",
    "savegame": "SAVEGAME",
    "objlist": "SAVEGAME/OBJLIST",
}
"""The game's files relative to ``SAVAGE``; what a launcher adds isn't among them."""

SE_PATH_KINDS = {
    **{key: "install-file" for key in SE_RESOURCE_NAMES},
    "savegame": "save-dir",
    "objlist": "save",
}
"""``[se.paths]`` key -> kind (see :func:`titan._meta.path_kind`)."""


def install_candidates(config: dict) -> list[Path]:
    """Install protocol: the configured folder, then where GOG and people put the game."""
    candidates = []
    base = config.get("se", {}).get("game", {}).get("base")
    if base:
        candidates.append(Path(base).expanduser())
    roots = guess_roots(
        "Program Files (x86)/GOG Galaxy/Games", "GOG Games", "Ultima", ""
    )
    for root in roots:
        candidates.extend(root / name for name in ("The Savage Empire", "SAVAGE"))
        try:
            candidates.extend(
                child
                for child in sorted(root.iterdir())
                if "savage empire" in child.name.casefold() and child.is_dir()
            )
        except OSError:
            continue
    return list(dict.fromkeys(candidates))


def inspect_savage_install(candidate: Path) -> Optional[Path]:
    """The game's folder at *candidate* (``SAVAGE`` or its parent), when its palette, terrain
    and map are there."""
    try:
        root = resolve_savage_directory(candidate).absolute()
        if all((root / name).is_file() for name in ("CHUNKS", "MAPTILES.VGA")) and any(
            (root / name).is_file() for name in ("MAP", "LZMAP")
        ):
            return root
    except (OSError, ValueError):
        pass
    return None


def _resource_paths(root: Path) -> dict[str, Path]:
    return {
        key: root / name
        for key, name in SE_RESOURCE_NAMES.items()
        if ((root / name).is_dir() if key == "savegame" else (root / name).is_file())
    }


def discover_installs(path: Path) -> list[Installation]:
    """Install protocol: the game at *path* (``SAVAGE`` or its parent)."""
    root = inspect_savage_install(path)
    return [Installation("se", root, _resource_paths(root))] if root else []


def install_config(install: Installation) -> dict:
    """Install protocol: ``[se.game]`` base and ``[se.paths]`` relative to it."""
    return {
        "game": {"base": install.root.as_posix()},
        "paths": {
            key: path.relative_to(install.root).as_posix()
            for key, path in install.resources.items()
        },
    }
