"""An opened set of sounds or music (``titan.audio.SoundSet``), and the files its sounds are
played from.

titan gives a sound as a whole file in memory; players want one on disk. :data:`playing` keeps
those that were played last, in the desktop's cache.
"""

from __future__ import annotations

import itertools
import os
import shutil
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Hashable

from titan_desktop import paths
from titan_desktop.adapter.screens import SoundSet

KEPT_BYTES = 512 * 1024 * 1024
LEFTOVER_AGE = (
    24 * 3600
)  # a folder older than this is of a desktop that didn't close properly


Key = tuple[int, Hashable]  # an opened set (:data:`set_ids`) and which of its sounds
set_ids = itertools.count(1)


@dataclass(frozen=True)
class Clip:
    number: int
    name: str = ""
    seconds: float | None = None
    note: str = ""


class PlayFolder:
    """The files sounds are played from: a folder of this process, emptied when it ends."""

    def __init__(self) -> None:
        self._folder: Path | None = None
        self._files: OrderedDict[Key, tuple[Path, int]] = OrderedDict()
        self._lock = threading.Lock()
        self.turn = 0  # how often it was emptied

    def find(self, key: Key) -> Path | None:
        with self._lock:
            found = self._files.get(key)
            if found is None or not found[0].is_file():
                return None
            self._files.move_to_end(key)
            return found[0]

    def put(self, key: Key, name: str, data: bytes, turn: int | None = None) -> Path:
        """Write a file called *name*; the oldest ones go when there are too many bytes. Not when
        the folder was emptied since *turn*, before *data* was read: the app has closed."""
        with self._lock:
            if turn not in (None, self.turn):
                raise OSError("The sounds were closed.")
            path = self._root() / str(key[0]) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_name(path.name + ".part")
            part.write_bytes(data)
            part.replace(path)
            self._files[key] = path, len(data)
            weight = sum(size for _path, size in self._files.values())
            for old in list(self._files)[:-1]:
                if weight <= KEPT_BYTES:
                    break
                try:
                    self._files[old][0].unlink(missing_ok=True)
                except OSError:  # it is being played
                    continue
                weight -= self._files.pop(old)[1]
            return path

    def _root(self) -> Path:
        if self._folder is None:
            parent = paths.cache_root() / "playing"
            for left in parent.iterdir() if parent.is_dir() else ():
                if time.time() - left.stat().st_mtime > LEFTOVER_AGE:
                    shutil.rmtree(left, ignore_errors=True)
            self._folder = parent / str(os.getpid())
        return self._folder

    def clear(self) -> None:
        with self._lock:
            if self._folder is not None:
                shutil.rmtree(self._folder, ignore_errors=True)
            self._folder = None
            self._files.clear()
            self.turn += 1


playing = PlayFolder()  # one for the app


class Sounds:
    """An opened set."""

    def __init__(self, opened: Any) -> None:
        self.entries = tuple(
            Clip(s.index, s.name, s.seconds, s.note) for s in opened.sounds
        )
        self._opened = opened
        self._id = next(set_ids)

    def file(self, clip: Clip) -> Path:
        """*clip* as a file to play: music for an old device with the instruments today's have.
        Takes a few seconds for the longest (U9's music)."""
        from titan.audio import file_name

        key = self._id, clip.number
        found = playing.find(key)
        if found is None:
            turn = playing.turn
            sound = self._opened.read(clip.number, gm=True)
            name = f"{file_name(self._opened.sound(clip.number))}.{sound.extension}"
            found = playing.put(key, name, sound.data, turn)
        return found


def open_set(item: SoundSet) -> Sounds:
    """Read *item*. Takes a second or two for the largest."""
    return Sounds(item.open())


def length_text(seconds: float | None) -> str:
    """``"0:07"``, ``"1:02:30"``; ``"0:00.4"`` for less than a few seconds, ``""`` = not known."""
    if seconds is None:
        return ""
    if seconds < 3:
        return f"0:0{seconds:.1f}"
    whole = round(seconds)
    hours, minutes = whole // 3600, whole % 3600 // 60
    return (f"{hours}:{minutes:02d}" if hours else str(minutes)) + f":{whole % 60:02d}"
