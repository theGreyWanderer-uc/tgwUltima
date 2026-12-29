"""Sounds and music without a window: titan's lists, the files sounds are played from, and the
player with the system's engines (:mod:`titan_desktop.adapter.player`)."""

from __future__ import annotations

import os
import struct
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from titan_desktop import paths
from titan_desktop.adapter import player as pl
from titan_desktop.adapter import screens, sounds

REAL_ENGINE_FOR = pl.engine_for  # conftest puts a silent one in its place


def _opened(*names, extension="wav"):
    """A set as titan opens it: number 10 and on, a second long, whose files hold their number."""
    from titan.audio import Sound, SoundFile, SoundSet

    reads = []

    def read(index, gm):
        reads.append((index, gm))
        return SoundFile(bytes([index]) * 100, extension)

    opened = SoundSet(
        [
            Sound(10 + n, name, 1.0, "a note" if n else "")
            for n, name in enumerate(names)
        ],
        read,
    )
    return SimpleNamespace(opened=opened, reads=reads)


def test_sounds_come_from_titan(monkeypatch, tmp_path):
    from titan import _meta

    path = tmp_path / "MUSIC.FLX"
    path.write_bytes(b"12345")
    args = {"sound_set": "music", "numbers": "", "gm": "true"}
    sets = [
        _meta.SoundSetInfo("effects", "Sound effects", path, lambda: None),
        _meta.SoundSetInfo(
            "music",
            "Music",
            path,
            lambda: None,
            subject="music",
            noun="song",
            args=args,
            notes=("MUSIC.FLX",),
            mt32=True,
        ),
    ]
    monkeypatch.setattr(
        _meta,
        "list_sounds",
        lambda flavor, config, subject: [s for s in sets if s.subject == subject],
    )
    flavor = SimpleNamespace(titan=object())
    [effects] = screens.sounds(flavor, {}, "sounds").items
    [music] = screens.sounds(flavor, {}, "music").items
    assert (effects.key, effects.noun, effects.mt32) == ("effects", "sound", False)
    assert (music.title, music.noun, music.mt32, music.args, music.notes) == (
        "Music",
        "song",
        True,
        args,
        ("MUSIC.FLX",),
    )
    assert music.path == str(path) and music.stamp[1] == 5
    path.write_bytes(b"123456")
    assert (
        screens.sounds(flavor, {}, "music").items[0] != music
    )  # the file changed: read it again
    assert screens.sound_command("u7si", "music") == ("u7", "track-export")
    assert screens.sound_command("u7si", "sounds") == ("u7", "soundset-export")
    assert screens.sound_command("u6", "sounds") is None  # its music device makes them
    assert screens.sound_command("", "music") is None


@pytest.mark.parametrize("seconds, text", [
    (None, ""), (0, "0:00.0"), (0.42, "0:00.4"), (2.94, "0:02.9"), (3, "0:03"), (59.6, "1:00"), (125, "2:05"),
    (35702.4, "9:55:02"),
])  # fmt: skip
def test_lengths(seconds, text):
    assert sounds.length_text(seconds) == text


@pytest.fixture
def folder(monkeypatch):
    kept = sounds.PlayFolder()
    monkeypatch.setattr(sounds, "playing", kept)
    yield kept
    kept.clear()


def test_a_sound_becomes_a_file_once(folder):
    made = _opened("Bow, drawn", "")
    opened = sounds.Sounds(made.opened)
    bow, nameless = opened.entries
    assert (bow.number, bow.name, bow.seconds, bow.note, nameless.note) == (
        10,
        "Bow, drawn",
        1.0,
        "",
        "a note",
    )
    path = opened.file(bow)
    assert (path.name, path.read_bytes()) == ("0010_Bow_drawn.wav", b"\n" * 100)
    assert paths.cache_root() in path.parents
    assert opened.file(bow) == path and made.reads == [
        (10, True)
    ]  # with today's instruments
    path.unlink()  # somebody emptied the cache
    assert opened.file(bow) == path and path.is_file()
    other = sounds.Sounds(_opened("Bow, drawn").opened)
    assert other.file(other.entries[0]) != path  # another set has numbers of its own
    folder.clear()
    assert not path.parent.exists()


