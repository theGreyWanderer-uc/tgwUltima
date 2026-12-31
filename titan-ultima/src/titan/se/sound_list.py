"""The music a Savage Empire install has (``titan._meta.list_sounds`` provider). Its sounds
aren't recordings: they are played on the music device."""

from __future__ import annotations

__all__ = ["list_sounds"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import clip_set, song, sound_set
from titan.archives import open_archive
from titan.audio import SoundSet
from titan.errors import InvalidDataError
from titan.midi import Song, Timbres, read_patch_timbres
from titan.se.game_profile import resolve_savage_directory


def _title(data: bytes) -> str:
    try:
        return " ".join(Song.from_bytes(data).title.split())
    except InvalidDataError:
        return ""


def _open(path: Path, timbre_file: Optional[Path]) -> SoundSet:
    timbres: Timbres = {}
    if timbre_file:
        with open_archive(timbre_file) as archive:
            timbres = read_patch_timbres(archive.read(0))
    with open_archive(path) as archive:
        songs = {entry.index: archive.read(entry.index) for entry in archive.entries}
    return clip_set(
        {
            number: song(data, _title(data), timbres=timbres)
            for number, data in songs.items()
            if data[:4] == b"MThd"
        }
    )


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        folder = resolve_savage_directory(install.root)
    except ValueError:
        return []
    timbres = next(iter(files(folder, "SAVAGE.TIM")), None)
    return [
        sound_set(
            "music",
            "Music",
            path,
            lambda path=path: _open(path, timbres),  # type: ignore[misc]
            subject="music",
            mt32=True,
        )
        for path in files(folder, "MUSIC.LZC")
    ]
