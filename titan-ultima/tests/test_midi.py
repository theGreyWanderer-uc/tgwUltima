"""MIDI files (titan.midi), and the games' songs made into them: MT-32 music for General
MIDI players, XMIDI files with several songs, Ultima VI's AdLib songs."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from titan.errors import InvalidDataError
from titan.midi import (
    MT32_NAMES,
    Song,
    gm_program,
    read_ail_timbres,
    read_patch_timbres,
    to_general_midi,
)
from titan.music import XMIDIConverter
from titan.u6.music import U6_SONGS, midi_voices, song_to_midi
from titan.u7.music import convert_midi_mt32_to_gm, convert_xmidi_file

END = b"\xff\x2f"


def midi(*tracks: bytes, division: int = 480) -> bytes:
    """A MIDI file of tracks as they are stored."""
    head = struct.pack(">4sIHHH", b"MThd", 6, len(tracks) > 1, len(tracks), division)
    return head + b"".join(struct.pack(">4sI", b"MTrk", len(t)) + t for t in tracks)


def xmidi(*sequences: bytes) -> bytes:
    """An XMIDI file of ``EVNT`` chunks."""

    def chunk(name: bytes, data: bytes) -> bytes:
        return name + struct.pack(">I", len(data)) + data + bytes(len(data) & 1)

    forms = b"".join(chunk(b"FORM", b"XMID" + chunk(b"EVNT", s)) for s in sequences)
    info = chunk(b"INFO", struct.pack("<H", len(sequences)))
    return chunk(b"FORM", b"XDIR" + info) + chunk(b"CAT ", b"XMID" + forms)


def notes(song: Song) -> list[tuple[int, int, int]]:
    """Tick, channel and pitch of every note struck."""
    return [
        (tick, message[0] & 15, message[1])
        for events in song.tracks
        for tick, message in events
        if message[0] & 0xF0 == 0x90 and message[2]
    ]


def programs(song: Song) -> list[tuple[int, int]]:
    return [
        (message[0] & 15, message[1])
        for events in song.tracks
        for _tick, message in events
        if message[0] & 0xF0 == 0xC0
    ]


# -- reading -----------------------------------------------------------------------------


def test_a_song_reads_and_writes_the_same() -> None:
    title = b"\0\xff\x03\x05Dawn\0"
    data = midi(title + b"\0\xc1\x05\x60\x91\x3c\x40\x81\x40\x81\x3c\0\0\xff\x2f\0")
    song = Song.from_bytes(data)
    assert song.title == "Dawn"
    assert notes(song) == [(0x60, 1, 0x3C)]
    assert song.tracks[0][-1] == (0x60 + 0xC0, END)
    assert song.to_bytes() == data


def test_running_status_goes_on_after_a_meta_message() -> None:
    """Martian Dreams' songs do that, though the standard says otherwise."""
    song = Song.from_bytes(midi(b"\0\x91\x3c\x40\0\xff\x01\x01x\x05\x3e\x40"))
    assert notes(song) == [(0, 1, 0x3C), (5, 1, 0x3E)]


def test_marks_of_the_games_music_driver_are_left_out() -> None:
    """They look like meta messages; no player knows them."""
    song = Song.from_bytes(midi(b"\0\x91\x3c\x40\x07\xfe\0\x02\x8b\x01\x01\x3e\x40"))
    assert notes(song) == [(0, 1, 0x3C), (8, 1, 0x3E)]
    assert b"\xfe" not in song.to_bytes()


def test_a_songs_length_goes_by_its_tempos() -> None:
    fast = b"\0\xff\x51\x03\x07\xa1\x20\x83\x60\xff\x51\x03\x03\xd0\x90"  # after a beat
    part = b"\x8b\x20\xff\x2f\0"  # 3 beats of 480 ticks
    assert Song.from_bytes(midi(fast, part)).seconds == pytest.approx(0.5 + 2 * 0.25)
    assert Song.from_bytes(midi(part)).seconds == pytest.approx(1.5)
    # 25 frames a second of 40 ticks each: milliseconds.
    assert Song.from_bytes(midi(part, division=0xE728)).seconds == pytest.approx(1.44)
    assert Song.from_bytes(midi()).seconds == 0


