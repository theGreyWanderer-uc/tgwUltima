"""Plays a sound file with what the system brings, on a thread of its own.

=================  ==========================================================
Windows            WAV and MP3 through Media Foundation (``mfplay.dll``), MIDI
                   through its built-in instruments (``winmm.dll``)
everything else    ``ffplay`` or ``mpv``, where one is installed
=================  ==========================================================

So Ogg files play on Windows only with one of those programs, and MIDI only on Windows;
:func:`can_play` says so before anything is tried, and a page offers the user's own player.
Qt has a player too (QtMultimedia), but in a package of 150 MB, and not for MIDI.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol, Sequence

TICK = 0.1  # seconds between two looks at how far a sound is
START_LIMIT = 5.0  # how long a player may take to open a file


class PlaybackError(Exception):
    """The system can't play a file; the text says why."""


@dataclass(frozen=True)
class Status:
    token: int  # which :meth:`Player.play` it's about
    state: str  # "playing", "paused", "stopped" or "failed"
    position: float = 0.0  # seconds
    error: str = ""


class Engine(Protocol):
    """One open file. All calls come from the same thread."""

    def open(self, path: Path, volume: float) -> None: ...

    def play(self, start: float | None = None) -> None:
        """From *start* seconds, or on from where it is."""

    def pause(self) -> None: ...

    def seek(self, seconds: float) -> None:
        """While it's held: go there, without a sound."""

    def playing(self) -> bool:
        """Whether it plays; ``False`` once it has come to its end."""

    def position(self) -> float: ...

    def set_volume(self, volume: float) -> None:
        """From 0 to 1."""

    def close(self) -> None: ...


# -- Windows: recordings -------------------------------------------------------
class MediaFoundation:
    """``IMFPMediaPlayer``: one flat function that gives a COM object, called by the places its
    methods have (``mfplay.h``)."""

    _RELEASE = 2
    _PLAY, _PAUSE, _SET_POSITION, _GET_POSITION, _GET_STATE = 3, 4, 7, 8, 13
    _ITEM_FROM_URL, _SET_ITEM, _SET_VOLUME, _SHUTDOWN = 14, 16, 20, 38
    _EMPTY, _PLAYING = 0, 2
    _FREE_THREADED = 1  # no window messages: this thread has no loop for them
    _INT64, _UINT64 = (
        20,
        21,
    )  # what a PROPVARIANT holds; a position is in units of 100 ns

    def __init__(self) -> None:
        import ctypes

        class PropVariant(ctypes.Structure):
            _fields_ = [
                ("kind", ctypes.c_ushort),
                ("reserved", ctypes.c_ushort * 3),
                ("value", ctypes.c_longlong),
                ("rest", ctypes.c_longlong),
            ]

        self._c = ctypes
        self._variant = PropVariant
        self._by_time = ctypes.create_string_buffer(
            16
        )  # GUID_NULL: a position is a time
        self._player = ctypes.c_void_p()
        self._item = ctypes.c_void_p()
        self._started = 0.0

    def _call(self, thing: Any, method: int, *args: Any) -> int:
        c = self._c
        table = c.cast(thing, c.POINTER(c.POINTER(c.c_void_p))).contents
        kinds = [type(arg) for arg in args]
        return c.WINFUNCTYPE(c.c_long, c.c_void_p, *kinds)(table[method])(thing, *args)

    def _pointer(self, thing: Any) -> Any:
        return self._c.cast(self._c.pointer(thing), self._c.c_void_p)

    def _state(self) -> int:
        state = self._c.c_int()
        self._call(self._player, self._GET_STATE, self._pointer(state))
        return state.value

    def open(self, path: Path, volume: float) -> None:
        c = self._c
        c.windll.ole32.CoInitializeEx(None, 0)  # again on the same thread does nothing
        try:
            library = c.windll.mfplay
        except OSError as error:  # Windows "N" comes without it
            raise PlaybackError("This Windows has no media player.") from error
        if library.MFPCreateMediaPlayer(
            None, 0, self._FREE_THREADED, None, None, c.byref(self._player)
        ):
            raise PlaybackError("Windows' media player doesn't start.")
        self.set_volume(volume)
        if self._call(
            self._player,
            self._ITEM_FROM_URL,
            c.c_wchar_p(str(path)),
            c.c_int(1),
            c.c_size_t(0),
            self._pointer(self._item),
        ):
            raise PlaybackError("Windows can't play this file.")
        self._call(self._player, self._SET_ITEM, self._item)
        limit = time.monotonic() + START_LIMIT
        while self._state() == self._EMPTY:  # it loads on a thread of its own
            if time.monotonic() > limit:
                raise PlaybackError("Windows can't play this file.")
            time.sleep(0.005)

    def play(self, start: float | None = None) -> None:
        if start is not None:
            self.seek(start)
        self._call(self._player, self._PLAY)
        self._started = time.monotonic()

    def pause(self) -> None:
        self._call(self._player, self._PAUSE)

    def seek(self, seconds: float) -> None:
        place = self._variant(kind=self._INT64, value=int(seconds * 1e7))
        self._call(
            self._player,
            self._SET_POSITION,
            self._pointer(self._by_time),
            self._pointer(place),
        )

    def playing(self) -> bool:
        # It takes a moment until it says that it plays.
        return self._state() == self._PLAYING or time.monotonic() - self._started < 0.3

    def position(self) -> float:
        place = self._variant()
        failed = self._call(
            self._player,
            self._GET_POSITION,
            self._pointer(self._by_time),
            self._pointer(place),
        )
        return 0.0 if failed else place.value / 1e7

    def set_volume(self, volume: float) -> None:
        self._call(self._player, self._SET_VOLUME, self._c.c_float(volume))

    def close(self) -> None:
        if self._player:
            self._call(self._player, self._SHUTDOWN)
        for thing in (self._item, self._player):
            if thing:
                self._call(thing, self._RELEASE)
        self._item, self._player = self._c.c_void_p(), self._c.c_void_p()


