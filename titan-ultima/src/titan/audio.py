"""Numbered sounds and songs, the same way for every game.

A game's sound effects, speech and music come as *sound sets*: the effects of
``SOUND.FLX``, the voices in ``U7SPEECH.SPC``, the songs of ``MT32MUS.DAT``.
:func:`titan._meta.list_sounds` says which sets a flavor has, and opening one gives a
:class:`SoundSet`: what there is in it, and each as a file any player knows (WAV, MIDI, or
the MP3 or Ogg file the game itself has). How a game packs its sounds stays in its modules.

Example::

    from titan import _meta

    flavor = _meta.list_flavors("u8")[0]
    effects = _meta.list_sounds(flavor, subject="sounds")[0].open()
    for sound in effects.sounds[:5]:
        print(sound.index, sound.name, sound.seconds)
    Path("1.wav").write_bytes(effects.read(1).data)

    export_sounds(effects, Path("out"), [1, 2])
"""

from __future__ import annotations

__all__ = [
    "Sound",
    "SoundFile",
    "SoundSet",
    "export_sounds",
    "file_seconds",
    "wav_file",
]

import csv
import io
import struct
import wave
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

from titan._files import numbered_name
from titan.errors import InvalidDataError, TitanError
from titan.midi import Song


@dataclass(frozen=True)
class Sound:
    """One sound of a set; empty slots aren't listed."""

    index: int
    """The game's own number for it."""
    name: str = ""
    """What the game calls it; for speech, the words where titan knows them."""
    seconds: Optional[float] = None
    """How long it lasts, when that is known without decoding it."""
    note: str = ""
    """What is special about it: who speaks, the mod it's from."""


@dataclass(frozen=True)
class SoundFile:
    """One sound as a whole file."""

    data: bytes
    extension: str
    """``"wav"``, ``"mid"``, ``"mp3"`` or ``"ogg"``."""


class SoundSet:
    """Sounds that belong together, ready to play. No file stays open."""

    def __init__(
        self,
        sounds: Iterable[Sound],
        read: Callable[[int, bool], SoundFile],
    ) -> None:
        self.sounds: tuple[Sound, ...] = tuple(sounds)
        self._by_index = {sound.index: sound for sound in self.sounds}
        self._read = read

    def __len__(self) -> int:
        return len(self.sounds)

    def __contains__(self, index: object) -> bool:
        return index in self._by_index

    def sound(self, index: int) -> Sound:
        """The sound numbered *index*; ``IndexError`` when there is none."""
        try:
            return self._by_index[index]
        except KeyError:
            raise IndexError(f"there is no sound {index}") from None

    def read(self, index: int, gm: bool = False) -> SoundFile:
        """Sound *index* as a file. Music for the MT-32 keeps that device's instrument
        numbers; with *gm* it gets those of General MIDI, which is what today's players
        play it right with. ``IndexError`` when there is no such sound,
        ``InvalidDataError`` for a damaged one."""
        self.sound(index)
        try:
            return self._read(index, gm)
        except TitanError:
            raise
        except (zlib.error, struct.error, wave.Error, IndexError, ValueError) as error:
            raise InvalidDataError(f"sound {index} is damaged ({error})") from error


def wav_file(pcm: bytes, rate: int, *, channels: int = 1, width: int = 1) -> SoundFile:
    """Samples of *width* bytes (unsigned for 1, signed for 2) as a WAV file."""
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return SoundFile(stream.getvalue(), "wav")


def _wav_seconds(data: bytes) -> Optional[float]:
    pos, rate = 12, 0
    while pos + 8 <= len(data):
        name, size = struct.unpack_from("<4sI", data, pos)
        if name == b"fmt " and pos + 20 <= len(data):
            (rate,) = struct.unpack_from("<I", data, pos + 16)
        elif name == b"data":
            return size / rate if rate else None
        pos += 8 + size + (size & 1)
    return None


