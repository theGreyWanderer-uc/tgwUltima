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
from titan.dungeon_siege.tank import Tank, TankEntry

_TANKS = ("sound", "voices", "britannia_sound", "lazarus_sound")
"""The tanks with sounds, the later ones going over the earlier where they agree on a
name. The last two are the mod's."""
_FOLDER = "sound/"
_SETS = (
    ("effects", "Sound effects", "effects", "sounds", ""),
    ("speech", "Speech", "voices", "sounds", "recording"),
    ("music", "Music", "music", "music", ""),
)


def _open(tanks: Mapping[str, Path], folder: str) -> SoundSet:
    indexes: dict[str, dict[str, TankEntry]] = {}
    priority: dict[str, int] = {}
    owner: dict[str, str] = {}
    lengths: dict[str, float | None] = {}
    for name, path in tanks.items():
        with Tank(path) as tank:
            indexes[name], priority[name] = tank.entries, tank.priority
    for name in sorted(tanks, key=lambda name: priority[name]):
        owner.update(
            (path, name)
            for path in indexes[name]
            if path.startswith(f"{_FOLDER}{folder}/") and path.endswith(AUDIO_FILES)
        )

    def file_of(path: str, tank: Tank) -> SoundFile:
        return SoundFile(tank.read(path), path.rpartition(".")[2])

    for name in tanks:
        with Tank(tanks[name], indexes[name]) as tank:
            for path in (path for path, own in owner.items() if own == name):
                lengths[path] = file_seconds(file_of(path, tank))

    def clip(path: str) -> Clip:
        name = owner[path]

        def read(_gm: bool) -> SoundFile:
            with Tank(tanks[name], indexes[name]) as tank:
                return file_of(path, tank)

        note = "From Lazarus" if name in _TANKS[2:] else ""
        return Clip(read, path.rpartition("/")[2][:-4], lengths[path], note)

    paths = sorted(owner, key=lambda path: (path.rpartition("/")[2], path))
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
