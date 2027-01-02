"""The music an Akalabeth install has (``titan._meta.list_sounds`` provider). Its sounds aren't
recordings: the program has the computer's speaker beep."""

from __future__ import annotations

__all__ = ["list_sounds"]

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._meta import Flavor, SoundSetInfo
from titan._picture_list import more_files
from titan._sound_list import loose, numbered, sound_set

_SONGS = (
    ("INTRO.MID", "Menu"),
    ("OVER.MID", "The world"),
    ("SHOP.MID", "Adventure Shop"),
    ("LORDBRIT.MID", "Lord British"),
    ("DUNGEON.MID", "Dungeons"),
)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    songs = [
        (path, title) for name, title in _SONGS if (path := file_in(install.root, name))
    ]
    if not songs:
        return []
    return [
        sound_set(
            "music",
            "Music",
            songs[0][0],
            lambda: numbered(
                loose(path, title, path.name.upper(), mt32=False)
                for path, title in songs
            ),
            more_files(len(songs) - 1),
            subject="music",
        )
    ]
