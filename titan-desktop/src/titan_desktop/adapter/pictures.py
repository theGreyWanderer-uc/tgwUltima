"""An opened set of sprites, tiles, gumps or story pictures, or a font
(``titan.pictures.PictureSet``), drawn when something asks.

Pages show pictures as images with an address, ``image://pictures/<token>/<number>/<frame>``.
The token stands for an opened set in one palette (:class:`Shelf`), so another palette is
another address and the page draws again.
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import dataclass
from typing import Any, Iterable, Protocol

from titan_desktop.adapter.cache import MemoryLru
from titan_desktop.adapter.screens import PictureSet

KEPT_BYTES = 128 * 1024 * 1024  # how much of what was drawn stays in memory
FIRST = "first"  # the frame of an address: the first worth seeing, for a thumbnail
THUMBNAIL = 64  # a thumbnail's box in pixels (PictureGrid.qml)
SAMPLE = "The quick brown fox jumps over the lazy dog. 0123456789"  # what shows a font when nothing is written


@dataclass(frozen=True)
class Picture:
    number: int
    name: str = ""
    frames: int = 1
    note: str = ""


@dataclass(frozen=True)
class Drawn:
    """A picture's frames as titan drew them (``titan.pictures.Frame``)."""

    frames: tuple[Any, ...] = ()
    first: int = 0  # the first frame worth seeing (:func:`_first`)
    error: str = ""

    @property
    def size(self) -> int:
        return sum(4 * f.image.width * f.image.height for f in self.frames)


@dataclass(frozen=True)
class Written:
    """A text in a font: a set of one picture."""

    text: str
    drawn: Drawn
    missing: str = ""  # the characters of the text that the font doesn't have

    def draw(self, number: int, palette: str = "") -> Drawn:
        return self.drawn


class Pictures:
    """An opened set. Any thread may draw: Qt loads thumbnails on one of its own."""

    def __init__(self, item: PictureSet, opened: Any, subject: str = "") -> None:
        self.subject = subject  # whose page shows the set ("sprites"), where that isn't the one asking
        self.entries = tuple(
            Picture(p.index, p.name, p.frames, p.note) for p in opened.pictures
        )
        self._opened = opened
        self._item = item
        self._drawn: MemoryLru[Drawn] = MemoryLru(
            100_000, max_weight=KEPT_BYTES, weigh=lambda drawn: drawn.size
        )
        self._drawing = (
            threading.Lock()
        )  # one at a time; what's drawn already doesn't wait for it

    def draw(self, number: int, palette: str = "") -> Drawn:
        """Picture *number* in the palette with that key; ``""`` = the set's own colours."""
        key = number, palette
        found = self._drawn.get(key)
        if found is None:
            with self._drawing:  # a thread that had to wait may find it drawn
                found = self._drawn.get_or_create(
                    key, lambda: self._draw(number, palette)
                )
        return found

    def _draw(self, number: int, palette: str) -> Drawn:
        from titan.errors import TitanError

        try:
            frames = tuple(self._opened.frames(number, self._colors(palette)))
        except (TitanError, OSError, IndexError) as error:
            return Drawn(error=str(error))
        return Drawn(frames, _first(frames))

    @property
    def line_height(self) -> int:
        """How many pixels apart the lines of a font are; 0 = it's no font."""
        return getattr(self._opened, "height", 0)

    def write(self, text: str, palette: str = "") -> Written:
        """*text* in this font; without any, one that shows what the font looks like."""
        from titan.errors import TitanError

        text = text or self._sample()
        try:
            with self._drawing:
                image = self._opened.write(text, self._colors(palette))
        except (TitanError, OSError) as error:
            return Written(text, Drawn(error=str(error)))
        return Written(
            text,
            Drawn((_Text(image),)),
            "".join(c for c in dict.fromkeys(text) if not self._has(c)),
        )

    def _has(self, character: str) -> bool:
        return character.isspace() or self._opened.code(character) in self._opened

    def _sample(self) -> str:
        """Some have only capitals, others only digits."""
        for text in (SAMPLE, SAMPLE.upper()):
            if all(map(self._has, text)):
                return text
        return "".join([p.name for p in self.entries if len(p.name) == 1][:60])

    def _colors(self, palette: str) -> Any:
        from titan.pictures import ColorTable

        choice = next((p for p in self._item.palettes if p.key == palette), None)
        return (
            ColorTable([tuple(bytes.fromhex(c[1:])) for c in choice.colors])
            if choice
            else None
        )


