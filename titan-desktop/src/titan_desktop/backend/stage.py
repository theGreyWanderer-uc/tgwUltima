"""The big picture of the 3D models and Animations pages: a 3D model that the mouse turns, or
a figure that moves (``adapter.figures.Show``).

titan draws in the background, and the window shows what is there. While something turns or
moves its pictures are coarse, so that they keep up; at rest a sharp one follows. What moves
goes by the clock: a picture that comes too late is left out, and those still ahead are
drawn meanwhile. Drawn ones are kept, so from the second round on nothing is missing.
"""

from __future__ import annotations

import itertools
from bisect import bisect_right
from dataclasses import dataclass, replace
from math import sqrt
from time import monotonic

from PySide6.QtCore import Property, QObject, QSize, QTimer, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from titan_desktop.adapter.cache import MemoryLru
from titan_desktop.adapter.figures import Eye, Show, place_text
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.pictures import as_image

COARSE_PIXELS = 360 * 360  # about 40 ms of titan's time
SHARP_PIXELS = 1000 * 800  # up to 600 ms
REST_MS = 160  # how long nothing turns before the sharp picture is drawn
KEPT_BYTES = 160 * 1024 * 1024
AHEAD = 60  # how many pictures ahead are drawn while it moves
ZOOMS = 0.5, 8.0
TURN_PER_PIXEL = 0.5  # degrees

_ids = itertools.count(1)
_on_show: dict[str, QImage] = {}  # address -> what is there now


class StageImages(QQuickImageProvider):
    """``image://stage/...``: the picture on a stage, which is drawn already."""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, address: str, size: QSize, requested: QSize) -> QImage:
        image = _on_show.get(address) or as_image(None)
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image


@dataclass(frozen=True)
class _Shot:
    """One picture to draw. The size and the eye are only for a 3D model."""

    number: int
    size: tuple[int, int] = (0, 0)
    eye: Eye = Eye()
    samples: int = 1


