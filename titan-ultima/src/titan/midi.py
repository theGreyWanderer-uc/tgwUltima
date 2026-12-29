"""Standard MIDI files: their events, what a song is called and how long it lasts, and
songs written for Roland's MT-32 made playable on a General MIDI player.

The older Ultimas' music picks its instruments by the numbers of the MT-32, which aren't
those of General MIDI, the standard every player of today follows: number 89 is a trumpet
on the one and a pad on the other. :func:`to_general_midi` picks the closest instrument,
going by what the MT-32 calls its own (:data:`MT32_NAMES`) and by the names of the sounds
a game adds.

Example::

    from titan.midi import Song, to_general_midi

    song = Song.from_bytes(data)
    print(song.title, song.seconds)
    Path("song.mid").write_bytes(to_general_midi(song).to_bytes())
"""

from __future__ import annotations

__all__ = [
    "MT32_NAMES",
    "Song",
    "Timbres",
    "gm_program",
    "read_ail_timbres",
    "read_patch_timbres",
    "to_general_midi",
]

import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from titan.errors import InvalidDataError

Event = tuple[int, bytes]
"""Tick and message. A meta message is ``FF type payload`` and a system one ``F0 payload``,
both without the payload's length."""

Timbres = Mapping[tuple[int, int], str]
"""The sounds a game adds to the MT-32's own: (bank, program) -> name."""

BANK_CONTROLLER = 114
"""The controller XMIDI songs choose a bank of timbres with. Players don't know it."""

_META, _TEMPO, _TRACK_NAME, _END = 0xFF, 0x51, 0x03, 0x2F
_DRIVER = 0xFE
"""Marks in Martian Dreams' songs, laid out as meta messages, that only its music driver
knows (where to loop)."""
_DRUMS = 9
_MT32_CHANNELS = range(1, 10)
"""The ones the MT-32 listens to; a few songs have a stray part on another."""
_DEFAULT_TEMPO = 500_000
_GM_RESET = b"\xf0\x7e\x7f\x09\x01\xf7"
_MT32_BEND_RANGE = 12
"""Semitones a bend goes on the MT-32; a General MIDI player starts at 2."""


def read_length(data: bytes, pos: int) -> tuple[int, int]:
    """The variable-length number at *pos*, and where what follows starts."""
    value = 0
    for _ in range(4):
        if pos >= len(data):
            raise InvalidDataError("the MIDI data ends too early")
        byte = data[pos]
        pos += 1
        value = value << 7 | byte & 0x7F
        if byte < 0x80:
            break
    return value, pos


def write_length(value: int) -> bytes:
    """*value* as a variable-length number."""
    parts = [value & 0x7F]
    while value := value >> 7:
        parts.append(value & 0x7F | 0x80)
    return bytes(reversed(parts))


def _events(data: bytes) -> Iterator[Event]:
    pos = tick = running = 0
    end = len(data)
    while pos < end:
        delay, pos = read_length(data, pos)
        tick += delay
        if pos >= end:
            break
        status = running
        if data[pos] >= 0x80:
            status = data[pos]
            pos += 1
        elif not running:
            raise InvalidDataError("a MIDI message without a status")
        if status < 0xF0:
            running = status  # some songs rely on it even after a meta message
            size = 1 if 0xC0 <= status < 0xE0 else 2
            yield tick, bytes((status,)) + data[pos : pos + size]
            pos += size
            continue
        kind = b""
        if status in (_META, _DRIVER):
            kind = data[pos : pos + 1]
            pos += 1
        size, pos = read_length(data, pos)
        if status != _DRIVER:
            yield tick, bytes((status,)) + kind + data[pos : pos + size]
        pos += size
        if status == _META and kind and kind[0] == _END:
            break


