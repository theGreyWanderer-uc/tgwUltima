"""Programs as DOS loads them (titan._dos_program), packed ones too."""

from __future__ import annotations

import struct

import pytest

from titan._dos_program import program_image
from titan.errors import InvalidDataError

_HEADER = 0x20


def dos_program(image: bytes, *, start: tuple[int, int] = (0, 0)) -> bytes:
    """An ``.EXE`` with *image*, which starts at *start* (a paragraph, and a byte in it)."""
    size = _HEADER + len(image)
    words = (size % 512, -(-size // 512), 0, _HEADER // 16, 0, 0, 0, 0, 0)
    header = struct.pack("<2s13H", b"MZ", *words, start[1], start[0], 0, 0)
    return header.ljust(_HEADER, b"\0") + image


def packed_program(image: bytes, *, header: int = 18, skip: int = 1) -> bytes:
    """The same, packed as EXEPACK does: what repeats 8 times or more is stored once.

    *header* is how long its own one is; *skip*, which only the longer has, how many
    paragraphs there are between the program and its unpacker, plus one."""
    image = image.ljust(-(-len(image) // 16) * 16, b"\0")
    packed, plain, at, last = bytearray(), 0, 0, 1

    def block(command: int, length: int, data: bytes) -> None:
        nonlocal last
        packed.extend(data + struct.pack("<HB", length, command | last))
        last = 0

    while at < len(image):
        end = at + 1
        while end < len(image) and image[end] == image[at]:
            end += 1
        if end - at >= 8 or end == len(image):
            if not plain:
                packed.extend(image[:at])  # this stays where it is
            elif at > plain:
                block(0xB2, at - plain, image[plain:at])
            block(0xB0, end - at, image[at : at + 1])
            plain = end
        at = end
    packed.extend(b"\xff" * (-len(packed) % 16) + bytes(16 * (skip - 1)))
    own = [0, 0, 0, 64, 0, 0, len(image) // 16 + skip - 1, skip][: header // 2 - 1]
    unpacker = struct.pack(f"<{len(own)}H", *own) + b"RB" + b"code"
    return dos_program(bytes(packed) + unpacker, start=(len(packed) // 16, header))


IMAGE = b"A table: \1\2\3" + bytes(40) + b"and more of it" + b"\7" * 100 + bytes(300)


def test_a_program_that_is_not_packed() -> None:
    overlay = b"what the program loads by itself"
    for image in (IMAGE, bytes(512 - _HEADER)):  # the last page is full
        assert program_image(dos_program(image) + overlay) == image


@pytest.mark.parametrize(("header", "skip"), [(16, 1), (18, 1), (18, 3)])
def test_a_packed_program(header: int, skip: int) -> None:
    data = packed_program(IMAGE, header=header, skip=skip)
    assert len(data) < len(IMAGE)
    image = program_image(data)
    assert image == IMAGE.ljust(len(image), b"\0") and len(image) - len(IMAGE) < 16


def _with(data: bytes, at: int, new: bytes) -> bytes:
    at %= len(data)
    return data[:at] + new + data[at + len(new) :]


def _damaged() -> dict[str, tuple[bytes, str]]:
    packed = packed_program(IMAGE)
    own = packed.index(b"RB") - 16
    first = own  # what is unpacked first stands right before it, after some 0xFF
    while packed[first - 1] == 0xFF:
        first -= 1
    return {
        "no program": (b"PK\3\4" + bytes(60), "no DOS program"),
        "only its start": (packed[:20], "no DOS program"),
        "made larger by no paragraph": (_with(packed, own + 12, b"\0\0"), "wrong size"),
        "an unknown command": (_with(packed, first - 1, b"\x40"), "is damaged"),
        "more than there is": (_with(packed, first - 3, b"\xff\xff"), "is damaged"),
        "no end": (packed_program(bytes(64)).replace(b"\xb1", b"\xb0"), "too soon"),
    }


@pytest.mark.parametrize("what", _damaged())
def test_a_damaged_program(what: str) -> None:
    data, said = _damaged()[what]
    with pytest.raises(InvalidDataError, match=said):
        program_image(data)