@dataclass(frozen=True)
class _Text:
    """A written text in the place of a ``titan.pictures.Frame``."""

    image: Any
    anchor: None = None
    name: str = ""


def _first(frames: tuple[Any, ...]) -> int:
    """The first frame that shows something: not the empty one many pictures start with, nor
    the single pixel that is the space of a font."""
    dot = -1
    for index, frame in enumerate(frames):
        left, top, right, bottom = frame.image.getbbox() or (0, 0, 0, 0)
        if (right - left) * (bottom - top) > 1:
            return index
        if right and dot < 0:
            dot = index
    return max(dot, 0)


def _thumbnail(image: Any) -> Any:
    """*image*, without its empty edges if it's too large for a thumbnail: a hat on a paper doll
    is a small thing on a picture as large as the doll."""
    return (
        image.crop(image.getbbox() or (0, 0, 1, 1))
        if max(image.size) > THUMBNAIL
        else image
    )


def open_set(item: PictureSet) -> Pictures:
    """Read *item*. Takes a second or two for the largest."""
    return Pictures(item, item.open())


def preview(pictures: Pictures, picture: Picture, palette: str = "") -> dict:
    """What the page shows of *picture*: its ``frames``, each at its place (``x``, ``y``) on one
    canvas (``width``, ``height``) that has their anchors on the same spot, and the frame to
    ``start`` with."""
    drawn = pictures.draw(picture.number, palette)
    anchors = [f.anchor or (0, 0) for f in drawn.frames]
    left, top = (max((a[i] for a in anchors), default=0) for i in (0, 1))
    frames = [
        {
            "x": left - x,
            "y": top - y,
            "width": f.image.width,
            "height": f.image.height,
            "name": f.name,
            "anchor": f"{x}, {y}" if f.anchor else "",
        }
        for f, (x, y) in zip(drawn.frames, anchors)
    ]
    return {
        "number": picture.number,
        "name": picture.name,
        "note": picture.note,
        "error": drawn.error,
        "frames": frames,
        "start": drawn.first,
        "width": max((f["x"] + f["width"] for f in frames), default=0),
        "height": max((f["y"] + f["height"] for f in frames), default=0),
    }


class Drawable(Protocol):
    """A set that can go on the :class:`Shelf`."""

    def draw(self, number: int, palette: str = "") -> Drawn: ...


class Shelf:
    """The sets whose pictures are on show, by the token in their addresses."""

    def __init__(self) -> None:
        self._numbers = itertools.count(1)
        self._sets: dict[str, tuple[Drawable, str]] = {}

    def put(self, pictures: Drawable, palette: str = "") -> str:
        token = str(next(self._numbers))
        self._sets[token] = pictures, palette
        return token

    def take_off(self, tokens: Iterable[str]) -> None:
        for token in tokens:
            self._sets.pop(token, None)

    def image(self, address: str) -> Any:
        """The Pillow image (RGBA) at ``<token>/<number>/<frame>``; ``None`` when its set was
        closed meanwhile, titan can't draw it, or there's nothing to see on it."""
        token, _, rest = address.partition("/")
        number, _, frame = rest.partition("/")
        found = self._sets.get(token)
        if found is None or not number.isdecimal():
            return None
        drawn = found[0].draw(int(number), found[1])
        if frame == FIRST:
            return _thumbnail(drawn.frames[drawn.first].image) if drawn.frames else None
        index = int(frame) if frame.isdecimal() else -1
        image = drawn.frames[index].image if 0 <= index < len(drawn.frames) else None
        return image if image is not None and image.getbbox() else None


shelf = Shelf()  # one for the app: its image provider and every open game use it
