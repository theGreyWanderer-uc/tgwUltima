"""DOS programs as they are in memory, for the tables some games keep in theirs.

Many were packed with Microsoft's EXEPACK: bytes that repeat are stored once with a count, from
the end of the program to its start, with the code that unpacks them behind. The layout was
checked with Ultima VI's ``GAME.EXE``.

Example::

    from titan._dos_program import program_image

    image = program_image(Path("GAME.EXE").read_bytes())
"""

from __future__ import annotations

__all__ = ["program_image"]

import struct

from titan.errors import InvalidDataError

_HEADER = struct.Struct("<2s13H")
_PAGE, _PARAGRAPH = 512, 16
_PACKED = b"RB"
_UNPACKER = (16, 18)
"""How long the unpacker's own header is. Where the program starts tells which one it is."""
_FILL, _COPY, _LAST = 0xB0, 0xB2, 1


def program_image(data: bytes) -> bytes:
    """What DOS loads of the program *data*, unpacked. Addresses in it aren't relocated, and
    parts the program loads by itself (overlays) aren't in it."""
    if len(data) < _HEADER.size or data[:2] not in (b"MZ", b"ZM"):
        raise InvalidDataError("this is no DOS program")
    _, rest, pages, _, paragraphs, _, _, _, _, _, ip, cs, _, _ = _HEADER.unpack_from(
        data
    )
    size = pages * _PAGE - (_PAGE - rest if rest else 0)
    image = data[paragraphs * _PARAGRAPH : size]
    start = cs * _PARAGRAPH
    if ip in _UNPACKER and image[start + ip - 2 : start + ip] == _PACKED:
        return _unpacked(image, start, ip)
    return image


def _unpacked(image: bytes, start: int, header: int) -> bytes:
    fields = struct.unpack_from(f"<{header // 2 - 1}H", image, start)
    # Some versions leave this many paragraphs, less one, between the program and its packer.
    skipped = max(fields[7] if len(fields) > 7 else 1, 1) - 1
    source = start - skipped * _PARAGRAPH
    end = (fields[6] - skipped) * _PARAGRAPH
    if not 0 < source <= end:
        raise InvalidDataError("the packed program has a wrong size")
    out = bytearray(image[:source].ljust(end, b"\0"))
    padding = 0
    while padding < _PARAGRAPH and source > 3 and out[source - 1] == 0xFF:
        source, padding = source - 1, padding + 1
    target, command = end, 0
    while not command & _LAST:
        source -= 3
        if source < 0:
            raise InvalidDataError("the packed program ends too soon")
        low, high, command = out[source : source + 3]
        length = low | high << 8
        target -= length
        taken = 1 if command & ~_LAST == _FILL else length
        source -= taken
        if command & ~_LAST not in (_FILL, _COPY) or not 0 <= source <= target:
            raise InvalidDataError("the packed program is damaged")
        run = bytes(out[source : source + taken])
        out[target : target + length] = run * length if taken != length else run
    return bytes(out)