# -- Windows: MIDI -------------------------------------------------------------
Message = tuple[int, bytes]  # when, in ticks, and a MIDI message; titan's ``Event``


def merged(tracks: Iterable[Iterable[Message]]) -> list[Message]:
    """The messages of all tracks a device can play, and the tempos, in their order."""
    kept = (
        event
        for track in tracks
        for event in track
        if event[1][0] < 0xF0 or event[1][:2] == b"\xff\x51"
    )
    return sorted(kept, key=lambda event: event[0])


def from_tick(messages: Sequence[Message], tick: int) -> list[Message]:
    """What to send to go on at *tick*: every channel as the messages before it left it, without
    their notes, then the rest."""
    state: dict[tuple[int, ...], bytes] = {
        (0xC0 | channel,): bytes((0xC0 | channel, 0)) for channel in range(16)
    }
    rest = []
    for at, message in messages:
        kind = message[0] & 0xF0
        if at >= tick:
            rest.append((at, message))
        elif message[0] == 0xFF or kind in (
            0xC0,
            0xD0,
            0xE0,
        ):  # tempo, program, pressure, bend
            state[(message[0],)] = message
        elif kind == 0xB0:
            state[(message[0], message[1])] = message
    return [(tick, message) for message in state.values()] + rest


def tick_at(messages: Sequence[Message], division: int, seconds: float) -> int:
    """The tick that sounds *seconds* after the start."""
    tick, tempo, left = 0, 500_000, seconds * 1e6
    for at, message in messages:
        if message[0] != 0xFF:
            continue
        lasts = (at - tick) * tempo / division
        if lasts > left:
            break
        tick, tempo, left = at, int.from_bytes(message[2:5], "big"), left - lasts
    return tick + round(left * division / tempo)