def test_the_files_stay_within_their_room(folder, monkeypatch):
    monkeypatch.setattr(sounds, "KEPT_BYTES", 250)
    opened = sounds.Sounds(_opened("a", "b", "c", "d").opened)
    first, second, third, fourth = opened.entries
    files = [opened.file(clip) for clip in (first, second)]
    opened.file(first)  # used again: it stays longer
    files += [opened.file(third)]
    assert [path.is_file() for path in files] == [True, False, True]


def test_nothing_is_written_once_the_app_closed(folder):
    """Reading a long song goes on when the window closes; its file would stay behind."""
    fake = _opened("Stones")
    read = fake.opened.read

    def closes_meanwhile(index, gm):
        sound = read(index, gm=gm)
        sounds.playing.clear()
        return sound

    opened = sounds.Sounds(fake.opened)
    opened._opened = SimpleNamespace(read=closes_meanwhile, sound=fake.opened.sound)
    with pytest.raises(OSError, match="closed"):
        opened.file(opened.entries[0])
    assert not [
        path for path in (paths.cache_root() / "playing").rglob("*") if path.is_file()
    ]


def test_leftovers_of_a_crash_go(folder):
    root = paths.cache_root() / "playing"
    for name, age in (("1", 2 * 24 * 3600), ("2", 60)):
        (root / name).mkdir(parents=True)
        (root / name / "a.wav").write_bytes(b"x")
        os.utime(root / name, (time.time() - age,) * 2)
    folder.put((1, 1), "b.wav", b"y")
    assert (
        not (root / "1").exists() and (root / "2").exists()
    )  # that desktop may still be open


# -- the player ----------------------------------------------------------------
class Listener:
    def __init__(self):
        self.said: list[pl.Status] = []
        self.player = pl.Player(self.said.append)

    def wait(self, *states):
        limit = time.monotonic() + 5
        while time.monotonic() < limit:
            if self.said and self.said[-1].state in states:
                return self.said[-1]
            time.sleep(0.005)
        raise AssertionError(f"never {states}: {self.said[-3:]}")


@pytest.fixture
def listener():
    made = Listener()
    yield made
    made.player.close()


def _file(folder: Path, name="a.wav", data=b"sound") -> Path:
    path = folder / name
    path.write_bytes(data)
    return path


def test_play_hold_and_go_on(listener, silence, tmp_path):
    player = listener.player
    player.pause()  # nothing plays: nothing happens, and no thread for it
    player.set_volume(0.5)
    assert player._thread is None
    token = player.play(_file(tmp_path))
    listener.wait("playing")
    [engine] = silence
    player.pause()
    held = listener.wait("paused")
    assert held.token == token and held.position < 5
    player.seek(30)
    while listener.said[-1].position != 30:
        time.sleep(0.005)
    assert listener.said[-1].state == "paused"
    player.resume()
    assert listener.wait("playing").position >= 30
    player.set_volume(7)
    while engine.calls[-1] != ("volume", 1.0):
        time.sleep(0.005)
    player.stop()
    assert listener.wait("stopped").error == ""
    assert engine.calls == [
        ("open", "a.wav", 0.5),
        ("play", 0.0),
        ("pause",),
        ("seek", 30),
        ("play", None),
        ("volume", 1.0),
        ("close",),
    ]


def test_a_sound_ends_by_itself_and_another_takes_over(listener, silence, tmp_path):
    player = listener.player
    player.play(_file(tmp_path))
    listener.wait("playing")
    second = player.play(_file(tmp_path, "b.mid"))
    while listener.said[-1].token != second:
        time.sleep(0.005)
    assert "stopped" not in {
        status.state for status in listener.said
    }  # the first one: not a word
    assert silence[0].calls[-1] == ("close",)
    silence[1].length = 0.0
    assert listener.wait("stopped").token == second


def test_a_dragged_slider_counts_where_it_is(listener, silence, tmp_path):
    player = listener.player
    player.play(_file(tmp_path))
    listener.wait("playing")
    with player._waiting:  # the player's thread can't take orders meanwhile
        for place in range(1, 50):
            player.seek(place)
    while ("play", 49) not in silence[0].calls:
        time.sleep(0.005)
    assert [call for call in silence[0].calls if call[0] == "play"] == [
        ("play", 0.0),
        ("play", 49),
    ]


