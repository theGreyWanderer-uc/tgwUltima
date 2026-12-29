"""What the games' sound lists share.

Each game's ``sound_list`` module (a ``titan._meta.list_sounds`` provider) says which sets
of sounds, speech and music an install has and how to open them; these helpers build them.
"""

from __future__ import annotations

__all__ = [
    "AUDIO_FILES",
    "Clip",
    "clip_set",
    "loose",
    "numbered",
    "song",
    "sound_set",
    "voc",
]

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

from titan._meta import SoundSetInfo
from titan.audio import Sound, SoundFile, SoundSet, file_seconds, wav_file
from titan.errors import InvalidDataError, TitanError
from titan.midi import Song, Timbres, to_general_midi
from titan.music import XMIDIConverter

_NOUNS = {"sounds": "sound", "music": "song"}
AUDIO_FILES = (".wav", ".voc", ".ogg", ".mp3", ".mid", ".xmi")
"""The files :func:`loose` can play."""


def sound_set(
    key: str,
    title: str,
    path: Path,
    load: Callable[[], SoundSet],
    *notes: str,
    subject: str = "sounds",
    noun: str = "",
    mt32: bool = False,
) -> SoundSetInfo:
    """The set *key* found in *path*, for the export command every game has for *subject*
    (:data:`titan._meta.SOUND_COMMANDS`)."""
    args = {"sound_set": key, "numbers": ""}
    if subject == "music":
        # Files that sound right when they're opened.
        args["gm"] = "true" if mt32 else ""
    return SoundSetInfo(
        key,
        title,
        path,
        load,
        subject=subject,
        noun=noun or _NOUNS[subject],
        mt32=mt32,
        args=args,
        notes=(path.name, *filter(None, notes)),
    )


@dataclass(frozen=True)
class Clip:
    """One sound before it has a number: how to get it, as :meth:`SoundSet.read` does."""

    read: Callable[[bool], SoundFile]
    name: str = ""
    seconds: Optional[float] = None
    note: str = ""


def clip_set(clips: Mapping[int, Clip]) -> SoundSet:
    """The *clips* as a set, by number."""
    return SoundSet(
        (Sound(n, c.name, c.seconds, c.note) for n, c in sorted(clips.items())),
        lambda number, gm: clips[number].read(gm),
    )


def numbered(clips: Iterable[Clip]) -> SoundSet:
    """Sounds that have no numbers of their own as one set, from 0 in the order given."""
    return clip_set(dict(enumerate(clips)))


def _seconds(measure: Callable[[], Optional[float]]) -> Optional[float]:
    """What *measure* finds, or ``None`` for a damaged sound: it is listed all the same."""
    try:
        return measure()
    except (TitanError, OSError, IndexError, ValueError, struct.error):
        return None


def voc(data: bytes, name: str = "", note: str = "") -> Clip:
    """A recording stored as a Creative Voice file."""
    from titan.u7.sound import VocDecoder

    def read(_gm: bool) -> SoundFile:
        return wav_file(*VocDecoder.decode(data))

    return Clip(read, name, _seconds(lambda: file_seconds(read(False))), note)


def wav(data: bytes, name: str = "", note: str = "") -> Clip:
    """A recording that is a WAV file already."""
    file = SoundFile(data, "wav")
    return Clip(lambda _gm: file, name, _seconds(lambda: file_seconds(file)), note)


def song(
    data: bytes,
    name: str = "",
    note: str = "",
    *,
    part: int = 0,
    mt32: bool = True,
    timbres: Timbres = {},
    programs: Mapping[int, int] = {},
) -> Clip:
    """A song stored as MIDI, or sequence *part* of an XMIDI file. *mt32* is whether its
    instruments have that device's numbers; *timbres* and *programs* as in
    :func:`titan.midi.to_general_midi`."""

    def parse(banks: bool) -> Song:
        midi = data
        if data[:4] == b"FORM":
            sequences = XMIDIConverter.sequences(data, keep_banks=banks)
            if part >= len(sequences):
                raise InvalidDataError("a song without notes")
            midi = sequences[part]
        return Song.from_bytes(midi)

    def read(gm: bool) -> SoundFile:
        found = parse(gm)
        if gm and mt32:
            found = to_general_midi(found, timbres, programs)
        return SoundFile(found.to_bytes(), "mid")

    return Clip(read, name, _seconds(lambda: parse(False).seconds), note)


_MAGIC = {"wav": b"RIFF", "ogg": b"OggS"}


def _whole(path: Path, extension: str) -> SoundFile:
    data = path.read_bytes()
    if not data.startswith(_MAGIC.get(extension, b"")):
        raise InvalidDataError(f"{path.name} isn't a sound file")
    return SoundFile(data, extension)


def loose(path: Path, name: str = "", note: str = "", **options: object) -> Clip:
    """A sound that is a file of its own; *options* are :func:`song`'s."""
    name = name or path.name
    extension = path.suffix[1:].lower()
    if extension in ("xmi", "mid"):
        return song(path.read_bytes(), name, note, **options)  # type: ignore[arg-type]
    if extension == "voc":
        return voc(path.read_bytes(), name, note)
    return Clip(
        lambda _gm: _whole(path, extension),
        name,
        _seconds(lambda: file_seconds(path)),
        note,
    )
