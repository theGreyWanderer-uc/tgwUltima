"""Read Ultima VIII's movies: ``EINTRO.SKF`` and ``ENDGAME.SKF``.

A movie is a Flex archive. Entry 0 lists what happens when: three 16-bit words each, for the
number of pictures shown by then, the action and its argument, up to a picture of 0xFFFF.
Every other entry starts with a word that says what it is:

* 1: a palette, as in ``U8PAL.PAL``;
* 2: a picture, as a frame of a shape from its word for compression on. It is painted over
  the one before;
* 13: speech, with its size, rate and channels before the samples;
* 17: the subtitle of the speech that follows it: its height on the screen, then the text;
* 0: nothing.

How long a picture is shown isn't certain. The actions that set a speed (12 as a rule) fit what
is said if they count about 1/87 of a second, and those that wait if they count 1/15.
"""

from __future__ import annotations

__all__ = ["U8Movie", "U8MovieEvent"]

import struct
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from titan._film import Film
from titan.archives import open_archive
from titan.errors import InvalidDataError
from titan.u8.shape import U8Shape

SPEED, FADE_OUT, FADE_IN, WAIT, FADE_WHITE = 7, 8, 9, 12, 15
_PALETTE, _PICTURE, _SUBTITLE = 1, 2, 17
_TICK_MS = 11.5
_WAIT_MS = 1000 / 15
_FIRST_SPEED = 12
_SIZE = (200, 320)


@dataclass(frozen=True)
class U8MovieEvent:
    picture: int
    """How many pictures have been shown when it happens."""
    action: int
    argument: int


@dataclass(frozen=True)
class U8MovieStep:
    """What is on the screen for a time."""

    picture: Optional[int]
    """``None`` for a screen of one colour."""
    milliseconds: int
    white: bool = False


class U8Movie:
    """A movie's pictures, and what happens in it."""

    def __init__(self, entries: dict[int, bytes]) -> None:
        self.events = _events(entries.get(0, b""))
        self._pictures: list[bytes] = []
        self.subtitles: list[str] = []
        palettes: list[bytes] = []
        self._from: list[int] = []  # the first picture with each palette
        for number, data in sorted(entries.items()):
            if number == 0 or len(data) < 2:
                continue
            (kind,) = struct.unpack_from("<H", data)
            if kind == _PALETTE:
                if len(data) < 2 + 768:
                    raise InvalidDataError(f"entry {number}: the palette is cut off")
                colors = np.frombuffer(data, np.uint8, 768, 2).astype(np.uint16)
                palettes.append(
                    (colors * 255 // 63).clip(0, 255).astype("u1").tobytes()
                )
                self._from.append(len(self._pictures))
            elif kind == _PICTURE:
                self._pictures.append(data)
            elif kind == _SUBTITLE:
                text = data[6:].split(b"\0")[0].decode("cp437").strip()
                self.subtitles += [text] if text else []
        if not self._pictures or not palettes:
            raise InvalidDataError("not a movie: it has no pictures or no palette")

        def colors_of(number: int) -> bytes:
            return palettes[max(0, bisect_right(self._from, number) - 1)]

        self.film = Film(len(self._pictures), self._paint, colors_of)

    @classmethod
    def from_file(cls, path: str | Path) -> U8Movie:
        with open_archive(Path(path)) as archive:
            return cls({e.index: archive.read(e.index) for e in archive.entries})

    def _paint(self, number: int, before: Optional[np.ndarray]) -> np.ndarray:
        canvas = np.zeros(_SIZE, np.uint8) if before is None else before.copy()
        data = self._pictures[number]
        # A frame of a shape has eight bytes more before the same header.
        frame = U8Shape._parse_frame(bytes(8) + data[2:], 0, len(data) + 6)
        if frame.pixels is None:
            return canvas
        top, left = -frame.yoff, -frame.xoff
        rows = slice(max(0, -top), min(frame.height, _SIZE[0] - top))
        columns = slice(max(0, -left), min(frame.width, _SIZE[1] - left))
        part = frame.pixels[rows, columns]
        if part.size:
            below = canvas[
                top + rows.start : top + rows.stop,
                left + columns.start : left + columns.stop,
            ]
            np.copyto(below, part, where=part != 0xFF)
        return canvas

    def steps(self) -> list[U8MovieStep]:
        """What is shown one after the other. Fades are left out: the screen is dark, or
        white, at once."""
        found: list[U8MovieStep] = []
        speed, cover, white = _FIRST_SPEED, False, False
        events = sorted(self.events, key=lambda event: event.picture)
        at = 0
        for picture in range(len(self.film) + 1):
            shown = None if cover or not picture else picture - 1
            while at < len(events) and events[at].picture <= picture:
                event = events[at]
                at += 1
                if event.action == SPEED and event.argument:
                    speed = event.argument
                elif event.action in (FADE_OUT, FADE_WHITE):
                    cover, white = True, event.action == FADE_WHITE
                elif event.action == FADE_IN:
                    cover = False
                elif event.action == WAIT:
                    time = round(event.argument * _WAIT_MS)
                    found.append(U8MovieStep(shown, time, white and shown is None))
                shown = None if cover or not picture else picture - 1
            if picture < len(self.film):
                shown = None if cover else picture
                time = round(speed * _TICK_MS)
                found.append(U8MovieStep(shown, time, white and shown is None))
        return [step for step in found if step.milliseconds]


def _events(data: bytes) -> tuple[U8MovieEvent, ...]:
    found = []
    for values in struct.iter_unpack("<3H", data[: len(data) // 6 * 6]):
        if values[0] == 0xFFFF:
            break
        found.append(U8MovieEvent(*values))
    # What is left after the end of the pictures counts from 0 again.
    while len(found) > 1 and found[-1].picture < found[-2].picture:
        found.pop()
    return tuple(found)