def test_only_the_last_of_many_is_opened(listener, silence, tmp_path):
    """Someone clicks through a list faster than files open."""
    player = listener.player
    player.play(_file(tmp_path))
    listener.wait("playing")
    with player._waiting:
        for number in range(20):
            last = player.play(_file(tmp_path, f"{number}.wav"))
            player.seek(5)
            player.stop()
        last = player.play(_file(tmp_path, "last.wav"))
    while listener.said[-1].token != last:
        time.sleep(0.005)
    assert [engine.path.name for engine in silence] == ["a.wav", "last.wav"]


def test_what_cannot_be_played(listener, monkeypatch, tmp_path):
    def broken(self, path, volume):
        raise pl.PlaybackError("no such device")

    monkeypatch.setattr(type(pl.engine_for("wav")), "open", broken)
    listener.player.play(_file(tmp_path))
    assert listener.wait("failed").error == "no such device"
    monkeypatch.setattr(pl, "engine_for", lambda extension: None)
    assert not pl.can_play("ogg")
    listener.player.play(_file(tmp_path, "a.ogg"))
    while "kind of file" not in listener.said[-1].error:
        time.sleep(0.005)
    assert listener.said[-1].state == "failed"


# -- the engines ---------------------------------------------------------------
SONG = [
    (0, b"\xff\x51\x03\xd0\x90"),
    (0, b"\xc1\x05"),
    (0, b"\xb1\x07\x40"),
    (100, b"\x91\x3c\x40"),
    (200, b"\xff\x51\x07\xa1\x20"),
    (200, b"\xb1\x07\x20"),
    (300, b"\x81\x3c\x00"),
    (300, b"\xe1\x00\x50"),
    (400, b"\x91\x3e\x40"),
]
"""At 100 ticks a quarter note: a quarter of a second for each hundred, from 200 on half a
second."""


def test_the_tick_a_song_is_at():
    for seconds, tick in (
        (0, 0),
        (0.25, 100),
        (0.5, 200),
        (1.0, 300),
        (1.25, 350),
        (9, 1900),
    ):
        assert pl.tick_at(SONG, 100, seconds) == tick


def test_a_song_goes_on_in_the_middle():
    """With the instruments, loudness and tempo it has there, and without the notes before."""
    going = pl.from_tick(SONG, 300)
    assert going[-3:] == SONG[-3:]
    before = [message for tick, message in going[:-3]]
    assert {tick for tick, _message in going[:-3]} == {300}
    assert (
        before.count(b"\xc1\x05") == 1 and b"\xc0\x00" in before
    )  # the others: the first instrument
    assert b"\xb1\x07\x20" in before and b"\xb1\x07\x40" not in before
    assert b"\xff\x51\x07\xa1\x20" in before
    assert not [message for message in before if message[0] & 0xF0 in (0x80, 0x90)]


def test_the_tracks_of_a_song_become_one():
    tracks = [
        [(0, b"\xff\x03name"), (5, b"\x90\x3c\x40"), (9, b"\xff\x2f")],
        [(0, b"\xf0\x7e\xf7"), (2, b"\x91\x3c\x40"), (5, b"\x81\x3c\x00")],
    ]
    assert pl.merged(tracks) == [
        (2, b"\x91\x3c\x40"),
        (5, b"\x90\x3c\x40"),
        (5, b"\x81\x3c\x00"),
    ]


def test_who_plays_what(monkeypatch):
    monkeypatch.setattr(
        pl.shutil, "which", lambda name: f"/bin/{name}" if name == "mpv" else None
    )
    for system, kinds in (
        (
            "win32",
            {"wav": "MediaFoundation", "mp3": "MediaFoundation", "mid": "Sequencer"},
        ),
        ("linux", {"wav": "Program", "mp3": "Program", "mid": "NoneType"}),
    ):
        monkeypatch.setattr(pl.sys, "platform", system)
        for extension, engine in {**kinds, "ogg": "Program"}.items():
            if engine in ("MediaFoundation", "Sequencer") and os.name != "nt":
                continue  # they need Windows to be made at all
            assert type(REAL_ENGINE_FOR(extension)).__name__ == engine, (
                system,
                extension,
            )
    monkeypatch.setattr(pl.shutil, "which", lambda name: None)
    assert REAL_ENGINE_FOR("ogg") is None