@pytest.mark.parametrize(
    "damaged",
    [
        b"",
        b"FORM" + bytes(20),
        midi(b"\0\x3c\x40"),
        midi(b"\xff\xff"),
        midi(division=0),
    ],
)
def test_what_isnt_a_song(damaged: bytes) -> None:
    with pytest.raises(InvalidDataError):
        Song.from_bytes(damaged)
    assert convert_midi_mt32_to_gm(damaged) is None


# -- the MT-32's instruments --------------------------------------------------------------


@pytest.mark.parametrize(
    "name, program",
    [
        ("Acou Piano 1", 0),
        ("Harpsi 1", 6),
        ("Str Sect 1", 48),
        ("Trumpet 1", 56),
        ("Flute 1", 73),
        ("Koto", 107),
        ("Bird Tweet", 123),
    ],
)
def test_the_mt32s_instruments_have_close_ones(name: str, program: int) -> None:
    assert len(set(MT32_NAMES)) == 128
    assert gm_program(MT32_NAMES.index(name)) == program
    assert gm_program(5, name) == program  # a game may put it elsewhere


def test_a_games_own_timbres_go_by_their_names() -> None:
    assert gm_program(29, "Frog") == gm_program(30, "Canari") == 123
    assert gm_program(3, "Windbells") == gm_program(3, "Toybell") == 14
    assert gm_program(67, "Snow Wind") == 122
    assert gm_program(88, "Unheard of") == gm_program(88)


def test_music_for_the_mt32_on_a_general_midi_player() -> None:
    track = (
        b"\0\xf0\x03\x41\x10\xf7"  # only for an MT-32
        b"\0\xc0\x05\0\x90\x3c\x40"  # it doesn't listen to the first channel
        b"\0\xc1\x58\0\xe1\0\x50\0\x91\x3c\x40"  # a trumpet, bent
        b"\0\xb2\x72\x3f\0\xc2\x1d\0\xb2\x72\0\0\xc2\x1d"  # 29 of bank 63, and of bank 0
        b"\0\xc3\x10\0\xc9\x05\0\x99\x24\x40"
    )
    song = to_general_midi(
        Song.from_bytes(midi(track)), {(63, 29): "Frog"}, programs={16: 5}
    )
    assert notes(song) == [(0, 1, 0x3C), (0, 9, 0x24)]
    assert programs(song) == [(1, 56), (2, 123), (2, gm_program(29)), (3, 5)]
    messages = [message for _tick, message in song.tracks[0]]
    assert [m for m in messages if m[0] == 0xF0] == [b"\xf0\x7e\x7f\x09\x01\xf7"]
    # A bend goes 12 semitones instead of 2, on the channel with bends alone.
    assert [m for m in messages if m[0] & 0xF0 == 0xB0] == [
        b"\xb1\x65\0", b"\xb1\x64\0", b"\xb1\x06\x0c", b"\xb1\x26\0",
    ]  # fmt: skip


def test_the_timbres_a_game_brings() -> None:
    sound = b"Frog      ".ljust(246, b"\1")
    data = bytes([2]) + sound + bytes([30]) + b"Canari".ljust(246) + bytes([31])
    assert read_patch_timbres(data) == {(0, 29): "Frog", (0, 30): "Canari"}
    for damaged in (b"", data[:-1]):
        with pytest.raises(InvalidDataError):
            read_patch_timbres(damaged)

    first = struct.pack("<H", 12) + b"Frog      "
    data = struct.pack("<BBI", 29, 63, 14) + struct.pack("<BBI", 4, 64, 26) + b"\0\xff"
    data += first + struct.pack("<H", 12) + b"Gong\0\0\0\0\0\0"
    assert read_ail_timbres(data) == {(63, 29): "Frog", (64, 4): "Gong"}
    assert read_ail_timbres(b"") == {}


# -- XMIDI -----------------------------------------------------------------------------------


