"""The saved game of Akalabeth, ``PLAYER.U0``: 124 bytes, and always one.

It has the character and the lucky number that the world and the dungeons are made of
(:mod:`titan.akalabeth.land`), not the world itself. The game from GOG writes it into
``cloud_saves`` (:data:`titan._files.GOG_SAVES`). One can only save above ground.
"""

from __future__ import annotations

__all__ = [
    "CHARACTER",
    "OWNED",
    "Player",
    "list_saves",
    "lucky_number",
    "read_player",
    "resolve_save",
    "saved_game",
]

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from titan._early_install import file_in
from titan._files import GOG_SAVES, case_insensitive_child
from titan._meta import SaveInfo
from titan.akalabeth.land import LUCKY_NUMBER
from titan.errors import InvalidDataError

SAVE = "PLAYER.U0"
CHARACTER = ("hit points", "strength", "dexterity", "stamina", "wisdom", "gold")
OWNED = ("food", "rapier", "axe", "shield", "bow and arrow", "magic amulet")
"""What a character can have, in the order of the game's own lists."""
_SAVED = struct.Struct("<6i6i24sc3x12i")


@dataclass(frozen=True)
class Player:
    """What the saved game says."""

    name: str
    """``""`` until Lord British has asked for it."""
    mage: bool
    """Not a fighter."""
    character: Mapping[str, int]
    """By the names in :data:`CHARACTER`."""
    owned: Mapping[str, int]
    """How many of each of :data:`OWNED`."""
    lucky: int
    level_of_play: int
    """From 1 to 10: how much monsters can take."""
    place: tuple[int, int]
    """Where in the world: x and y."""
    quest: int
    """The number of the monster Lord British wants dead; 0 before the first."""
    quest_done: bool


def read_player(path: Path) -> Player:
    """The saved game *path*."""
    data = path.read_bytes()
    if len(data) != _SAVED.size:
        raise InvalidDataError(
            f"{path.name} isn't a saved game of Akalabeth: it has {len(data)} bytes, not "
            f"{_SAVED.size}"
        )
    found = _SAVED.unpack(data)
    name, kind = found[12:14]
    lucky, level, x, y, *_, task, visited, _ = found[14:]
    if kind not in (b"F", b"M"):
        raise InvalidDataError(
            f"{path.name} isn't a saved game of Akalabeth: nobody is a fighter or a mage"
        )
    return Player(
        # Before Lord British asks, the program has left anything there.
        name.partition(b"\0")[0].decode("cp437").strip() if visited else "",
        kind == b"M",
        dict(zip(CHARACTER, found[:6])),
        dict(zip(OWNED, found[6:12])),
        lucky,
        level,
        (x, y),
        abs(task) if visited else 0,
        bool(visited) and task < 0,
    )


def _places(root: Path) -> list[Path]:
    """The saved games of the install at *root*, the one the game goes on with first."""
    cloud = case_insensitive_child(root, GOG_SAVES)
    folders = [cloud, root] if cloud is not None and cloud.is_dir() else [root]
    return [path for folder in folders if (path := file_in(folder, SAVE))]


def saved_game(root: Path) -> Optional[Path]:
    """The saved game of the install at *root*, if there is one."""
    return next(iter(_places(root)), None)


def lucky_number(root: Path, save: Optional[Path] = None) -> tuple[int, str]:
    """The number whose world titan shows for the install at *root*, and where it is from, in
    words: that of *save*, else of the saved game, else :data:`LUCKY_NUMBER`."""
    if save is not None:
        return read_player(save).lucky, "from the save"
    if found := saved_game(root):
        try:
            return read_player(found).lucky, "from the saved game"
        except (OSError, InvalidDataError):
            return LUCKY_NUMBER, "as the saved game can't be read"
    return LUCKY_NUMBER, "as there is no saved game"


def list_saves(config: dict) -> list[SaveInfo]:
    base = config.get("akalabeth", {}).get("game", {}).get("base")
    if not base:
        return []
    found = []
    for path in _places(Path(base).expanduser()):
        try:
            name = read_player(path).name
        except (OSError, InvalidDataError):
            name = ""
        found.append(SaveInfo(str(path), path, name, path.stat().st_mtime))
    return found


def resolve_save(value: Optional[str], config: dict) -> Optional[Path]:
    """The save *value* names, by its path or that of the folder it is in; no value means no
    save."""
    if not value:
        return None
    path = Path(value).expanduser()
    return (file_in(path, SAVE) or path) if path.is_dir() else path
