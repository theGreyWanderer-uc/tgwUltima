"""Find Ultima V: Lazarus for ``titan setup`` and front ends.

Lazarus plays on the first Dungeon Siege, so an install is two folders: the
Dungeon Siege folder, which is the root (``[u5laz.game] base``), and the Lazarus
folder (``[u5laz.paths] lazarus``), whose ``resources`` hold its eight tanks. The
second may be inside the first or anywhere else::

    <Dungeon Siege>/u5ll/Lazarus    the U5LL launcher's copy
    <Dungeon Siege>/Lazarus
    C:/Lazarus                      Lazarus's own installer

Dungeon Siege on its own isn't an install of this game. Neither is any folder
called ``Lazarus``: the Lazarus Pascal IDE also installs to ``C:/lazarus``, so
only the tanks count.
"""

from __future__ import annotations

__all__ = [
    "U5LAZ_PATH_KINDS",
    "base_correction",
    "configured_install",
    "discover_installs",
    "find_lazarus",
    "install_candidates",
    "install_config",
]

from pathlib import Path
from typing import Iterable, Optional

from titan import _stores
from titan._config import resolve_config_path
from titan._files import case_insensitive_child
from titan._meta import Installation
from titan.errors import InvalidDataError
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES, read_tank

GAME_ID = "u5laz"
U5LAZ_PATH_KINDS = {"lazarus": "install-dir"}
"""``[u5laz.paths]`` keys (see :func:`titan._meta.path_kind`)."""

_INSIDE_GAME = ("u5ll/Lazarus", "Lazarus")
_GAME_FOLDERS = ("Dungeon Siege 1", "Dungeon Siege")


def _file(directory: Path, name: str) -> Optional[Path]:
    """The file *name* (may have folders) below *directory*, in any letter case."""
    path = directory
    for part in name.split("/"):
        exact = path / part
        if not exact.exists():
            found = case_insensitive_child(path, part) if path.is_dir() else None
            if found is None:
                return None
            exact = found
        path = exact
    return path if path.is_file() else None


def _is_game(path: Path) -> bool:
    return _file(path, GAME_FILES["exe"][0]) is not None


def _is_lazarus(path: Path) -> bool:
    """Whether *path* is a Lazarus folder, complete or not (its map or logic tank)."""
    return any(
        _file(path, f"resources/{LAZARUS_FILES[key]}") is not None
        for key in ("map", "lazarus_logic")
    )


def _installer_folders() -> list[Path]:
    """Where Lazarus's own installer puts it: ``Lazarus`` at the top of a drive."""
    return [Path(f"{drive}:/Lazarus") for drive in _stores.drives()]


def find_lazarus(game: Path) -> Optional[Path]:
    """The Lazarus folder that goes with the Dungeon Siege at *game*: inside it, else
    the installer's default. A complete copy wins over an incomplete one."""
    found = [
        path
        for path in (*(game / name for name in _INSIDE_GAME), *_installer_folders())
        if _is_lazarus(path)
    ]
    complete = (
        path
        for path in found
        if all(_file(path, f"resources/{name}") for name in LAZARUS_FILES.values())
    )
    return next(complete, found[0] if found else None)


def _guessed_games() -> Iterable[Path]:
    roots = _stores.guess_roots(
        "Program Files (x86)/Microsoft Games",
        "Program Files/Microsoft Games",
        "Program Files (x86)/Steam/steamapps/common",
        "SteamLibrary/steamapps/common",
        "GOG Games",
        "Games",
        "",
    )
    return [root / name for root in roots for name in _GAME_FOLDERS]


def _game_for(lazarus: Path) -> Optional[Path]:
    """The Dungeon Siege a Lazarus folder goes with: the one it's in, else the one a
    store records, else one in the usual folders."""
    recorded = (record.path for record in _stores.matching(GAME_ID))
    candidates = (*list(lazarus.parents)[:2], *recorded, *_guessed_games())
    return next((path for path in candidates if _is_game(path)), None)


