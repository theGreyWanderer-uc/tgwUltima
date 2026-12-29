"""The sounds and music an Ultima IX install has (``titan._meta.list_sounds`` provider):
the three archives in its folder ``sound``.

A line of speech has the number of its text in ``text.flx``, where the lines follow a
marker with the name of who says them.
"""

from __future__ import annotations

__all__ = ["list_sounds"]

import struct
from pathlib import Path
from typing import Mapping, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, SoundSetInfo
from titan._sound_list import Clip, clip_set, sound_set
from titan.audio import SoundFile, SoundSet
from titan.u9.adpcm import (
    BLOCK_SIZE_IN,
    BLOCK_SIZE_IN_MONO,
    BLOCK_SIZE_OUT_SAMPLES,
    BLOCK_SIZE_OUT_SAMPLES_MONO,
)
from titan.u9.flx_archive import U9FlxFile
from titan.u9.sound import DATA_LENGTH_OFFSET, HEADER_SIZE, U9SoundRecord
from titan.u9.text import U9TextArchive

_SAMPLE_COUNT_SIZE = 4
_SETS = (
    ("effects", "Sound effects", "sfx.flx", "sounds", ""),
    ("speech", "Speech", "Speech.flx", "sounds", "recording"),
    ("music", "Music", "music.flx", "music", ""),
)


def _seconds(record: U9SoundRecord, size: int) -> Optional[float]:
    """From a record's header and the start of its samples, *size* bytes long."""
    if not record.frequency or not record.num_channels:
        return None
    if record.is_pcm:
        samples = size // max(1, record.bits_per_sample // 8 * record.num_channels)
    elif record.is_decodable_microtalk and len(record.payload) >= _SAMPLE_COUNT_SIZE:
        (samples,) = struct.unpack_from("<I", record.payload)
    elif record.is_decodable_adpcm and record.num_channels == 2:
        samples = size // BLOCK_SIZE_IN * BLOCK_SIZE_OUT_SAMPLES // 2
    elif record.is_decodable_adpcm:
        samples = size // BLOCK_SIZE_IN_MONO * BLOCK_SIZE_OUT_SAMPLES_MONO
    else:
        return None
    return samples / record.frequency


def _spoken_words(text: Optional[Path]) -> dict[int, tuple[str, str]]:
    """Every line of the game with the name its part of the file has."""
    if text is None:
        return {}
    return {
        line.index: (" ".join(line.text.split()), block.name)
        for block in U9TextArchive.from_file(text).blocks()
        for line in block.lines
    }


def _open(path: Path, text: Optional[Path]) -> SoundSet:
    archive = U9FlxFile(path)
    words: Mapping[int, tuple[str, str]] = _spoken_words(text)

    def clip(number: int, head: bytes) -> Clip:
        record = U9SoundRecord.parse(head)
        (size,) = struct.unpack_from("<I", head, DATA_LENGTH_OFFSET)
        said, speaker = words.get(number, ("", ""))
        name = said or record.description.strip()

        def read(_gm: bool) -> SoundFile:
            found = U9SoundRecord.parse(archive.read_entry(number))
            return SoundFile(found.to_wav_bytes(), "wav")

        return Clip(read, name, _seconds(record, size), speaker)

    return clip_set(
        {
            number: clip(number, head)
            for number, head in archive.heads(HEADER_SIZE + _SAMPLE_COUNT_SIZE).items()
            if len(head) >= HEADER_SIZE
        }
    )


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    text = next(iter(files(child(install.root, "static"), "text.flx")), None)
    return [
        sound_set(
            key,
            title,
            path,
            lambda path=path, words=text if key == "speech" else None: _open(
                path, words
            ),  # type: ignore[misc]
            subject=subject,
            noun=noun,
        )
        for key, title, name, subject, noun in _SETS
        for path in files(child(install.root, "sound"), name)
    ]