FIRST = b"\xb1\x72\x3f\xc1\x1d\x91\x3c\x40\x3c\x3c\xff\x2f\0"  # bank 63, half a second
SECOND = b"\xc2\x05\x92\x40\x40\x78\x78\xff\x2f\0"


def test_each_sequence_is_a_song_of_its_own() -> None:
    data = xmidi(FIRST, SECOND)
    first, second = map(Song.from_bytes, XMIDIConverter.sequences(data))
    assert notes(first) == [(0, 1, 0x3C)] and first.seconds == pytest.approx(0.5)
    assert notes(second) == [(0, 2, 0x40)] and second.seconds == pytest.approx(1)
    assert b"\xb1\x72\x3f" not in first.to_bytes()
    kept = Song.from_bytes(XMIDIConverter.sequences(data, keep_banks=True)[0])
    assert (0, b"\xb1\x72\x3f") in kept.tracks[0]
    assert XMIDIConverter.sequences(b"nothing") == []


def test_u7_music_export_separates_the_sequences(tmp_path: Path) -> None:
    source = tmp_path / "ENDSCORE.XMI"
    source.write_bytes(xmidi(FIRST, SECOND))
    assert convert_xmidi_file(str(source), str(tmp_path / "out"), target="gm")
    files = sorted((tmp_path / "out").iterdir())
    assert [file.name for file in files] == ["ENDSCORE_0.MID", "ENDSCORE_1.MID"]
    assert programs(Song.from_bytes(files[1].read_bytes())) == [(2, gm_program(5))]
    source.write_bytes(xmidi(FIRST))
    assert convert_xmidi_file(str(source), str(tmp_path / "one"))
    assert [file.name for file in (tmp_path / "one").iterdir()] == ["ENDSCORE.MID"]
    source.write_bytes(b"FORM" + bytes(30))
    assert not convert_xmidi_file(str(source), str(tmp_path / "none"))


# -- Ultima VI ---------------------------------------------------------------------------------

VOICES = "file.\r\n\r\n8: Stones   (2/7,3/33)\r\n0: Rule Britannia  (2/13)\r\n"


def test_the_voices_midi_dat_gives_a_song() -> None:
    voices = midi_voices(VOICES)
    assert voices == {"Stones": [(1, 6), (2, 32)], "Rule Britannia": [(1, 12)]}
    assert set(voices) <= set(U6_SONGS.values())


def test_an_adlib_song_as_midi() -> None:
    song = Song.from_bytes(
        song_to_midi(
            b"\x83\0"
            + bytes(11)
            + b"\x70\0\x73\1\x33\x28"  # two instruments, one quiet
            b"\x81\2\x18\0\xf0"  # the part at 24, twice
            b"\x10\x81\x82\x1e"  # C of octave 4, half a second
            b"\x13\x8e\x23\x96\x82\x1e\0\0\x03\0\xf0",  # A sharp, then A flat... and off
            [(1, 6), (2, 32)],
        )
    )
    assert song.seconds == pytest.approx(2)
    assert notes(song) == [
        (0, 1, 60), (30, 2, 70), (30, 2, 68),
        (60, 1, 60), (90, 2, 70), (90, 2, 68),
    ]  # fmt: skip
    assert programs(song) == [(1, 6), (2, 32)]
    loud = [m[2] for _t, m in song.tracks[0] if m[0] == 0x91]
    quiet = [m[2] for _t, m in song.tracks[0] if m[0] == 0x92]
    assert loud == [127, 127] and set(quiet) == {23}  # 40 steps of 0.75 dB less
    struck = sum(1 for _t, m in song.tracks[0] if m[0] & 0xF0 == 0x90)
    assert struck == sum(1 for _t, m in song.tracks[0] if m[0] & 0xF0 == 0x80)


@pytest.mark.parametrize(
    "damaged",
    [b"", b"\x10\x81", b"\x90\0\xf0", b"\x81\2\0\0\xf0", b"\x87\0\xf0"],
    ids=["empty", "no end", "no such command", "round forever", "no such part"],
)
def test_a_damaged_adlib_song(damaged: bytes) -> None:
    with pytest.raises(InvalidDataError):
        song_to_midi(damaged)
