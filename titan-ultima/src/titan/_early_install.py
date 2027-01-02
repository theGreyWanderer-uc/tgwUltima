"""Finding the installs of Akalabeth and Ultima I to V for DOS, for each game's ``install``
module.

These games are one folder of files with fixed names, though the case of the names differs from
copy to copy, so files are looked up without it.
"""

from __future__ import annotations

__all__ = ["EarlyGame", "file_in"]

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from titan._files import case_insensitive_child
from titan._meta import NOT_FOUND, Installation
from titan._stores import guess_roots


def file_in(root: Path, name: str) -> Optional[Path]:
    """The file *name* of the install at *root*, whatever its case."""
    found = case_insensitive_child(root, name)
    return found if found is not None and found.is_file() else None


@dataclass(frozen=True)
class EarlyGame:
    """How to know one of the games. Its methods are the install protocol of
    :mod:`titan._meta`."""

    game_id: str
    number: str
    """How folder names number it, as a regex: ``"5|v"``."""
    folders: tuple[str, ...]
    """What its folder is usually called."""
    signature: tuple[str, ...]
    """Keys of :attr:`files` that together no other game has."""
    files: Mapping[str, str]
    """Resource name -> file name."""
    called: str = ""
    """What is in its folders' names, as a regex, for a game that isn't called Ultima."""

    def install_candidates(self, config: dict) -> list[Path]:
        candidates = []
        base = config.get(self.game_id, {}).get("game", {}).get("base")
        if base:
            candidates.append(Path(base).expanduser())
        named = re.compile(
            self.called or rf"ultima[\s_-]*(?:{self.number})(?![a-z0-9])"
        )
        for root in guess_roots(
            "Program Files (x86)/GOG Galaxy/Games", "GOG Games", "Ultima", ""
        ):
            candidates += [root / name for name in self.folders]
            try:
                candidates += [
                    child
                    for child in sorted(root.iterdir())
                    if named.search(child.name.casefold()) and child.is_dir()
                ]
            except OSError:
                continue
        return list(dict.fromkeys(candidates))

    def discover_installs(self, path: Path) -> list[Installation]:
        root = path.expanduser().absolute()
        try:
            names = {
                child.name.casefold(): child
                for child in root.iterdir()
                if child.is_file()
            }
        except OSError:
            return []
        found = {
            key: names[name.casefold()]
            for key, name in self.files.items()
            if name.casefold() in names
        }
        if not all(key in found for key in self.signature):
            return []
        problems = {key: NOT_FOUND for key in self.files if key not in found}
        return [Installation(self.game_id, root, found, problems)]

    def install_config(self, install: Installation) -> dict:
        """The base alone: commands find every file from it."""
        return {"game": {"base": install.root.as_posix()}}
