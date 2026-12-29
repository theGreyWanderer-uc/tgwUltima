"""The sounds and music an Ultima Online client has (``titan._meta.list_sounds``
provider): the effects in one archive, and the songs as MP3 files that ``Config.txt``
numbers."""

from __future__ import annotations

__all__ = ["list_sounds"]

from pathlib import Path
from typing import Callable, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import Clip, clip_set, loose, sound_set
from titan.audio import SoundFile, SoundSet
from titan.errors import InvalidDataError
from titan.uo.indexed import UOIndexedFile, UOIndexEntry
from titan.uo.sound import UOSoundDecoder
from titan.uo.uop import UOPArchive

_SLOTS = 0x10000


def _open_effects(path: Path, index: Optional[Path]) -> SoundSet:
    readers: dict[int, Callable[[], bytes]] = {}
    if index:
        for number, entry in UOIndexedFile.from_mul_idx(path, index).entries.items():
            readers[number] = lambda entry=entry: entry.data  # type: ignore[misc]
    else:
        archive = UOPArchive(path)
        folder = f"build/{path.stem.lower()}"
        for number, found in archive.numbered(folder, ".dat", _SLOTS).items():
            readers[number] = lambda found=found: archive.read_entry(found)  # type: ignore[misc]

    def clip(number: int) -> Optional[Clip]:
        def read(_gm: bool) -> SoundFile:
            sound = UOSoundDecoder.decode(UOIndexEntry(number, readers[number]()))
            if sound is None:
                raise InvalidDataError(f"sound {number} is empty")
            return SoundFile(sound.to_wav(), "wav")

        try:
            sound = UOSoundDecoder.decode(UOIndexEntry(number, readers[number]()))
        except InvalidDataError:
            return Clip(read)
        return Clip(read, sound.name, sound.seconds) if sound else None

    clips = {number: clip(number) for number in readers}
    return clip_set({number: found for number, found in clips.items() if found})


def _open_songs(folder: Path, config: Optional[Path]) -> SoundSet:
    """A line of ``Config.txt`` is ``9 britainpos,loop``. Files it doesn't name follow."""
    paths = {path.stem.casefold(): path for path in files(folder, "*.mp3")}
    clips: dict[int, Clip] = {}
    named = set()
    text = config.read_text(encoding="latin-1") if config else ""
    for line in text.splitlines():
        number, _space, rest = line.strip().partition(" ")
        name = rest.partition(",")[0].strip().casefold()
        if number.isdigit() and name in paths:
            clips[int(number)] = loose(paths[name], paths[name].stem)
            named.add(name)
    start = max(clips, default=-1) + 1
    others = [path for name, path in paths.items() if name not in named]
    clips.update(
        (start + n, loose(path, path.stem, "The client's list doesn't name it"))
        for n, path in enumerate(others)
    )
    return clip_set(clips)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    archives: list[tuple[Path, Optional[Path]]] = [
        (path, None) for path in files(root, "soundLegacyMUL.uop")
    ]
    if not archives:
        archives += zip(files(root, "sound.mul"), files(root, "soundidx.mul"))
    found = [
        sound_set(
            "effects",
            "Sound effects",
            path,
            lambda path=path, index=index: _open_effects(path, index),  # type: ignore[misc]
        )
        for path, index in archives
    ]
    folder = child(child(root, "Music"), "Digital")
    songs = files(folder, "*.mp3")
    if folder and songs:
        names = next(iter(files(folder, "Config.txt")), None)
        found.append(
            sound_set(
                "music",
                "Music",
                songs[0],
                lambda: _open_songs(folder, names),
                f"And {len(songs) - 1} more files" if len(songs) > 1 else "",
                subject="music",
            )
        )
    return found