def _track(events: list[Event]) -> bytes:
    out = bytearray()
    last = 0
    for tick, message in events:
        out += write_length(max(0, tick - last))
        last = max(last, tick)
        if message[0] < 0xF0:
            out += message
            continue
        head = 2 if message[0] == _META else 1
        out += message[:head] + write_length(len(message) - head) + message[head:]
    return bytes(out)


@dataclass
class Song:
    """One MIDI file."""

    division: int
    """Ticks per quarter note."""
    tracks: list[list[Event]]
    format: int = 1

    @classmethod
    def from_bytes(cls, data: bytes) -> "Song":
        """Read a ``.mid`` file; ``InvalidDataError`` for anything else."""
        if len(data) < 14 or data[:4] != b"MThd":
            raise InvalidDataError("not a MIDI file")
        size, kind, count, division = struct.unpack_from(">IHHH", data, 4)
        if not division:
            raise InvalidDataError("a MIDI file without a time base")
        pos = 8 + size
        tracks = []
        while pos + 8 <= len(data) and len(tracks) < count:
            name, size = struct.unpack_from(">4sI", data, pos)
            if name == b"MTrk":
                tracks.append(list(_events(data[pos + 8 : pos + 8 + size])))
            pos += 8 + size
        return cls(division, tracks, kind)

    def to_bytes(self) -> bytes:
        head = struct.pack(
            ">4sIHHH", b"MThd", 6, self.format, len(self.tracks), self.division
        )
        parts = [head]
        for events in self.tracks:
            track = _track(events)
            parts += (struct.pack(">4sI", b"MTrk", len(track)), track)
        return b"".join(parts)

    @property
    def title(self) -> str:
        """What its first track is called: often the song's title, or an instrument's."""
        for _tick, message in self.tracks[0] if self.tracks else ():
            if message[:2] == bytes((_META, _TRACK_NAME)):
                return message[2:].decode("latin-1").strip("\0 ")
        return ""

    @property
    def has_notes(self) -> bool:
        return any(
            message[0] & 0xF0 == 0x90 and message[2:3] > b"\0"
            for events in self.tracks
            for _tick, message in events
        )

    @property
    def seconds(self) -> float:
        """How long it lasts, played once."""
        last = max((events[-1][0] for events in self.tracks if events), default=0)
        if self.division & 0x8000:  # frames per second, and ticks per frame
            return last / ((256 - (self.division >> 8)) * (self.division & 0xFF) or 1)
        tempos = sorted(
            (tick, int.from_bytes(message[2:5], "big"))
            for events in self.tracks
            for tick, message in events
            if message[:2] == bytes((_META, _TEMPO))
        )
        time = tick = 0
        tempo = _DEFAULT_TEMPO
        for start, following in tempos:
            time += (start - tick) * tempo
            tick, tempo = start, following
        return (time + (last - tick) * tempo) / self.division / 1_000_000


