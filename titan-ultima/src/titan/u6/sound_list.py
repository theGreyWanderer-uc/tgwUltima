"""The music an Ultima VI install has (``titan._meta.list_sounds`` provider). Its sounds
aren't recordings: the program makes them."""

from __future__ import annotations

__all__ = ["list_sounds"]

from pathlib import Path

from titan._archive_list import files, install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import Clip, numbered, song, sound_set
from titan.audio import SoundFile, SoundSet
from titan.errors import InvalidDataError
from titan.u6.lzw import U6Lzw
from titan.u6.music import U6_SONGS, midi_voices, song_to_midi


def _open(paths: list[Path], voices_file: Path | None) -> SoundSet:
    text = voices_file.read_text(encoding="latin-1") if voices_file else ""
    voices = midi_voices(text)

    def clip(path: Path) -> Clip:
        title = U6_SONGS.get(path.name.upper(), path.name)
        try:
            midi = song_to_midi(U6Lzw.decompress_file(path), voices.get(title, ()))
        except (InvalidDataError, IndexError, ValueError) as error:
            problem = InvalidDataError(f"{path.name}: {error}")

            def fail(_gm: bool) -> SoundFile:
                raise problem

            return Clip(fail, title, None, path.name)
        return song(midi, title, path.name)

    return numbered(clip(path) for path in paths)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    order = list(U6_SONGS)
    paths = sorted(
        files(install.root, *order), key=lambda p: order.index(p.name.upper())
    )
    if not paths:
        return []
    voices = next(iter(files(install.root, "MIDI.DAT")), None)
    return [
        sound_set(
            "music",
            "Music",
            paths[0],
            lambda: _open(paths, voices),
            f"And {len(paths) - 1} more files" if len(paths) > 1 else "",
            "The AdLib notes, with the instruments MIDI.DAT gives an MT-32"
            if voices
            else "",
            subject="music",
            mt32=True,
        )
    ]
