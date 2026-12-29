"""The music a Martian Dreams install has (``titan._meta.list_sounds`` provider). Its
sounds aren't recordings: they are played on the music device."""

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
from titan.md.game_profile import resolve_martian_directory
from titan.midi import Song, Timbres, read_patch_timbres

_SETS = (
    ("music", "Music", "MUSIC.LZC"),
    ("introduction", "Introduction and ending", "MDD_MUS.LZC"),
    ("introduction-more", "Introduction, more", "STRX_MUS.LZC"),
)


def _title(data: bytes) -> str:
    """A song's title, without the version its makers put before it."""
    try:
        title = Song.from_bytes(data).title
    except InvalidDataError:
        return ""
    number, _space, rest = title.partition(" ")
    title = rest if number.replace(".", "").isdigit() else title
    return " ".join(title.split())


def _open(path: Path, timbre_file: Optional[Path], titled: bool) -> SoundSet:
    timbres: Timbres = {}
    if timbre_file:
        with open_archive(timbre_file) as archive:
            timbres = read_patch_timbres(archive.read(0))
    with open_archive(path) as archive:
        songs = {entry.index: archive.read(entry.index) for entry in archive.entries}
    return clip_set(
        {
            number: song(data, _title(data) if titled else "", timbres=timbres)
            for number, data in songs.items()
            if data[:4] == b"MThd"
        }
    )


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    folder = resolve_martian_directory(install.root)
    timbres = next(iter(files(folder, "MD.TIM")), None)
    return [
        sound_set(
            key,
            title,
            path,
            lambda path=path, titled=key == "music": _open(path, timbres, titled),  # type: ignore[misc]
            subject="music",
            mt32=True,
        )
        for key, title, name in _SETS
        for path in files(folder, name)
    ]
