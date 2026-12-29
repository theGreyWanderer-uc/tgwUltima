"""Ultima Online's gumps and the archives they are in (``titan.uo.gump``, ``titan.uo.uop``)."""

from __future__ import annotations

import random
import struct
import zlib
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from tests.test_uo_map import _uop
from titan.errors import InvalidDataError
from titan.pictures import Picture, PictureSet
from titan.uo.gump import UOGumpDecoder, UOGumpSource
from titan.uo.indexed import UOIndexEntry
from titan.uo.uop import UOPArchive, UOPEntry, hash_uop_path


def _gump(*rows: list[tuple[int, int]]) -> bytes:
    """Rows of ``(colour, how often)``."""
    starts, at = [], len(rows)
    for row in rows:
        starts.append(at)
        at += len(row)
    pairs = [value for row in rows for pair in row for value in pair]
    return struct.pack(f"<{len(rows)}I{len(pairs)}H", *starts, *pairs)


def test_a_gump_is_rows_of_runs() -> None:
    data = _gump([(31, 1), (0, 2)], [(0x7C00, 3)])
    image = UOGumpDecoder.decode(UOIndexEntry(1, data, 3 << 16 | 2))
    assert image is not None and image.size == (3, 2)
    blue, red, nothing = (0, 0, 255, 255), (255, 0, 0, 255), (0, 0, 0, 0)
    assert [image.getpixel((x, 0)) for x in range(3)] == [blue, nothing, nothing]
    assert [image.getpixel((x, 1)) for x in range(3)] == [red] * 3
    # What follows a full row isn't part of it.
    more = UOGumpDecoder.decode_pixels(_gump([(31, 3), (5, 9)]), 3, 1)
    assert more is not None and more.tolist() == [[31, 31, 31]]


@pytest.mark.parametrize(
    "data",
    [
        b"",
        bytes(7),
        _gump([(31, 2)], [(31, 3)]),  # a row too short
        _gump([(31, 2), (31, 2)], [(31, 3)]),  # and too long
        _gump([(31, 0), (31, 3)], [(31, 3)]),  # a run of none
        struct.pack("<2I", 2, 0xFFFFFFFF) + bytes(8),
        struct.pack("<2I", 3, 2) + struct.pack("<4H", 1, 3, 1, 3),
    ],
)
def test_a_damaged_gump(data: bytes) -> None:
    assert UOGumpDecoder.decode_pixels(data, 3, 2) is None


def test_sizes_no_gump_has() -> None:
    for width, height in ((0, 2), (3, 0), (5000, 2), (3, 5000)):
        assert UOGumpDecoder.decode_pixels(bytes(99), width, height) is None


# -- the archive --------------------------------------------------------------------


def _packed(data: bytes) -> bytes:
    """*data* as the newest clients pack it: sorted by what comes next, move-to-front,
    then zlib. The reverse of what :func:`titan.uo.uop._bwt_decompress` does."""
    counts = Counter(data)
    order = sorted(sorted(counts), key=lambda value: counts[value], reverse=True)
    first = {value: data.index(value) for value in counts}
    stretches = {
        value: [sum(other < first[value] for other in first.values())]
        for value in counts
    }
    for at, value in enumerate(data):
        after = data.find(value, at + 1)
        if after >= 0:
            stretches[value].append(len(set(data[at + 1 : after])))
    plain = struct.pack("<256I", *(counts[value] for value in range(256)))
    plain += b"".join(bytes(stretches[value]) for value in order)
    table, codes = list(range(256)), bytearray()
    for value in plain:
        codes.append(table.index(value))
        table.insert(0, table.pop(codes[-1]))
    return zlib.compress(b"size" + codes + b"\0")


def _one(path: Path, packed: bytes) -> tuple[UOPArchive, UOPEntry]:
    path.write_bytes(_uop([("a", packed)]))
    archive = UOPArchive(path)
    size = len(zlib.decompress(packed))
    return archive, replace(archive.entries[0], decompressed_length=size, compression=3)


def test_sorted_entries_are_unpacked(tmp_path: Path) -> None:
    dice = random.Random(9)
    for data in (
        b"a",
        b"abracadabra",
        bytes(3000) + b"\1" + bytes(3000),
        bytes(range(256)) * 3,
        b"".join(bytes([dice.randrange(6)]) * dice.randrange(1, 40) for _ in range(99)),
        bytes(dice.randrange(256) for _ in range(2000)),
    ):
        archive, entry = _one(tmp_path / "gumps.uop", _packed(data))
        assert archive.read_entry(entry) == data


def test_damaged_entries(tmp_path: Path) -> None:
    archive, entry = _one(tmp_path / "gumps.uop", zlib.compress(b"\xff" * 2000))
    assert archive.read_entry(entry) == b""  # more bytes than there are
    archive, entry = _one(tmp_path / "gumps.uop", zlib.compress(b"short"))
    assert archive.read_entry(entry) == b""


def test_a_damaged_gump_is_listed_and_not_drawn(tmp_path: Path) -> None:
    """It may even be the smallest entry, which is read to see whether it's empty."""
    path = tmp_path / "gumpartLegacyMUL.uop"
    name = "build/gumpartlegacymul/{:08d}.tga"
    good = struct.pack("<2I", 3, 1) + _gump([(31, 3)])
    data = bytearray(_uop([(name.format(1), b"not zlib"), (name.format(2), good)]))
    struct.pack_into("<h", data, 28 + 12 + 32, 1)  # the first says it's compressed
    path.write_bytes(data)
    source = UOGumpSource.from_uop(path)
    assert source.numbers == (1, 2) and source.get(2) is not None
    pictures = PictureSet([Picture(1)], lambda number, _palette: [source.get(number)])  # type: ignore[list-item]
    with pytest.raises(InvalidDataError):
        pictures.frames(1)


def test_the_hash_of_a_name() -> None:
    # Of names in the client's own archives, of every length up to more than two blocks.
    assert hash_uop_path("build/gumpartlegacymul/00000000.tga") == 17064363388684378328
    assert hash_uop_path("Build/GumpArtLegacyMUL/00000000.TGA") == 17064363388684378328
    assert hash_uop_path("") == 0xDEADBEEF << 32 | 0xDEADBEEF
    assert (
        len({hash_uop_path("abcdefghijklmnopqrstuvwxyz"[:n]) for n in range(27)}) == 27
    )


def test_numbered_entries_are_found_all_at_once(tmp_path: Path) -> None:
    names = [f"build/gumpartlegacymul/{number:08d}.tga" for number in (0, 9, 10, 65535)]
    path = tmp_path / "gumpartLegacyMUL.uop"
    path.write_bytes(_uop([(name, name.encode()) for name in [*names, "another"]]))
    archive = UOPArchive(path)
    found = archive.numbered("build/gumpartLegacyMUL", ".tga", 0x10000)
    assert list(found) == [0, 9, 10, 65535]
    assert [archive.read_entry(entry).decode() for entry in found.values()] == names
    assert list(archive.numbered("build/gumpartlegacymul", ".tga", 10)) == [0, 9]
    assert archive.numbered("build/gumpartlegacymul", ".tga", 0) == {}


def test_a_client_without_gumps(tmp_path: Path) -> None:
    path = tmp_path / "gumpartLegacyMUL.uop"
    path.write_bytes(_uop([]))
    assert UOGumpSource.from_uop(path).numbers == ()