def _inspect(root: Path, lazarus: Optional[Path]) -> Installation:
    """The install made of these two folders, with whatever is missing as problems."""
    resources: dict[str, Path] = {}
    problems: dict[str, str] = {}
    settings: dict[str, str] = {}
    wanted = [(key, root, name, need) for key, (name, need) in GAME_FILES.items()]
    if lazarus is not None and lazarus.is_dir():
        resources["lazarus"] = lazarus
        wanted += [
            (key, lazarus, f"resources/{name}", True)
            for key, name in LAZARUS_FILES.items()
        ]
    else:
        problems["lazarus"] = "NOT FOUND"
    for key, folder, name, needed in wanted:
        path = _file(folder, name)
        if path is None:
            if needed:
                problems[key] = "NOT FOUND"
            continue
        resources[key] = path
        if key == "exe":
            continue
        try:
            info = read_tank(path)
        except (OSError, InvalidDataError):
            problems[key] = "INVALID: not a readable Dungeon Siege tank"
            continue
        if key == "map" and info.version:
            settings["version"] = info.version
    return Installation(GAME_ID, root, resources, problems, settings)


def install_candidates(config: dict) -> list[Path]:
    """Install protocol: the configured folders, the usual Dungeon Siege folders, then
    the Lazarus installer's."""
    section = config.get("u5laz", {})
    base = section.get("game", {}).get("base")
    configured = [Path(str(base)).expanduser()] if base else []
    lazarus = resolve_config_path(section.get("paths", {}).get("lazarus"), base)
    if lazarus is not None:
        configured.append(lazarus)
    return list(dict.fromkeys([*configured, *_guessed_games(), *_installer_folders()]))


def discover_installs(path: Path) -> list[Installation]:
    """Install protocol: Lazarus at *path*, which may be the Dungeon Siege folder (or
    the folder above it) or the Lazarus folder. ``[]`` for Dungeon Siege without it."""
    path = path.expanduser().absolute()
    try:
        if not path.is_dir():
            return []
        if not _is_game(path):
            folder = path.parent if path.name.casefold() == "resources" else path
            for lazarus in (folder, folder / "Lazarus"):
                if _is_lazarus(lazarus):
                    # Without a Dungeon Siege, its missing files are the problems.
                    return [_inspect(_game_for(lazarus) or lazarus, lazarus)]
        games = [path] if _is_game(path) else filter(_is_game, sorted(path.iterdir()))
        pairs = [(game, find_lazarus(game)) for game in games]
    except OSError:
        return []
    return [_inspect(game, lazarus) for game, lazarus in pairs if lazarus]


def base_correction(install: Installation, config: dict) -> tuple[dict, list[str]]:
    """Install protocol hook: the Lazarus folder goes with the new base."""
    from titan._setup_config import plain_base_correction

    update, messages = plain_base_correction(install, config)
    return (install_config(install) if update else {}), messages


def install_config(install: Installation) -> dict:
    """Install protocol: ``[u5laz.game] base`` (Dungeon Siege) and ``[u5laz.paths]
    lazarus``, relative when it's inside the game folder."""
    section: dict = {"game": {"base": install.root.as_posix()}}
    lazarus = install.resources.get("lazarus")
    if lazarus is not None:
        if lazarus.is_relative_to(install.root):
            lazarus = lazarus.relative_to(install.root)
        section["paths"] = {"lazarus": lazarus.as_posix()}
    return section


def configured_install(config: dict) -> Optional[Installation]:
    """Install protocol hook: the configured pair of folders. A configured Lazarus
    folder is used as is, never swapped for another copy."""
    section = config.get("u5laz", {})
    base = section.get("game", {}).get("base")
    if not base:
        return None
    root = Path(str(base)).expanduser()
    value = section.get("paths", {}).get("lazarus")
    lazarus = resolve_config_path(value, root) if value else find_lazarus(root)
    found = _inspect(root, lazarus)
    return Installation(
        GAME_ID,
        root,
        found.resources,
        found.problems,
        found.settings,
        frozenset({"lazarus"} if value else ()),
    )