_MP3_RATES = (44100, 48000, 32000)
_MP3_KBITS = {
    1: (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    2: (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
"""Layer III's bit rates: those of MPEG 1, and those of MPEG 2 and 2.5."""


def _mp3_seconds(data: bytes, size: int) -> Optional[float]:
    """From the first frame: its bit rate, or the frame count some files have in it."""
    start = 0
    if data[:3] == b"ID3" and len(data) > 10:
        length = 0
        for byte in data[6:10]:
            length = length << 7 | byte & 0x7F
        start = 10 + length
    while (at := data.find(b"\xff", start)) >= 0 and at + 4 <= len(data):
        _sync, second, third, fourth = data[at : at + 4]
        version, layer = second >> 3 & 3, second >> 1 & 3
        bits, rate = third >> 4, third >> 2 & 3
        if second < 0xE0 or version == 1 or layer != 1 or bits in (0, 15) or rate == 3:
            start = at + 1
            continue
        mpeg1 = version == 3
        frequency = _MP3_RATES[rate] // {3: 1, 2: 2, 0: 4}[version]
        samples = 1152 if mpeg1 else 576
        side = (17 if mpeg1 else 9) if fourth >> 6 == 3 else (32 if mpeg1 else 17)
        tag = data[at + 4 + side : at + 16 + side]
        if tag[:4] in (b"Xing", b"Info") and len(tag) == 12 and tag[7] & 1:
            return int.from_bytes(tag[8:], "big") * samples / frequency
        return (size - at) * 8 / (_MP3_KBITS[1 if mpeg1 else 2][bits - 1] * 1000)
    return None


def _ogg_seconds(head: bytes, tail: bytes) -> Optional[float]:
    """From the rate in the first page and the last one's position."""
    start, last = head.find(b"\x01vorbis"), tail.rfind(b"OggS")
    if start < 0 or last < 0 or len(head) < start + 16 or len(tail) < last + 14:
        return None
    (rate,) = struct.unpack_from("<I", head, start + 12)
    (position,) = struct.unpack_from("<q", tail, last + 6)
    return position / rate if rate and position > 0 else None


def file_seconds(sound: SoundFile | Path) -> Optional[float]:
    """How long a sound file lasts, from its headers; ``None`` when they don't say."""
    if isinstance(sound, SoundFile):
        head = tail = sound.data
        size, extension = len(head), sound.extension
    else:
        extension = sound.suffix[1:].lower()
        with sound.open("rb") as stream:
            head = stream.read(-1 if extension == "mid" else 0x10000)
            size = sound.stat().st_size
            stream.seek(max(0, size - 0x10000))
            tail = stream.read()
    if extension == "wav":
        return _wav_seconds(head)
    if extension == "mp3":
        return _mp3_seconds(head, size)
    if extension == "ogg":
        return _ogg_seconds(head, tail)
    if extension == "mid":
        try:
            return Song.from_bytes(head).seconds
        except InvalidDataError:
            return None
    return None


def file_name(sound: Sound, digits: int = 4) -> str:
    """What *sound*'s file is called, without the extension: its number and the first words
    of its name."""
    return numbered_name(sound.index, sound.name, digits)


def export_sounds(
    sounds: SoundSet,
    folder: Path,
    indices: Optional[Iterable[int]] = None,
    *,
    gm: bool = False,
    report: Optional[Callable[[Sound, InvalidDataError], None]] = None,
) -> list[Path]:
    """Write sounds *indices* (all of them for ``None``) into *folder*, one file each,
    called after its number and name (``0003_AROWFYR2.wav``); *gm* as in
    :meth:`SoundSet.read`. ``sounds.csv`` lists them with their full names and lengths.

    A damaged sound raises ``InvalidDataError``; with *report*, that gets it and the rest is
    still written. Returns the files written.
    """
    chosen = (
        sounds.sounds if indices is None else [sounds.sound(index) for index in indices]
    )
    digits = max(4, len(str(max((s.index for s in sounds.sounds), default=0))))
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    rows: list[tuple[object, ...]] = []
    for sound in chosen:
        try:
            file = sounds.read(sound.index, gm)
        except InvalidDataError as error:
            if report is None:
                raise
            report(sound, error)
            continue
        path = folder / f"{file_name(sound, digits)}.{file.extension}"
        path.write_bytes(file.data)
        written.append(path)
        seconds = sound.seconds
        if seconds is None:
            seconds = file_seconds(file)
        length = "" if seconds is None else f"{seconds:.2f}"
        rows.append((path.name, sound.index, sound.name, length, sound.note))
    if rows:
        table = folder / "sounds.csv"
        with table.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("file", "number", "name", "seconds", "note"))
            writer.writerows(rows)
        written.append(table)
    return written
