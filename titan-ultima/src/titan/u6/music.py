"""
Ultima VI's music: the ``.M`` files as MIDI.

A song is a stream of commands for the AdLib card, compressed with LZW. The high half of a
byte is the command and the low half one of nine voices:

======  =====================================================================
``0v``  note *n* on voice *v*, released
``1v``  note *n*, struck
``2v``  the voice moves to note *n* without striking it again
``3v``  loudness (attenuation, 0-63, in steps of 0.75 dB)
``4v``  ``5v`` ``6v``  tone, slide and vibrato: one byte, no part in the notes
``7v``  the voice takes instrument *n*
``81``  play the part at an address so many times (count, address)
``82``  wait so many ticks, of which there are 60 a second
``83``  what instrument *n* sounds like: 11 bytes for the card
``85``  ``86``  fade a voice: one byte, two bytes
``Ex``  the song starts over from here
``Fx``  the end of a part, or of the song
======  =====================================================================

A note's low three bits are its letter from C (1) to B (7), the next two make it natural,
sharp or flat, and the top three are its octave.

``MIDI.DAT`` says which MIDI channel and which program of the MT-32 play each song's
instruments, in their order: ``2/7,3/33`` is channel 2 with program 7 for instrument 0.
"""

from __future__ import annotations

__all__ = ["U6_SONGS", "midi_voices", "song_to_midi"]

import re
from collections.abc import Sequence

from titan.errors import InvalidDataError
from titan.midi import Song

U6_SONGS: dict[str, str] = {
    "ULTIMA.M": "Ultima Theme",
    "BOOTUP.M": "Bootup",
    "INTRO.M": "Introduction",
    "CREATE.M": "Character Creation",
    "FOREST.M": "Forest",
    "HORNPIPE.M": "Captain Johne's Hornpipe",
    "ENGAGE.M": "Engagement and Melee",
    "STONES.M": "Stones",
    "DUNGEON.M": "Dungeon",
    "BRIT.M": "Rule Britannia",
    "GARGOYLE.M": "Audchar Gargl Zenmur",
    "END.M": "Endgame Music",
}
"""File -> title, in the order of ``MIDI.DAT``."""

Voice = tuple[int, int]
"""A MIDI channel and an MT-32 program, both from 0."""

_TICKS = 60
_SEMITONES = (0, 0, 2, 4, 5, 7, 9, 11)
_ACCIDENTALS = (0, 1, -1, 0)
_LONGEST = 200_000
"""More commands than any song plays; a damaged one could go round forever."""


def midi_voices(text: str) -> dict[str, list[Voice]]:
    """``MIDI.DAT``'s voices by song title."""
    songs = {}
    for title, voices in re.findall(r"^.: *(.*?) *\(([\d/, ]+)\)", text, re.MULTILINE):
        pairs = re.findall(r"(\d+)/(\d+)", voices)
        songs[title] = [(int(c) - 1 & 15, int(p) - 1 & 127) for c, p in pairs]
    return songs


def _pitch(note: int) -> int:
    pitch = 12 * ((note >> 5) + 1) + _SEMITONES[note & 7] + _ACCIDENTALS[note >> 3 & 3]
    return max(0, min(127, pitch))


def _velocity(attenuation: int) -> int:
    return max(1, round(127 * 10 ** (-0.75 * (attenuation & 63) / 40)))


def song_to_midi(data: bytes, voices: Sequence[Voice] = ()) -> bytes:
    """The song in *data* (decompressed), played once, as a MIDI file. An instrument beyond
    *voices* gets a channel of its own and program 0."""
    events: list[tuple[int, bytes]] = [(0, b"\xff\x51\x0f\x42\x40")]  # a second a beat
    channels: set[Voice] = set()
    playing: dict[int, tuple[int, int]] = {}
    instrument: dict[int, int] = {}
    loudness: dict[int, int] = {}
    parts: list[list[int]] = []
    pos = tick = 0

    def stop(voice: int) -> None:
        if voice in playing:
            channel, pitch = playing.pop(voice)
            events.append((tick, bytes((0x80 | channel, pitch, 0))))

    for _ in range(_LONGEST):
        if pos + 1 > len(data):
            raise InvalidDataError("the song has no end")
        command, voice = data[pos] >> 4, data[pos] & 15
        value = data[pos + 1] if pos + 1 < len(data) else 0
        pos += 2
        if command <= 2:
            stop(voice)
            if command:
                own = instrument.get(voice, 0)
                channel, program = voices[own] if own < len(voices) else (own + 1, 0)
                if (channel, program) not in channels:
                    channels.add((channel, program))
                    events.append((tick, bytes((0xC0 | channel, program))))
                pitch = _pitch(value)
                level = _velocity(loudness.get(voice, 0))
                events.append((tick, bytes((0x90 | channel, pitch, level))))
                playing[voice] = channel, pitch
        elif command == 3:
            loudness[voice] = value
        elif command == 7:
            instrument[voice] = value
        elif command == 8 and voice == 1:
            address = int.from_bytes(data[pos : pos + 2], "little")
            parts.append([address, value, pos + 2])
            pos = address
        elif command == 8 and voice == 2:
            tick += value
        elif command == 8 and voice == 3:
            pos += 11
        elif command == 8 and voice == 6:
            pos += 1
        elif command == 14:
            pos -= 1
        elif command == 15:
            if not parts:
                break
            parts[-1][1] -= 1
            pos = parts[-1][0] if parts[-1][1] > 0 else parts.pop()[2]
        elif command not in (4, 5, 6) and (command, voice) != (8, 5):
            raise InvalidDataError(f"a song without a command {data[pos - 2]:02x}")
    else:
        raise InvalidDataError("the song has no end")
    for voice in tuple(playing):
        stop(voice)
    events.append((tick, b"\xff\x2f"))
    return Song(_TICKS, [events], format=0).to_bytes()