class Stage(QObject):
    shownChanged = Signal()  # something else is on the stage
    imageChanged = Signal()  # another picture of it
    eyeChanged = Signal()
    playingChanged = Signal()
    runChanged = Signal()  # it began to move, or stopped
    sought = (
        Signal()
    )  # it's at another place than the clock led to: moved there, or at its start again

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._id = next(_ids)
        self._serial = itertools.count(1)
        self._address = ""
        self._size = QSize()  # of the picture that shows
        self._shot: _Shot | None = None  # the one that shows
        self._show: Show | None = None
        self._starts: list[int] = [0]  # when each picture's time begins, and the end
        self._error = ""
        self._eye = Eye()
        self._box = (360, 360)  # in the screen's own pixels
        self._drawn: MemoryLru[QImage] = MemoryLru(
            100_000, max_weight=KEPT_BYTES, weigh=QImage.sizeInBytes
        )
        self._drawing: set[int] = (
            set()
        )  # the samples of those being drawn: one of each at a time
        self._number = 0
        self._playing = True  # what comes next moves at once, until it's held
        self._since = 0.0  # when picture 0 was due, while it moves
        self._clock = QTimer(self, singleShot=True)
        self._clock.timeout.connect(self._tick)
        self._rest = QTimer(self, singleShot=True, interval=REST_MS)
        self._rest.timeout.connect(self._draw)
        self._here = False  # the page is open

    # -- python API ------------------------------------------------------
    @property
    def eye(self) -> Eye:
        return self._eye

    def show(self, show: Show | None, keep: bool = False) -> None:
        """Put *show* on the stage, or nothing. *keep*: it's the same move from another side,
        and goes on where it is."""
        old = self._show
        if show is old:
            return
        self._show, self._error, self._shot = show, "", None
        self._drawn = MemoryLru(
            100_000, max_weight=KEPT_BYTES, weigh=QImage.sizeInBytes
        )
        self._starts = [0, *itertools.accumulate(show.times)] if show else [0]
        if not (keep and old and show and old.times == show.times):
            self._number = 0
            self._since = monotonic()
        if show is None:
            self._put(None)
        self.shownChanged.emit()
        self._restless()

    @property
    def on_show(self) -> Show | None:
        return self._show

    @property
    def here(self) -> bool:
        """Whether its page is open."""
        return self._here

    @property
    def place(self) -> float:
        """Where in the move it is, in seconds."""
        return (self._now if self.moves else self._starts[self._number]) / 1000

    def follow(self, seconds: float) -> None:
        """Go on from there: its sound is a little ahead or behind."""
        self._since = monotonic() - min(seconds, self.length / 1000)
        if self.moves:
            self._tick()

    def enter(self) -> None:
        self._here = True
        self._since = monotonic() - self._starts[self._number] / 1000
        self._restless()
        self.runChanged.emit()

    def leave(self) -> None:
        """The page is closed: nothing moves that nobody sees."""
        self._here = False
        self._clock.stop()
        self._rest.stop()
        self.runChanged.emit()

    def close(self) -> None:
        self.leave()
        self._show = None
        self._put(None)

    # -- the clock ---------------------------------------------------------
    @property
    def moves(self) -> bool:
        return (
            self._playing
            and self._here
            and self._show is not None
            and self.length > 0
            and not self._error
        )

    @property
    def _now(self) -> float:
        """Where in the move it is, in milliseconds."""
        return (monotonic() - self._since) * 1000 % self._starts[-1]

    def _tick(self) -> None:
        if not self.moves:
            return
        now, before = self._now, self._number
        self._number = min(bisect_right(self._starts, now), len(self._starts) - 1) - 1
        self._draw()
        if self.moves:  # it may have failed to draw
            self._clock.start(max(1, round(self._starts[self._number + 1] - now) + 1))
            if self._number < before - len(self._starts) // 2:
                self.sought.emit()

    # -- drawing -----------------------------------------------------------
    def _restless(self) -> None:
        """Something is new: a coarse picture now, and a sharp one when it stays so."""
        self._rest.start()
        if self.moves:
            self._tick()
        else:
            self._draw()

    def _wanted(self, number: int) -> _Shot:
        assert self._show is not None
        if not self._show.solid:
            return _Shot(number)
        coarse = self.moves or self._rest.isActive()
        width, height = self._box
        scale = min(
            1.0, sqrt((COARSE_PIXELS if coarse else SHARP_PIXELS) / (width * height))
        )
        size = max(16, round(width * scale)), max(16, round(height * scale))
        return _Shot(number, size, self._eye, 1 if coarse else 2)

    def _draw(self) -> None:
        """Show the picture that is due, or have it drawn; else have one drawn that comes next."""
        if self._show is None or not self._here or self._error:
            return
        shot = self._wanted(self._number)
        image = self._drawn.get(shot)
        if image is not None:
            self._put(image, shot)
            missing = self._ahead() if self.moves else None
        else:
            missing = shot
        if missing is not None and missing.samples not in self._drawing:
            self._start(missing, due=missing == shot)

    def _ahead(self) -> _Shot | None:
        """The next picture that isn't drawn yet, of those that will still be kept by then."""
        count = len(self._show.times)
        for step in range(1, min(count, AHEAD)):
            shot = self._wanted((self._number + step) % count)
            if self._drawn.get(shot) is None:
                return shot
        return None

    def _start(self, shot: _Shot, due: bool) -> None:
        show, drawn = self._show, self._drawn
        self._drawing.add(shot.samples)

        def done(image: QImage | None, error: str = "") -> None:
            self._drawing.discard(shot.samples)
            if show is not self._show:
                self._draw()  # something else is on the stage by now
                return
            if image is None:
                self._error = error
                self._clock.stop()
                self._put(None)
                self.shownChanged.emit()
                return
            drawn.get_or_create(shot, lambda: image)
            wanted = self._wanted(self._number)
            # Late, or seen from where the mouse was a moment ago: better than nothing new.
            if due and shot != wanted and shot.samples == wanted.samples:
                self._put(image, shot)
            self._draw()

        run_in_background(
            lambda: as_image(
                show.picture(shot.number, shot.size, shot.eye, shot.samples)
            ),
            done,
            lambda error: done(None, error.split("\n\n")[0]),
        )

    def _put(self, image: QImage | None, shot: _Shot | None = None) -> None:
        if shot is not None and shot == self._shot:
            return
        before, self._shot = self._address, shot
        self._address = f"{self._id}/{next(self._serial)}" if image is not None else ""
        if image is not None:
            _on_show[self._address] = image
            self._size = image.size()
        self.imageChanged.emit()
        _on_show.pop(before, None)

    # -- QML API ---------------------------------------------------------
    @Property(str, notify=imageChanged)
    def image(self) -> str:
        """The address of the picture on the stage; ``""`` = none yet."""
        return f"image://stage/{self._address}" if self._address else ""

    @Property(QSize, notify=imageChanged)
    def imageSize(self) -> QSize:
        """In pixels. A 3D model's fills the stage however large it is drawn."""
        return self._size

    @Property(int, notify=imageChanged)
    def number(self) -> int:
        """Which picture of the move shows."""
        return self._shot.number if self._shot else 0

    @Property(int, notify=shownChanged)
    def count(self) -> int:
        """How many pictures the move has; 1 = nothing moves, 0 = nothing is there."""
        return len(self._show.times) if self._show else 0

    @Property(bool, notify=shownChanged)
    def solid(self) -> bool:
        """Whether it is a 3D model, which can be turned."""
        return bool(self._show and self._show.solid)

    @property
    def length(self) -> int:
        """Milliseconds the move takes; 0 = nothing moves."""
        return self._starts[-1] if self.count > 1 else 0

    @Property(str, notify=imageChanged)
    def timeText(self) -> str:
        """``"0.4 / 1.2 s"``."""
        return place_text(self._starts[self.number], self.length) if self.length else ""

    @Property(str, notify=shownChanged)
    def error(self) -> str:
        """Why titan can't draw it."""
        return self._error

    @Property(bool, notify=playingChanged)
    def playing(self) -> bool:
        return self._playing

    @Property(int, notify=eyeChanged)
    def turn(self) -> int:
        """Degrees around the 3D model it is seen from: 0 = its front."""
        return round(self._eye.turn)

    @Property(int, notify=eyeChanged)
    def tilt(self) -> int:
        """Degrees above the 3D model it is seen from."""
        return round(self._eye.tilt)

    @Property(float, notify=eyeChanged)
    def zoom(self) -> float:
        return self._eye.zoom

    @Slot(float, float)
    def setBox(self, width: float, height: float) -> None:
        """How large the stage is, in the screen's own pixels."""
        box = max(16, round(width)), max(16, round(height))
        if box != self._box:
            self._box = box
            if self.solid:
                self._restless()

    @Slot(float, float)
    def drag(self, right: float, down: float) -> None:
        """The mouse has dragged the 3D model by so many pixels."""
        self.turnBy(-right * TURN_PER_PIXEL, down * TURN_PER_PIXEL)

    @Slot(float, float)
    def turnBy(self, turn: float, tilt: float) -> None:
        """Go around the 3D model, and up, by so many degrees."""
        self._look(
            replace(
                self._eye,
                turn=(self._eye.turn + turn + 180) % 360 - 180,
                tilt=max(-90.0, min(90.0, self._eye.tilt + tilt)),
            )
        )

    @Slot(float)
    def zoomBy(self, factor: float) -> None:
        self._look(
            replace(
                self._eye, zoom=max(ZOOMS[0], min(ZOOMS[1], self._eye.zoom * factor))
            )
        )

    @Slot()
    def resetView(self) -> None:
        self._look(Eye())

    def _look(self, eye: Eye) -> None:
        if eye != self._eye:
            self._eye = eye
            self.eyeChanged.emit()
            if self.solid:
                self._restless()

    @Slot()
    def toggle(self) -> None:
        """Hold it, or go on from there."""
        if self._playing:
            self._number = self.number  # the one in sight
        self._playing = not self._playing
        self._since = monotonic() - self._starts[self._number] / 1000
        self.playingChanged.emit()
        self._clock.stop()
        self._restless()
        self.runChanged.emit()

    @Slot(int)
    def seek(self, number: int) -> None:
        """Go to picture *number*; it's held there if it was."""
        if self._show is None or not 0 <= number < self.count:
            return
        self._number = number
        self._since = monotonic() - self._starts[number] / 1000
        self._restless()
        self.sought.emit()

    @Slot(int)
    def step(self, by: int) -> None:
        """Hold it, *by* pictures on from here."""
        if self.count > 1:
            if self._playing:
                self.toggle()
            self.seek((self._number + by) % self.count)
