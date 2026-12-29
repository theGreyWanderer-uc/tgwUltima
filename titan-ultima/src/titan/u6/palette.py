"""
Palette reader for Ultima 6: ``U6PAL``, the palette in play, and those of its scenes.

Binary layout of ``U6PAL`` (1024 bytes total, verified against a real ``U6PAL``, no
header)::

    Offset 0x000, 768 bytes: 256 RGB triplets, each component 0-63 (VGA 6-bit)
    Offset 0x300, 256 bytes: trailing per-entry data, purpose undocumented
                             (u6tech.txt: "I don't know what the other 0x100
                             bytes are for")

``PALETTES.INT`` has the eight palettes of the introduction one after another, 576 bytes
each: the same 768 components of 6 bits without gaps, the lowest bits of a byte first.

``ENDPAL.LBM`` has the ending's. It is a picture as Deluxe Paint saves it, an IFF file
(``FORM``) whose ``CMAP`` chunk is 256 RGB triplets of 8 bits. Martian Dreams' ``STRAX.PAL``
and ``MD_TITLE.PAL`` are such files too.

Example::

    from titan.u6.palette import U6Palette

    pal = U6Palette.from_file("U6PAL")
    woods = U6Palette.from_file("PALETTES.INT", 4)
    swatch = pal.to_pil_image()
"""

from __future__ import annotations

__all__ = ["MOVING_COLORS", "U6Palette", "U6PaletteError", "read_palettes"]

import os
import struct

from PIL import Image
from titan.errors import InvalidDataError

PALETTE_DATA_SIZE = 768  # 256 * 3
TRAILING_SIZE = 256
TOTAL_SIZE = PALETTE_DATA_SIZE + TRAILING_SIZE
PACKED_SIZE = PALETTE_DATA_SIZE * 6 // 8


MOVING_COLORS = ((224, 8, 1), (232, 8, 1), (240, 4, 2), (244, 4, 2), (248, 4, 2))
"""The colours the game moves up by one, the last to the first: the first of them, how many,
and with every how many turns of its loop."""


class U6PaletteError(InvalidDataError):
    """Raised when palette data is too short, or a file lacks the palette asked for."""


class U6Palette:
    """An Ultima 6 palette: ``U6PAL``, or one of its scenes'."""

    def __init__(self) -> None:
        self.colors: list[tuple[int, int, int]] = [(0, 0, 0)] * 256
        self.trailing: bytes = bytes(TRAILING_SIZE)  # undocumented per-entry data

    @classmethod
    def from_file(cls, filepath: str | os.PathLike[str], index: int = 0) -> U6Palette:
        """Palette *index* of a file, which can be any of the three kinds."""
        palettes = read_palettes(filepath)
        if not 0 <= index < len(palettes):
            raise U6PaletteError(
                f"{os.fspath(filepath)}: there is no palette {index}"
                f" (it has {len(palettes)})"
            )
        return palettes[index]

    @classmethod
    def parse(cls, data: bytes) -> U6Palette:
        if len(data) < TOTAL_SIZE:
            raise U6PaletteError(
                f"palette data too small: {len(data)} bytes (need {TOTAL_SIZE})"
            )

        pal = cls._from_vga(data[:PALETTE_DATA_SIZE])
        pal.trailing = data[PALETTE_DATA_SIZE:TOTAL_SIZE]
        return pal

    @classmethod
    def parse_packed(cls, data: bytes) -> U6Palette:
        """One of ``PALETTES.INT``."""
        if len(data) < PACKED_SIZE:
            raise U6PaletteError(
                f"packed palette too small: {len(data)} bytes (need {PACKED_SIZE})"
            )
        bits = int.from_bytes(data[:PACKED_SIZE], "little")
        return cls._from_vga(
            bytes(bits >> 6 * place & 63 for place in range(PALETTE_DATA_SIZE))
        )

    @classmethod
    def parse_picture(cls, data: bytes) -> U6Palette:
        """The palette of a picture in an IFF file, such as ``ENDPAL.LBM``."""
        at = 12  # after FORM, the size of the rest and what kind of picture it is
        while at + 8 <= len(data):
            kind, size = struct.unpack_from(">4sI", data, at)
            at += 8
            if kind == b"CMAP" and size >= PALETTE_DATA_SIZE <= len(data) - at:
                pal = cls()
                raw = data[at : at + PALETTE_DATA_SIZE]
                pal.colors = list(zip(raw[::3], raw[1::3], raw[2::3]))
                return pal
            at += size + size % 2
        raise U6PaletteError("the picture has no palette of 256 colours")

    @classmethod
    def _from_vga(cls, raw: bytes) -> U6Palette:
        # VGA 6-bit (0-63) -> 8-bit (0-255), matching titan.u8.palette.U8Palette's scaling.
        pal = cls()
        scaled = [value * 255 // 63 for value in raw]
        pal.colors = list(zip(scaled[::3], scaled[1::3], scaled[2::3]))
        return pal

    def after(self, ticks: int) -> U6Palette:
        """The palette when its moving colours (fires, magic, poison) have moved for
        *ticks* turns of the game's loop; eight of them bring back the first."""
        moved = U6Palette()
        moved.colors = list(self.colors)
        moved.trailing = self.trailing
        for start, size, slower in MOVING_COLORS:
            steps = ticks // slower % size
            colors = self.colors[start : start + size]
            moved.colors[start : start + size] = (
                colors[size - steps :] + colors[: size - steps]
            )
        return moved

    def to_flat_rgb(self) -> bytes:
        """Return 768 bytes of flat RGB data (for PIL ``putpalette``)."""
        flat = bytearray(768)
        for i, (r, g, b) in enumerate(self.colors):
            flat[i * 3 : i * 3 + 3] = (r, g, b)
        return bytes(flat)

    def to_pil_image(self, swatch_size: int = 16) -> Image.Image:
        """Create a 16x16 grid swatch image of the palette."""
        img = Image.new("RGB", (16 * swatch_size, 16 * swatch_size))
        pixels = img.load()
        for idx in range(256):
            row, col = divmod(idx, 16)
            color = self.colors[idx]
            for py in range(swatch_size):
                for px in range(swatch_size):
                    pixels[col * swatch_size + px, row * swatch_size + py] = color
        return img


def read_palettes(filepath: str | os.PathLike[str]) -> list[U6Palette]:
    """Every palette in a file: the eight of ``PALETTES.INT``, one in the others."""
    with open(filepath, "rb") as f:
        data = f.read()
    if data[:4] == b"FORM":
        return [U6Palette.parse_picture(data)]
    if data and len(data) % PACKED_SIZE == 0:
        return [
            U6Palette.parse_packed(data[at : at + PACKED_SIZE])
            for at in range(0, len(data), PACKED_SIZE)
        ]
    return [U6Palette.parse(data)]
