"""The sound of a film on the stage: played beside its pictures, and kept together with them.

It's off until the user turns it on, and then stays on for the next film. The pictures go by the
clock and the sound by the player's own, so they drift. A little is put right on the pictures, where
nobody notices; when one was moved to somewhere else, the sound goes there."""

from __future__ import annotations

import itertools
from time import monotonic

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop.backend.player import SoundPlayer
from titan_desktop.backend.stage import Stage

NEAR, FAR = 0.06, 1.0  # seconds: less apart is together, more is another place
SETTLE = (
    0.4  # how long the player may still say where it was before it was sent elsewhere
)

_ids = itertools.count(1)


class Soundtrack(QObject):
    changed = Signal()

    def __init__(
        self, stage: Stage, player: SoundPlayer, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._stage, self._player = stage, player
        self._on = False
        self._show = None  # what the sound is of
        self._key = "film", 0  # what the player calls it
        self._started = False  # it plays, or has come to its end before the pictures
        self._sent = 0.0  # when it was last sent somewhere
        for signal in (
            stage.shownChanged,
            stage.runChanged,
            player.changed,
            player.moved,
        ):
            signal.connect(self._keep_up)
        stage.sought.connect(self._go_there)

    @property
    def _state(self) -> str:
        return self._player.state if self._player.key == self._key else "stopped"

    def _keep_up(self) -> None:
        """Have the player do what the stage does."""
        stage, player = self._stage, self._player
        if stage.on_show is not self._show:
            self._stop()
            self._show, self._key = stage.on_show, ("film", next(_ids))
            self.changed.emit()
        state = self._state
        if not (self._on and self.available and stage.here):
            self._stop()
        elif state == "stopped":
            if stage.moves and not self._started:
                self._started = True
                player.play(self._key, self._show.sound)
        elif state == "playing":
            self._together() if stage.moves else player.toggle()
        elif state == "paused" and stage.moves:
            self._send()
            player.toggle()
        elif state == "failed":
            self.changed.emit()

    def _together(self) -> None:
        if monotonic() - self._sent < SETTLE:
            return
        apart = abs(self._player.position - self._stage.place)
        if apart >= FAR:
            self._send()
        elif apart > NEAR:
            self._stage.follow(self._player.position)

    def _send(self) -> None:
        self._sent = monotonic()
        self._player.seek(self._stage.place)

    def _go_there(self) -> None:
        """The pictures are somewhere else, or at their start again."""
        if self._state in ("playing", "paused"):
            self._send()
        elif self._state == "stopped":
            self._started = False
            self._keep_up()

    def _stop(self) -> None:
        self._started = False
        if self._player.key == self._key and self._player.busy:
            self._player.stop()

    # -- QML API ---------------------------------------------------------
    @Property(bool, notify=changed)
    def available(self) -> bool:
        """Whether what is on the stage has a sound."""
        return self._show is not None and self._show.sound is not None

    @Property(bool, notify=changed)
    def on(self) -> bool:
        return self._on

    @Property(str, notify=changed)
    def error(self) -> str:
        """Why it can't be heard."""
        return self._player.error if self._on and self._state == "failed" else ""

    @Property(QObject, constant=True)
    def player(self) -> SoundPlayer:
        """For its volume."""
        return self._player

    @Slot()
    def toggle(self) -> None:
        self._on = not self._on
        if not self._on:
            self._stop()
        self._started = False
        self._keep_up()
        self.changed.emit()