def test_programs_are_started_without_a_window():
    path = Path("a.ogg")
    assert pl.PROGRAMS["ffplay"]("ffplay", path, 1.5, 0.25) == [
        "ffplay",
        "-nodisp",
        "-autoexit",
        "-loglevel",
        "quiet",
        "-ss",
        "1.500",
        "-volume",
        "25",
        "a.ogg",
    ]
    assert pl.PROGRAMS["mpv"]("mpv", path, 0, 1)[-3:] == ["--volume=100", "--", "a.ogg"]


def _wait(test):
    limit = time.monotonic() + 10
    while not test():
        assert time.monotonic() < limit
        time.sleep(0.01)


def test_a_program_plays(tmp_path):
    """One that writes down where it starts, and ends when the file says so."""
    script = _file(
        tmp_path,
        "player.py",
        b"""import sys, time
path, start, volume = sys.argv[1:]
open(path + ".log", "a").write(f"{float(start):.0f} {volume}\\n")
time.sleep(float(open(path).read()))
sys.exit(3 if start == "9.0" else 0)
""",
    )
    path = _file(tmp_path, "a.ogg", b"30")
    engine = pl.Program(
        sys.executable,
        lambda program, path, start, volume: [
            program,
            str(script),
            str(path),
            str(start),
            str(volume),
        ],
    )
    log = path.with_name("a.ogg.log")

    def lines():
        return log.read_text().splitlines() if log.is_file() else []

    engine.open(path, 0.5)
    assert not engine.playing() and engine.position() == 0
    engine.play(5.0)
    _wait(lambda: lines() == ["5 0.5"])
    assert engine.playing() and engine.position() >= 5
    engine.set_volume(0.25)  # it can't be told: it starts again there
    _wait(lambda: len(lines()) == 2)
    engine.pause()
    held = engine.position()
    assert held >= 5 and not engine.playing() and engine.position() == held
    engine.seek(20)
    path.write_text("0")
    engine.play()
    _wait(lambda: not engine.playing())
    assert lines()[-1] == "20 0.25"
    engine.play(9.0)
    with pytest.raises(pl.PlaybackError, match="can't play this file"):
        _wait(lambda: not engine.playing())
    engine.close()
    with pytest.raises(pl.PlaybackError, match="doesn't start"):
        pl.Program(str(tmp_path / "gone"), pl.PROGRAMS["mpv"]).play(0)


def _devices(kind: str) -> int:
    if sys.platform != "win32":
        return 0
    import ctypes

    return getattr(ctypes.windll.winmm, f"{kind}OutGetNumDevs")()


@pytest.mark.skipif(not _devices("wave"), reason="needs Windows and a sound device")
def test_windows_plays_recordings(tmp_path):
    """Silence, at volume 0."""
    rate = 8000
    head = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + rate,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        rate,
        rate,
        1,
        8,
        b"data",
        rate,
    )
    path = _file(tmp_path, "0001 Caf\u00e9.wav", head + b"\x80" * rate)
    _plays(pl.MediaFoundation(), path)
    path.unlink()  # it let go of the file
    engine = pl.MediaFoundation()
    with pytest.raises(pl.PlaybackError, match="can't play this file"):
        engine.open(_file(tmp_path, "bad.wav", b"no sound"), 0)
    engine.close()


@pytest.mark.skipif(not _devices("midi"), reason="needs Windows and its instruments")
def test_windows_plays_midi(tmp_path):
    """A song without a note."""
    track = (
        b"".join(b"\x30\xb0\x07\x00" for _ in range(20)) + b"\0\xff\x2f\0"
    )  # a second
    song = struct.pack(">4sIHHH4sI", b"MThd", 6, 0, 1, 480, b"MTrk", len(track)) + track
    folder = (
        tmp_path / ("d" * 60) / ("e" * 60)
    )  # longer than Windows' own MIDI player takes
    folder.mkdir(parents=True)
    _plays(pl.Sequencer(), _file(folder, "a.mid", song))
    engine = pl.Sequencer()
    with pytest.raises(pl.PlaybackError, match="damaged"):
        engine.open(_file(tmp_path, "bad.mid", b"no song"), 0)
    engine.close()


def _plays(engine, path):
    engine.open(path, 0)
    assert engine.position() == 0
    engine.play(0.0)
    _wait(lambda: engine.position() > 0.05)
    assert engine.playing()
    engine.pause()
    engine.seek(0.7)
    engine.play()
    _wait(lambda: engine.position() > 0.75)
    began = time.monotonic()
    _wait(lambda: not engine.playing())
    assert time.monotonic() - began < 2
    engine.close()
