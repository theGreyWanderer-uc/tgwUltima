"""Saves for DOS games that keep one ``SAVEGAME`` folder (Ultima VI, Savage Empire, Martian Dreams).

The original games have a single save, the folder holding ``OBJLIST``. Copies of it beside it
that keep its name and add to it (``SAVEGAME.001``, ``SAVEGAME - old``) are listed too. The games
from GOG write theirs into ``cloud_saves`` instead (:func:`titan._files.game_file`). A save's
``slot`` is the folder's full path, which the games' save parameters accept.
"""

from __future__ import annotations

__all__ = [
    "copy_save",
    "list_folder_save",
    "next_folder",
    "resolve_folder_save",
    "save_folder",
]

import shutil
from pathlib import Path
from typing import Iterator, Mapping, Optional
from uuid import uuid4

from titan._config import resolve_config_path
from titan._files import GOG_SAVES, case_insensitive_child
from titan._meta import SaveInfo

_COPIES = 999
"""As many as DOS has endings for with three digits."""


def save_folder(config: dict, section: str, inside: str = "") -> Optional[Path]:
    """``[<section>.paths] savegame`` resolved against the base (default ``SAVEGAME``), or
    against the folder *inside* the base that has the game itself."""
    game = config.get(section, {})
    base = game.get("game", {}).get("base")
    value = game.get("paths", {}).get("savegame") or ("SAVEGAME" if base else None)
    folder = resolve_config_path(value, base)
    if inside and base and folder is not None and not folder.is_dir():
        game_folder = case_insensitive_child(Path(base).expanduser(), inside)
        if game_folder is not None:
            return resolve_config_path(value, game_folder)
    return folder


def _beside(folder: Path) -> Iterator[Path]:
    """*folder* and its copies, *folder* first."""
    name = folder.name.casefold()
    try:
        there = [p for p in folder.parent.iterdir() if p.is_dir()]
    except OSError:
        return
    there.sort(key=lambda path: (len(path.name) > len(name), path.name.casefold()))
    yield from (path for path in there if path.name.casefold().startswith(name))


def list_folder_save(config: dict, section: str, inside: str = "") -> list[SaveInfo]:
    """The save the game goes on with first: GOG's, where there is one. *inside* is the folder
    with the game in what a store installs."""
    folder = save_folder(config, section, inside)
    if folder is None:
        return []
    # GOG's folder is beside the game's, which can be one up from the save's (MARTIAN).
    folders = [
        above / GOG_SAVES / folder.relative_to(above)
        for above in folder.parents[:2]
        if above.name.casefold() != GOG_SAVES
    ]
    found = []
    for path in (path for start in (*folders, folder) for path in _beside(start)):
        objlist = case_insensitive_child(path, "OBJLIST")
        if objlist is not None and objlist.is_file():
            of_gog = GOG_SAVES in (above.name.casefold() for above in path.parents)
            name = "GOG cloud save" if of_gog else ""
            found.append(SaveInfo(str(path), path, name, objlist.stat().st_mtime))
    return found


def resolve_folder_save(
    value: Optional[str], config: dict, section: str
) -> Optional[Path]:
    """A save folder path; no value means no save (the game's starting state)."""
    return Path(value).expanduser() if value else None


def next_folder(save: Path) -> Path:
    """The first free name for a copy of *save* beside it: ``SAVEGAME.001``."""
    taken = {path.name.casefold() for path in save.parent.iterdir()}
    for number in range(1, _COPIES + 1):
        name = f"{save.stem}.{number:03}"
        if name.casefold() not in taken:
            return save.with_name(name)
    raise ValueError(f"{save.parent} has {_COPIES} copies of the save already")


def copy_save(files: Mapping[str, bytes], target: Path) -> None:
    """Write *files*, a whole save by their names, into the new folder *target*. It is there
    only once all of them are written and read back."""
    staged = target.with_name(f".{target.name}.{uuid4().hex[:8]}")
    staged.mkdir()
    try:
        for name, data in files.items():
            (staged / name).write_bytes(data)
            if (staged / name).read_bytes() != data:
                raise OSError(f"{name}: not written as it should be")
        if target.exists():
            raise FileExistsError(f"{target} is there already")
        staged.rename(target)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