# fmt: off
MT32_NAMES: tuple[str, ...] = (
    "Acou Piano 1", "Acou Piano 2", "Acou Piano 3", "Elec Piano 1", "Elec Piano 2",
    "Elec Piano 3", "Elec Piano 4", "Honkytonk", "Elec Org 1", "Elec Org 2", "Elec Org 3",
    "Elec Org 4", "Pipe Org 1", "Pipe Org 2", "Pipe Org 3", "Accordion", "Harpsi 1",
    "Harpsi 2", "Harpsi 3", "Clavi 1", "Clavi 2", "Clavi 3", "Celesta 1", "Celesta 2",
    "Syn Brass 1", "Syn Brass 2", "Syn Brass 3", "Syn Brass 4", "Syn Bass 1", "Syn Bass 2",
    "Syn Bass 3", "Syn Bass 4", "Fantasy", "Harmo Pan", "Chorale", "Glasses", "Soundtrack",
    "Atmosphere", "Warm Bell", "Funny Vox", "Echo Bell", "Ice Rain", "Oboe 2001", "Echo Pan",
    "Doctor Solo", "Schooldaze", "Bellsinger", "Square Wave", "Str Sect 1", "Str Sect 2",
    "Str Sect 3", "Pizzicato", "Violin 1", "Violin 2", "Cello 1", "Cello 2", "Contrabass",
    "Harp 1", "Harp 2", "Guitar 1", "Guitar 2", "Elec Gtr 1", "Elec Gtr 2", "Sitar",
    "Acou Bass 1", "Acou Bass 2", "Elec Bass 1", "Elec Bass 2", "Slap Bass 1", "Slap Bass 2",
    "Fretless 1", "Fretless 2", "Flute 1", "Flute 2", "Piccolo 1", "Piccolo 2", "Recorder",
    "Pan Pipes", "Sax 1", "Sax 2", "Sax 3", "Sax 4", "Clarinet 1", "Clarinet 2", "Oboe",
    "Engl Horn", "Bassoon", "Harmonica", "Trumpet 1", "Trumpet 2", "Trombone 1",
    "Trombone 2", "Fr Horn 1", "Fr Horn 2", "Tuba", "Brs Sect 1", "Brs Sect 2", "Vibe 1",
    "Vibe 2", "Syn Mallet", "Windbell", "Glock", "Tube Bell", "Xylophone", "Marimba", "Koto",
    "Sho", "Shakuhachi", "Whistle 1", "Whistle 2", "Bottleblow", "Breathpipe", "Timpani",
    "Melodic Tom", "Deep Snare", "Elec Perc 1", "Elec Perc 2", "Taiko", "Taiko Rim", "Cymbal",
    "Castanets", "Triangle", "Orche Hit", "Telephone", "Bird Tweet", "One Note Jam",
    "Water Bell", "Jungle Tune",
)
"""The MT-32's instruments, by the number a song picks them with (from 0)."""

_GM: tuple[int, ...] = (
    0, 1, 0, 4, 5, 4, 5, 3,             # pianos
    16, 17, 18, 16, 19, 19, 19, 21,     # organs, accordion
    6, 6, 6, 7, 7, 7, 8, 8,             # harpsichords, clavinets, celestas
    62, 63, 62, 63, 38, 39, 38, 39,     # synthetic brass and basses
    88, 89, 52, 98, 97, 99, 89, 54,     # Fantasy ... Funny Vox
    102, 96, 68, 95, 81, 10, 14, 80,    # Echo Bell ... Square Wave
    48, 49, 48, 45, 40, 40, 42, 42,     # strings
    43, 46, 46, 24, 25, 27, 26, 104,    # contrabass, harps, guitars, sitar
    32, 32, 33, 34, 36, 37, 35, 35,     # basses
    73, 73, 72, 72, 74, 75, 64, 65,     # flutes, saxophones
    66, 67, 71, 71, 68, 69, 70, 22,     # saxophones, reeds, harmonica
    56, 56, 57, 57, 60, 60, 58, 61,     # brass
    61, 11, 11, 98, 14, 9, 14, 13,      # vibraphones, bells, xylophone
    12, 107, 20, 77, 78, 78, 76, 75,    # marimba, koto, pipes
    47, 117, 118, 118, 118, 116, 115, 119,  # drums
    115, 112, 55, 124, 123, 94, 98, 97,     # percussion and effects
)
# fmt: on
"""The General MIDI program closest to each of :data:`MT32_NAMES`."""

_BY_NAME = (
    (("frog", "canari", "bird", "seagul"), 123),
    (("wind bell", "windbell", "toybell", "bell"), 14),
    (("wind", "sea wave", "surf", "rain", "water"), 122),
    (("drops",), 96),
    (("whistle",), 78),
    (("taiko",), 116),
    (("gong", "cymb"), 119),
    (("trumpet",), 56),
    (("trombone",), 57),
    (("brass", "brs"), 61),
    (("piano",), 0),
    (("guitar", "gtr"), 24),
    (("bass",), 33),
    (("pad ", "matrix"), 88),
    (("church", "organ"), 19),
    (("accord",), 21),
    (("harpsi",), 6),
    (("harp",), 46),
    (("flute",), 73),
    (("horn",), 60),
    (("orch",), 55),
    (("choir", "voice"), 52),
    (("wood",), 115),
    (("tamb",), 112),
    (("snare",), 118),
    (("drum", "tom"), 117),
    (("str",), 48),
)
"""Words in the names games give their own timbres -> the closest program; the first counts."""