class Sequencer:
    """MIDI files, sent as a stream of messages to the system's instruments (``winmm.dll``,
    ``midiStream...``). Windows' own command for them, MCI, takes two seconds to open a song."""

    _MAPPER = 0xFFFFFFFF  # the device the user set; without a tool for it, Windows' own
    _OWN = 0  # and that one's number, which takes a volume
    _SET_DIVISION = 0x80000001
    _DONE = 1
    _TEMPO, _NOTHING = 1 << 24, 2 << 24
    _AT_ONCE = 5000  # events of 12 bytes in one buffer, which may have 64 KB

    def __init__(self) -> None:
        import ctypes as c

        class Header(c.Structure):
            _fields_ = [
                ("data", c.c_void_p),
                ("size", c.c_uint32),
                ("used", c.c_uint32),
                ("user", c.c_void_p),
                ("flags", c.c_uint32),
                ("next", c.c_void_p),
                ("reserved", c.c_void_p),
                ("offset", c.c_uint32),
                ("more", c.c_void_p * 8),
            ]

        self._c, self._header = c, Header
        self._mm = c.WinDLL("winmm")  # its own copy: the types below are only for this
        self._stream = c.c_void_p()
        for name, *kinds in (
            ("midiStreamOut", c.c_void_p, c.c_uint32),
            ("midiOutPrepareHeader", c.c_void_p, c.c_uint32),
            ("midiOutUnprepareHeader", c.c_void_p, c.c_uint32),
            ("midiStreamRestart",),
            ("midiStreamStop",),
            ("midiStreamClose",),
            ("midiOutReset",),
            ("midiStreamProperty", c.c_void_p, c.c_uint32),
            ("midiStreamPosition", c.c_void_p, c.c_uint32),
            ("midiOutSetVolume", c.c_uint32),
        ):
            getattr(self._mm, name).argtypes = [c.c_void_p, *kinds]
        self._messages: list[Message] = []
        self._division = 1
        self._end = 0  # the song's last tick
        self._sent: list[
            tuple[Any, Any]
        ] = []  # the buffers Windows works on, with their headers
        self._at = 0.0  # where it started
        self._volume = 1.0

    def _check(self, code: int) -> None:
        if code:
            why = self._c.create_unicode_buffer(256)
            self._mm.midiOutGetErrorTextW(code, why, 256)
            raise PlaybackError(f"Windows can't play music: {why.value or code}")

    def open(self, path: Path, volume: float) -> None:
        from titan.errors import InvalidDataError
        from titan.midi import Song

        c = self._c
        try:
            song = Song.from_bytes(path.read_bytes())
        except InvalidDataError as error:
            raise PlaybackError(f"This MIDI file is damaged: {error}") from error
        self._messages, self._division = merged(song.tracks), song.division
        self._end = max((track[-1][0] for track in song.tracks if track), default=0)
        self._volume = volume
        device = c.c_uint32(self._MAPPER)
        self._check(
            self._mm.midiStreamOpen(
                c.byref(self._stream), c.byref(device), 1, None, None, 0
            )
        )
        division = (c.c_uint32 * 2)(8, self._division)
        self._check(
            self._mm.midiStreamProperty(self._stream, division, self._SET_DIVISION)
        )

    def play(self, start: float | None = None) -> None:
        self.pause()
        c = self._c
        self._at = self._at if start is None else start
        tick = min(tick_at(self._messages, self._division, self._at), self._end)
        words = []
        for at, message in [*from_tick(self._messages, tick), (self._end, b"")]:
            if not message:
                event = (
                    self._NOTHING
                )  # it ends when the song does, not with its last note
            elif message[0] == 0xFF:
                event = self._TEMPO | int.from_bytes(message[2:5], "big")
            else:
                event = int.from_bytes(message[:3], "little")
            words += (max(0, at - tick), 0, event)
            tick = max(tick, at)
        size = 3 * self._AT_ONCE
        for part in range(0, len(words), size):
            data = (c.c_uint32 * len(words[part : part + size]))(
                *words[part : part + size]
            )
            header = self._header(
                data=c.addressof(data), size=c.sizeof(data), used=c.sizeof(data)
            )
            self._check(
                self._mm.midiOutPrepareHeader(
                    self._stream, c.byref(header), c.sizeof(header)
                )
            )
            self._sent.append((header, data))
            self._check(
                self._mm.midiStreamOut(self._stream, c.byref(header), c.sizeof(header))
            )
        self.set_volume(self._volume)
        self._check(self._mm.midiStreamRestart(self._stream))

    def pause(self) -> None:
        if not self._sent:
            return
        self._at = self.position()
        self._mm.midiStreamStop(self._stream)  # it lets go of the buffers
        self._mm.midiOutReset(self._stream)
        for header, _data in self._sent:
            self._mm.midiOutUnprepareHeader(
                self._stream, self._c.byref(header), self._c.sizeof(header)
            )
        self._sent.clear()

    def seek(self, seconds: float) -> None:
        self._at = seconds

    def playing(self) -> bool:
        return bool(self._sent) and not self._sent[-1][0].flags & self._DONE

    def position(self) -> float:
        if not self._sent:
            return self._at
        time_ = (self._c.c_uint32 * 3)(1)  # in milliseconds
        self._mm.midiStreamPosition(self._stream, time_, self._c.sizeof(time_))
        return self._at + (time_[1] / 1000 if time_[0] == 1 else 0)

    def set_volume(self, volume: float) -> None:
        self._volume = volume
        one = int(volume * 0xFFFF)
        if self._mm.midiOutSetVolume(self._stream, one << 16 | one):
            self._mm.midiOutSetVolume(self._OWN, one << 16 | one)

    def close(self) -> None:
        if self._stream:
            self.pause()
            self._mm.midiStreamClose(self._stream)
            self._stream = self._c.c_void_p()


