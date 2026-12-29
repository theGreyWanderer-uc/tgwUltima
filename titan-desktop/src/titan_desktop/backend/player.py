"""The sound that plays: one for the app, whichever page started it."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Hashable

from PySide6.QtCore import Property, QObject, QSettings, Qt, Signal, Slot

from titan_desktop.adapter import player as pl
from titan_desktop.backend.background import run_in_background

_VOLUME = "sound/volume"


class SoundPlayer(QObject):
    changed = Signal()  # what plays, or whether it does
    moved = Signal()  # how far it is
    volumeChanged = Signal()
    _reported = Signal(object)  # from the player's thread to this one

    def __init__(
        self, settings: QSettings | None = None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        try:
            volume = int(settings.value(_VOLUME, 80)) if settings is not None else 80
        except (TypeError, ValueError):
            volume = 80
        self._volume = min(100, max(0, volume))
        self._reported.connect(self._on_report, Qt.ConnectionType.QueuedConnection)
        self._player = pl.Player(self._report)
        self._player.set_volume(self._volume / 100)
        self._key: Hashable = None  # what plays, or played last
        self._state = "stopped"
        self._position = 0.0
        self._error = ""
        self._path: Path | None = None  # its file, once titan wrote it
        self._asked = 0  # which start counts: the latest
        self._token = -1
        self._making = (
            threading.Lock()
        )  # one file at a time: titan computes in Python, as the window does

    # -- python API ------------------------------------------------------
    @property
    def key(self) -> Hashable:
        return self._key

    @property
    def path(self) -> Path | None:
        return self._path

    def play(self, key: Hashable, make: Callable[[], Path]) -> None:
        """Play what *key* stands for, from its start: *make* gives its file, off the UI thread."""
        self._player.stop()
        self._asked += 1
        asked = self._asked
        self._key, self._path, self._token = key, None, -1
        self._set("loading")

        def write() -> Path | None:
            with self._making:
                return (
                    make() if asked == self._asked else None
                )  # nobody waits for it any more

        def ready(path: Path | None) -> None:
            if asked != self._asked or path is None:
                return
            self._path = path
            if pl.can_play(path.suffix[1:].lower()):
                self._token = self._player.play(path)
            else:
                self._set("failed", self._cannot(path))

        run_in_background(
            write,
            ready,
            lambda error: (
                asked == self._asked and self._set("failed", error.split("\n\n")[0])
            ),
        )

    @staticmethod
    def _cannot(path: Path) -> str:
        kind = {"ogg": "Ogg files", "mid": "MIDI files"}.get(
            path.suffix[1:].lower(), "files of this kind"
        )
        return f"This system can't play {kind} by itself."

    def _report(self, status: pl.Status) -> None:
        try:
            self._reported.emit(status)
        except RuntimeError:  # the app quit meanwhile
            pass

    def _on_report(self, status: pl.Status) -> None:
        if status.token != self._token:
            return  # of one that was stopped, or another one plays by now
        self._set(status.state, status.error, status.position)

    def _set(self, state: str, error: str = "", position: float = 0.0) -> None:
        moved = position != self._position
        self._position = position
        if (state, error) != (self._state, self._error) or state == "loading":
            self._state, self._error = state, error
            self.changed.emit()
        if moved:
            self.moved.emit()

    def close(self) -> None:
        self._asked += 1
        self._token = -1
        self._player.close()

    # -- QML API ---------------------------------------------------------
    @Property(str, notify=changed)
    def state(self) -> str:
        """``"stopped"``, ``"loading"``, ``"playing"``, ``"paused"`` or ``"failed"``."""
        return self._state

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        """Whether something plays, is held, or is about to."""
        return self._state in ("loading", "playing", "paused")

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(float, notify=moved)
    def position(self) -> float:
        return self._position

    @Property(int, notify=volumeChanged)
    def volume(self) -> int:
        """From 0 to 100."""
        return self._volume

    @Slot(int)
    def setVolume(self, volume: int) -> None:
        volume = min(100, max(0, volume))
        if volume == self._volume:
            return
        self._volume = volume
        self._player.set_volume(volume / 100)
        if self._settings is not None:
            self._settings.setValue(_VOLUME, volume)
        self.volumeChanged.emit()

    @Slot()
    def toggle(self) -> None:
        """Hold what plays, or go on with it."""
        if self._state == "playing":
            self._player.pause()
        elif self._state == "paused":
            self._player.resume()

    @Slot(float)
    def seek(self, seconds: float) -> None:
        if self._state in ("playing", "paused"):
            self._player.seek(seconds)

    @Slot()
    def stop(self) -> None:
        self._asked += 1
        self._token = -1
        self._player.stop()
        self._set("stopped")
