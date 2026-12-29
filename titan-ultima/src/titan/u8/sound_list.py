"""The sounds and music an Ultima VIII flavor has (``titan._meta.list_sounds`` provider):
the effects of ``SOUND.FLX``, a file of speech for each of those who speak, and
``MUSIC.FLX``."""

from __future__ import annotations

__all__ = ["list_sounds"]

import re
import struct
from pathlib import Path

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import Clip, clip_set, numbered, song, sound_set
from titan.archives import open_archive
from titan.audio import SoundFile, SoundSet
from titan.errors import InvalidDataError
from titan.flex import FlexArchive
from titan.music import XMIDIConverter
from titan.u8.shape_names import load_u8_shape_names
from titan.u8.sound import SonarcDecoder

ADLIB = 128
"""How much further than a song its version for the AdLib card is."""
TRANSITIONS = (260, 258)
"""The pieces that lead from one song to another: ``trans.xmi``, and those for AdLib."""

_SPEAKERS = {666: "the Guardian"}
"""Whose words a file holds, where the name of the shape doesn't say."""


def _sonarc(data: bytes, name: str = "", note: str = "") -> Clip:
    def read(_gm: bool) -> SoundFile:
        decoded = SonarcDecoder.decode_file(data)
        if not decoded or not decoded[0]:
            raise InvalidDataError("not a sound the game could play")
        return SoundFile(SonarcDecoder.pcm_to_wav(*decoded), "wav")

    samples, rate = struct.unpack_from("<IH", data) if len(data) >= 6 else (0, 0)
    return Clip(read, name, samples / rate if rate else None, note)


def _open_effects(path: Path) -> SoundSet:
    archive = FlexArchive.from_file(str(path))
    return clip_set(
        {
            number: _sonarc(data, archive.get_record_name(number) or "")
            for number, data in enumerate(archive.records)
            if data and number  # the first record holds the names
        }
    )


def _open_speech(path: Path) -> SoundSet:
    """Recording *n* speaks text *n* - 1 of the first record."""
    with open_archive(path) as archive:
        records = {entry.index: archive.read(entry.index) for entry in archive.entries}
    texts = records.pop(0, b"").decode("latin-1").split("\0")
    return clip_set(
        {
            number: _sonarc(data, " ".join(texts[number - 1 : number][0:1]).strip())
            for number, data in records.items()
        }
    )


def song_names(playlist: bytes) -> dict[int, str]:
    """The songs by slot, from the list in the first record: ``theme.xmi 3 49 1``. The
    second word is the key that played the song for its makers, and the key's character
    is the slot: 51 for ``3``."""
    names = {}
    for line in playlist.decode("latin-1").splitlines():
        if line.startswith("#"):
            break
        words = line.split()
        if len(words) > 1 and len(words[1]) == 1:
            names[ord(words[1])] = words[0].rpartition(".")[0] or words[0]
    return names


def _open_songs(path: Path, first: int) -> SoundSet:
    with open_archive(path) as archive:
        names = song_names(archive.read(0))
        return clip_set(
            {
                entry.index: song(
                    archive.read(entry.index),
                    names.get(entry.index - first, ""),
                    mt32=False,  # these already have General MIDI's instruments
                )
                for entry in archive.entries
                if 0 < entry.index - first < ADLIB
            }
        )


def _open_transitions(path: Path) -> SoundSet:
    clips = []
    with open_archive(path) as archive:
        for slot, note in zip(TRANSITIONS, ("", "For AdLib")):
            if any(entry.index == slot for entry in archive.entries):
                data = archive.read(slot)
                clips += [
                    song(data, f"Slot {slot}, {part}", note, part=part, mt32=False)
                    for part in range(len(XMIDIConverter.sequences(data)))
                ]
    return numbered(clips)


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    static = next(
        (
            path.parent
            for path in install.resources.values()
            if path.parent.name.casefold() == "static"
        ),
        install.root,
    )
    folder = child(static.parent, "sound") or static
    found = [
        sound_set(
            "effects",
            "Sound effects",
            path,
            lambda path=path: _open_effects(path),  # type: ignore[misc]
        )
        for path in files(folder, "SOUND.FLX")
    ]
    names = load_u8_shape_names()
    for path in files(folder, "*.flx"):
        speaker = re.fullmatch(r"[a-z](\d+)", path.stem, re.IGNORECASE)
        if speaker:
            shape = int(speaker[1])
            who = _SPEAKERS.get(shape) or names.get(shape, speaker[1]).title()
            found.append(
                sound_set(
                    f"speech-{speaker[1]}",
                    f"Speech, {who}",
                    path,
                    lambda path=path: _open_speech(path),  # type: ignore[misc]
                    noun="recording",
                )
            )
    for path in files(folder, "MUSIC.FLX"):
        for key, title, first in (("music", "Music", 0), ("music-adlib", "Music for AdLib", ADLIB)):  # fmt: skip
            found.append(
                sound_set(
                    key,
                    title,
                    path,
                    lambda path=path, first=first: _open_songs(path, first),  # type: ignore[misc]
                    subject="music",
                )
            )
        found.append(
            sound_set(
                "transitions",
                "From one song to another",
                path,
                lambda path=path: _open_transitions(path),  # type: ignore[misc]
                subject="music",
            )
        )
    return found