# -- a program for it ----------------------------------------------------------
def _ffplay(program: str, path: Path, start: float, volume: float) -> list[str]:
    return [
        program,
        "-nodisp",
        "-autoexit",
        "-loglevel",
        "quiet",
        "-ss",
        f"{start:.3f}",
        "-volume",
        f"{volume * 100:.0f}",
        str(path),
    ]


def _mpv(program: str, path: Path, start: float, volume: float) -> list[str]:
    return [
        program,
        "--no-config",
        "--no-video",
        "--really-quiet",
        f"--start={start:.3f}",
        f"--volume={volume * 100:.0f}",
        "--",
        str(path),
    ]


PROGRAMS = {"ffplay": _ffplay, "mpv": _mpv}


class Program:
    """A player without a window. It takes no orders while it plays, so each one starts it
    again from the same place."""

    def __init__(
        self, program: str, line: Callable[[str, Path, float, float], list[str]]
    ) -> None:
        self._program, self._line = program, line
        self._path = Path()
        self._volume = 1.0
        self._at = 0.0  # where it started
        self._since = 0.0  # and when
        self._running: subprocess.Popen | None = None

    def open(self, path: Path, volume: float) -> None:
        self._path, self._volume = path, volume

    def play(self, start: float | None = None) -> None:
        self.pause()
        self._at = self._at if start is None else start
        hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        none = subprocess.DEVNULL
        try:
            self._running = subprocess.Popen(
                self._line(self._program, self._path, self._at, self._volume),
                stdin=none,
                stdout=none,
                stderr=none,
                creationflags=hidden,
            )
        except OSError as error:
            raise PlaybackError(
                f"{Path(self._program).stem} doesn't start: {error}"
            ) from error
        self._since = time.monotonic()

    def pause(self) -> None:
        if self._running is not None:
            self._at = self.position()
            self._running.terminate()
            self._running.wait()
            self._running = None

    def seek(self, seconds: float) -> None:
        self._at = seconds

    def playing(self) -> bool:
        if self._running is None or self._running.poll() is None:
            return self._running is not None
        if self._running.returncode:
            raise PlaybackError(f"{Path(self._program).stem} can't play this file.")
        return False

    def position(self) -> float:
        return self._at + (
            time.monotonic() - self._since if self._running is not None else 0
        )

    def set_volume(self, volume: float) -> None:
        self._volume = volume
        if self._running is not None:
            self.play()

    def close(self) -> None:
        self.pause()


def engine_for(extension: str) -> Engine | None:
    """What plays files with that *extension* here (``"wav"``, ``"mp3"``, ``"ogg"``, ``"mid"``);
    ``None`` = nothing does."""
    if sys.platform == "win32" and extension == "mid":
        return Sequencer()
    if sys.platform == "win32" and extension in ("wav", "mp3"):
        return MediaFoundation()
    if extension == "mid":
        return None  # neither program has instruments
    for name, line in PROGRAMS.items():
        program = shutil.which(name)
        if program:
            return Program(program, line)
    return None