def _timbre_name(data: bytes) -> str:
    return data[:10].decode("latin-1").strip("\0 ")


def read_patch_timbres(data: bytes) -> dict[tuple[int, int], str]:
    """The sounds in Ultima VII's ``U7VOICE.FLX`` and Martian Dreams' ``MD.TIM`` (their
    first record): a count, then 246 bytes each and the program they replace, from 1."""
    size = 247
    if not data or len(data) < 1 + data[0] * size:
        raise InvalidDataError("not a list of MT-32 timbres")
    records = [data[1 + n * size : 1 + (n + 1) * size] for n in range(data[0])]
    return {(0, record[-1] - 1): _timbre_name(record) for record in records}


def read_ail_timbres(data: bytes) -> dict[tuple[int, int], str]:
    """The sounds in a library of the AIL music drivers (``XMIDI.MT``, ``UW.MT``): program,
    bank and place of each up to bank 255, and there its length and the sound."""
    found = {}
    pos = 0
    while pos + 6 <= len(data) and data[pos + 1] != 0xFF:
        program, bank, place = struct.unpack_from("<BBI", data, pos)
        found[bank, program] = _timbre_name(data[place + 2 : place + 12])
        pos += 6
    return found


def gm_program(program: int, name: str = "") -> int:
    """The General MIDI program closest to the MT-32's *program*, or to the game's own
    timbre of that *name* when it has put one in its place."""
    name = name.casefold()
    if name:
        for number, own in enumerate(MT32_NAMES):
            if own.casefold() == name:
                return _GM[number]
        for words, found in _BY_NAME:
            if any(word in name for word in words):
                return found
    return _GM[program & 0x7F]


def to_general_midi(
    song: Song, timbres: Timbres = {}, programs: Mapping[int, int] = {}
) -> Song:
    """*song*, written for the MT-32, with General MIDI's instruments. What that device
    doesn't play and messages only it knows are left out, and bends go as far as on it.

    *timbres* are the sounds the game adds; *programs* are choices that go before the closest
    match."""
    tracks = []
    for events in song.tracks:
        banks = dict.fromkeys(range(16), 0)
        bent = {m[0] & 15 for _tick, m in events if m[0] & 0xF0 == 0xE0}
        found: list[Event] = []
        for channel in sorted(bent.intersection(_MT32_CHANNELS) - {_DRUMS}):
            control = 0xB0 | channel
            for number, value in ((101, 0), (100, 0), (6, _MT32_BEND_RANGE), (38, 0)):
                found.append((0, bytes((control, number, value))))
        for tick, message in events:
            kind, channel = message[0] & 0xF0, message[0] & 15
            if message[0] in (0xF0, 0xF7):
                continue
            if kind != 0xF0 and channel not in _MT32_CHANNELS:
                continue
            if kind == 0xB0 and message[1] == BANK_CONTROLLER:
                banks[channel] = message[2]
                continue
            if kind == 0xC0:
                if channel == _DRUMS:
                    continue  # would choose another set of drums
                program = message[1] & 0x7F
                name = timbres.get((banks[channel], program), "")
                closest = None if name else programs.get(program)
                if closest is None:
                    closest = gm_program(program, name)
                message = bytes((message[0], closest))
            found.append((tick, message))
        tracks.append(found)
    if tracks:
        tracks[0].insert(0, (0, _GM_RESET))
    return Song(song.division, tracks, song.format)
