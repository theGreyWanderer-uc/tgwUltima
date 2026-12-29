"""Films of Autodesk Animator (``.FLI``, ``.FLC``), which both Ultima VII games use for their
introductions and endings.

After a header of 128 bytes come the pictures. Each has its size, 0xF1FA and how many blocks it
is made of; a block has its length, its kind and its data. Pillow reads the pictures. titan does
two things for it:

* In the games' films a block's length is that of its data, made even. The byte that makes it
  so is there in every picture but the first, so when the pixels of the first picture take an
  odd number of bytes, their block ends one byte inside the next picture. Pillow refuses that.
  :func:`mended` gives it the length without the byte. (Exult never looks at the lengths.)
* Pillow has only the colours the first picture sets. :func:`_palettes` has those of each.
"""

from __future__ import annotations

__all__ = ["mended", "read_film"]

import logging
import struct
from io import BytesIO
from typing import Iterator, NamedTuple, Optional

import numpy as np
from PIL import Image

from titan._film import Film
from titan.errors import InvalidDataError

log = logging.getLogger(__name__)

_FILE = struct.Struct("<IHHHH")
_FILE_SIZE = 128
_FLI, _FLC = 0xAF11, 0xAF12
_PICTURE = struct.Struct("<IHH8x")
_IS_PICTURE = 0xF1FA
_BLOCK = struct.Struct("<IH")
_COLORS_256, _COLORS_64, _ALL_PIXELS = 4, 11, 15


class _Block(NamedTuple):
    at: int
    length: int
    kind: int


def _pictures(data: bytes) -> Iterator[tuple[int, list[_Block]]]:
    """Where each picture ends, and its blocks, as far as *data* goes."""
    at = _FILE_SIZE
    while at + _PICTURE.size <= len(data):
        size, _kind, count = _PICTURE.unpack_from(data, at)
        blocks = []
        start = at + _PICTURE.size
        for _ in range(count):
            if start + _BLOCK.size > len(data):
                break
            blocks.append(_Block(start, *_BLOCK.unpack_from(data, start)))
            start += blocks[-1].length
        yield at + size, blocks
        at += max(size, _PICTURE.size)


def _check(data: bytes) -> None:
    if len(data) < _FILE_SIZE + _PICTURE.size:
        raise InvalidDataError("not a FLIC film")
    size, kind, count, width, height = _FILE.unpack_from(data)
    if kind not in (_FLI, _FLC) or not (count and width and height):
        raise InvalidDataError("not a FLIC film")
    if size > len(data):
        raise InvalidDataError("the film is cut off")
    if _PICTURE.unpack_from(data, _FILE_SIZE)[1] != _IS_PICTURE:
        raise InvalidDataError("the film doesn't start with a picture")


def mended(data: bytes) -> bytes:
    """The film *data* as Pillow accepts it: *data* itself, unless the pixels of its first
    picture count a byte that isn't there."""
    _check(data)
    end, blocks = next(_pictures(data))
    last = blocks[-1] if blocks else None
    if (
        last is None
        or last.kind != _ALL_PIXELS
        or last.length % 2
        or last.at + last.length != end + 1
    ):
        return data
    log.debug(
        "FLIC film: the first picture's pixels say they take %d bytes; read as %d",
        last.length,
        last.length - 1,
    )
    copy = bytearray(data)
    struct.pack_into("<I", copy, last.at, last.length - 1)
    return bytes(copy)


def _palettes(data: bytes) -> list[bytes]:
    """The 768 bytes of each picture's colours: those before, and what the picture sets."""
    colors = np.zeros((256, 3), np.uint8)
    palettes = []
    for _end, blocks in _pictures(data):
        for block in blocks:
            if block.kind not in (_COLORS_256, _COLORS_64):
                continue
            at = block.at + _BLOCK.size
            (packets,) = struct.unpack_from("<H", data, at)
            at += 2
            first = 0
            for _ in range(packets):
                first += data[at]
                count = data[at + 1] or 256
                given = np.frombuffer(data, np.uint8, 3 * count, at + 2).reshape(-1, 3)
                if block.kind == _COLORS_64:
                    given = given.astype(np.uint16) * 255 // 63
                colors[first : first + count] = given
                first += count
                at += 2 + 3 * count
        palettes.append(colors.tobytes())
    return palettes


def read_film(data: bytes) -> tuple[Film, int]:
    """The film in *data*, and for how many milliseconds it shows each picture."""
    data = mended(data)
    try:
        image = Image.open(BytesIO(data), formats=("FLI",))
        palettes = _palettes(data)
    except (OSError, ValueError, IndexError, struct.error) as error:
        raise InvalidDataError("a damaged FLIC film") from error
    (_size, _kind, count, _width, _height) = _FILE.unpack_from(data)
    # A last picture that isn't counted leads back to the first.
    if len(palettes) < count:
        raise InvalidDataError(f"the film has {len(palettes)} pictures of {count}")

    def change(number: int, _before: Optional[np.ndarray]) -> np.ndarray:
        try:
            image.seek(number)
            return np.array(image)
        except (OSError, EOFError, ValueError) as error:
            raise InvalidDataError(
                f"picture {number} of the film is damaged"
            ) from error

    return Film(count, change, palettes.__getitem__), max(1, image.info["duration"])
