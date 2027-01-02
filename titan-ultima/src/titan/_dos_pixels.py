"""The colours and the ways to store pixels of the early DOS games: Akalabeth and Ultima I to V.

A picture for EGA has 16 colours: four bits a pixel, either packed two to a byte or in four
planes of one bit each. One for CGA has four, two bits a pixel; a whole CGA screen has its even
lines first and its odd ones 8 KB further on.

Every reader gives an array of colour numbers, lines first.
"""

from __future__ import annotations

__all__ = [
    "CGA",
    "CGA_BRIGHT",
    "EGA",
    "VGA",
    "Sheet",
    "bits",
    "cga_screen",
    "even_rows_first",
    "packed2",
    "packed4",
    "painted",
    "planes4",
    "rows_of",
]

from dataclasses import dataclass
from functools import cached_property
from typing import Iterable, Iterator, Optional, Sequence

import numpy as np
from PIL import Image

from titan.errors import InvalidDataError
from titan.pictures import ColorTable
from titan.protocols import Palette

RGB = tuple[int, int, int]

EGA: tuple[RGB, ...] = (
    (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
    (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
    (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
    (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
)  # fmt: skip
"""The 16 colours an EGA starts with, which CGA text and the Tandy 1000 have too."""
CGA: tuple[RGB, ...] = (EGA[0], EGA[3], EGA[5], EGA[7])
"""The four colours of CGA graphics as Ultima I to V set them up."""
CGA_BRIGHT: tuple[RGB, ...] = (EGA[0], EGA[11], EGA[13], EGA[15])
"""The bright version of :data:`CGA`, which most games use."""


def _vga() -> Iterator[RGB]:
    """The colours of a VGA with 256 of them: those of an EGA, 16 greys, and 24 hues from blue
    over red and green, each in three strengths and three depths. The last eight are black."""
    yield from EGA
    greys = (0, 5, 8, 11, 14, 17, 20, 24, 28, 32, 36, 40, 45, 50, 56, 63)
    yield from ((_full(grey),) * 3 for grey in greys)
    rising = (0, 1, 2, 3, *[4] * 9, 3, 2, 1, *[0] * 8)
    for steps in (
        *((0, 16, 31, 47, 63), (31, 39, 47, 55, 63), (45, 49, 54, 58, 63)),
        *((0, 7, 14, 21, 28), (14, 17, 21, 24, 28), (20, 22, 24, 26, 28)),
        *((0, 4, 8, 12, 16), (8, 10, 12, 14, 16), (11, 12, 13, 15, 16)),
    ):
        for hue in range(24):
            red, green, blue = (
                _full(steps[rising[(hue + turned) % 24]]) for turned in (0, 16, 8)
            )
            yield red, green, blue
    yield from [(0, 0, 0)] * 8


def _full(value: int) -> int:
    """One of a VGA's 64 steps as one of 256."""
    return value << 2 | value >> 4


VGA: tuple[RGB, ...] = tuple(_vga())
"""The 256 colours a VGA starts with."""

SCREEN = (320, 200)
_CGA_LINE, _CGA_ODD = 80, 0x2000


def rows_of(data: bytes, line: int, height: int, at: int = 0) -> np.ndarray:
    """*height* rows of *line* bytes from *at* on; ``InvalidDataError`` when there are fewer."""
    size = line * height
    if at < 0 or len(data) < at + size:
        raise InvalidDataError(
            f"a picture needs {size} bytes from {at} on; there are {len(data)}"
        )
    return np.frombuffer(data, np.uint8, size, at).reshape(height, line)


def bits(rows: np.ndarray) -> np.ndarray:
    """One bit a pixel, the highest first."""
    return np.unpackbits(rows, axis=1)


def packed2(rows: np.ndarray) -> np.ndarray:
    """Two bits a pixel (CGA), the highest first."""
    return np.stack([rows >> shift & 3 for shift in (6, 4, 2, 0)], -1).reshape(
        len(rows), -1
    )


def packed4(rows: np.ndarray) -> np.ndarray:
    """Four bits a pixel (Tandy 1000, and most EGA files), the high half first."""
    return np.stack([rows >> 4, rows & 15], -1).reshape(len(rows), -1)


def planes4(rows: np.ndarray) -> np.ndarray:
    """Four planes of one bit a pixel beside each other in every row, that of bit 0 first."""
    planes = bits(rows).reshape(len(rows), 4, -1)
    return sum(planes[:, plane] << plane for plane in range(4))  # type: ignore[return-value]


def even_rows_first(rows: np.ndarray) -> np.ndarray:
    """Rows stored as 0, 2, 4, ... and then 1, 3, 5, ... in the order they are seen."""
    seen = np.empty_like(rows)
    half = (len(rows) + 1) // 2
    seen[0::2], seen[1::2] = rows[:half], rows[half:]
    return seen


def cga_screen(data: bytes) -> np.ndarray:
    """A whole CGA screen as it is in the card's memory."""
    height = SCREEN[1] // 2
    seen = np.empty((SCREEN[1], _CGA_LINE), np.uint8)
    seen[0::2] = rows_of(data, _CGA_LINE, height)
    seen[1::2] = rows_of(data, _CGA_LINE, height, _CGA_ODD)
    return packed2(seen)


def painted(
    pixels: np.ndarray, palette: Palette, clear: Optional[np.ndarray] = None
) -> Image.Image:
    """*pixels* in the colours of *palette*, see-through where *clear* is true. A colour
    the palette doesn't have is black."""
    colors: Sequence[Sequence[int]] = palette.colors
    table = np.zeros((256, 4), np.uint8)
    table[:, 3] = 255
    table[: len(colors), :3] = np.array([color[:3] for color in colors], np.uint8)
    image = table[pixels]
    if clear is not None:
        image[clear] = 0
    return Image.fromarray(image, "RGBA")


@dataclass(frozen=True)
class Sheet:
    """Pictures a game numbers from 0, such as its tiles, and the colours they are in."""

    pixels: tuple[np.ndarray, ...]
    colors: ColorTable

    @classmethod
    def cut(
        cls, pixels: np.ndarray, height: int, colors: Iterable[RGB], count: int = 0
    ) -> Sheet:
        """Pictures of *height* rows below each other: *count* of them, or all."""
        whole = count or len(pixels) // height
        return cls(
            tuple(pixels[n * height : (n + 1) * height] for n in range(whole)),
            ColorTable(tuple(colors)),
        )

    def __len__(self) -> int:
        return len(self.pixels)

    def image(self, number: int, palette: Optional[Palette] = None) -> Image.Image:
        return painted(self.pixels[number], palette or self.colors)

    @cached_property
    def images(self) -> tuple[Image.Image, ...]:
        return tuple(self.image(number) for number in range(len(self)))