def can_play(extension: str) -> bool:
    return engine_for(extension) is not None


# -- the player ----------------------------------------------------------------
class Player:
    """Plays one file at a time. Its methods return at once; *report* hears what comes of them,
    on the player's thread."""

    def __init__(self, report: Callable[[Status], None]) -> None:
        self._report = report
        self._orders: deque[tuple[str, Any]] = deque()
        self._waiting = threading.Condition()
        self._thread: threading.Thread | None = None
        self._token = 0
        self._volume = 1.0

    # -- any thread --------------------------------------------------------
    def play(self, path: Path) -> int:
        """Play *path* from its start; what played before ends. Returns the token its reports
        have."""
        self._token += 1
        self._order("play", (self._token, path))
        return self._token

    def pause(self) -> None:
        self._order("pause")

    def resume(self) -> None:
        self._order("resume")

    def seek(self, seconds: float) -> None:
        self._order("seek", max(0.0, seconds))

    def stop(self) -> None:
        self._order("stop")

    def set_volume(self, volume: float) -> None:
        self._volume = min(1.0, max(0.0, volume))
        self._order("volume", self._volume)

    def close(self) -> None:
        """Stop, and wait until the file is let go."""
        thread, self._thread = self._thread, None
        if thread is not None:
            with self._waiting:
                self._orders.append(("quit", None))
                self._waiting.notify()
            thread.join(START_LIMIT + 1)

    def _order(self, what: str, value: Any = None) -> None:
        if self._thread is None:
            if what != "play":
                return  # nothing plays yet
            self._thread = threading.Thread(
                target=self._run, name="player", daemon=True
            )
            self._thread.start()
        with self._waiting:
            if what in ("play", "stop"):
                self._orders.clear()  # they were about what ends now
            elif (
                self._orders
                and self._orders[-1][0] == what
                and what in ("seek", "volume")
            ):
                self._orders.pop()  # a slider is dragged: only where it is now counts
            self._orders.append((what, value))
            self._waiting.notify()

    # -- the player's thread -----------------------------------------------
    def _next(self, wait: float | None) -> tuple[str, Any]:
        with self._waiting:
            if not self._orders:
                self._waiting.wait(wait)
            return self._orders.popleft() if self._orders else ("", None)

    def _run(self) -> None:
        engine: Engine | None = None
        token, state = 0, "stopped"

        def end(error: str = "") -> None:
            nonlocal engine, state
            if engine is not None:
                engine.close()
                state = "failed" if error else "stopped"
                engine = None
                self._report(Status(token, state, error=error))

        while True:
            what, value = self._next(TICK if state == "playing" else None)
            try:
                if what == "quit":
                    end()
                    return
                if what == "play":
                    if engine is not None:
                        engine.close()  # without a word: the next one plays already
                        engine = None
                    token, path = value
                    state = "stopped"
                    engine = engine_for(path.suffix[1:].lower())
                    if engine is None:
                        self._report(
                            Status(
                                token,
                                "failed",
                                error="Nothing here plays this kind of file.",
                            )
                        )
                        continue
                    engine.open(path, self._volume)
                    engine.play(0.0)
                    state = "playing"
                if engine is None:
                    continue
                if what == "stop":
                    end()
                    continue
                if what == "pause" and state == "playing":
                    engine.pause()
                    state = "paused"
                elif what == "resume" and state == "paused":
                    engine.play()
                    state = "playing"
                elif what == "seek":
                    (engine.play if state == "playing" else engine.seek)(value)
                    self._report(
                        Status(token, state, value)
                    )  # it says so itself only later
                    continue
                elif what == "volume":
                    engine.set_volume(value)
                if state == "playing" and not engine.playing():
                    end()
                else:
                    self._report(Status(token, state, engine.position()))
            except (PlaybackError, OSError, ValueError) as error:
                end(str(error))
