"""The sounds and music an Ultima V: Lazarus install has (``titan._meta.list_sounds``
provider): those in the tanks of Dungeon Siege and of Lazarus, by the folder they are in.

They have names and no numbers, so a set numbers its own from 0, by name.
"""

from __future__ import annotations

__all__ = ["list_sounds"]

from pathlib import Path
from typing import Mapping

from titan._archive_list import install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import AUDIO_FILES, Clip, numbered, sound_set
from titan.audio import SoundFile, SoundSet, file_seconds
from titan.dungeon_siege.tank import TankSet
from titan.u5laz.lazarus import own_tanks

_TANKS = ("sound", "voices", "britannia_sound", "lazarus_sound")
"""The tanks with sounds."""
_FOLDER = "sound/"
_SETS = (
    ("effects", "Sound effects", "effects", "sounds", ""),
    ("speech", "Speech", "voices", "sounds", "recording"),
    ("music", "Music", "music", "music", ""),
)


def _open(tanks: Mapping[str, Path], folder: str) -> SoundSet:
    own = own_tanks(tanks)

    def read(path: str) -> SoundFile:
        return SoundFile(files.read(path), path.rpartition(".")[2])

    with TankSet(tanks.values()) as files:  # read again when a sound is asked for
        paths = sorted(
            (
                path
                for path in files
                if path.startswith(f"{_FOLDER}{folder}/") and path.endswith(AUDIO_FILES)
            ),
            key=lambda path: (path.rpartition("/")[2], path),
        )
        lengths = {path: file_seconds(read(path)) for path in paths}

    def clip(path: str) -> Clip:
        tank = files.owner(path)
        note = "From Lazarus" if tank and tank.path in own else ""
        name = path.rpartition("/")[2][:-4]
        return Clip(lambda _gm: read(path), name, lengths[path], note)

    return numbered(clip(path) for path in paths)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    tanks = {
        name: install.resources[name]
        for name in _TANKS
        if install and name in install.resources and install.resources[name].is_file()
    }
    if not tanks:
        return []
    first, *more = tanks.values()
    note = f"And {len(more)} more tanks" if more else ""
    return [
        sound_set(
            key,
            title,
            first,
            lambda folder=folder: _open(tanks, folder),  # type: ignore[misc]
            note,
            subject=subject,
            noun=noun,
        )
        for key, title, folder, subject, noun in _SETS
    ]
