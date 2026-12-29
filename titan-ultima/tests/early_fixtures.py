"""Made-up installs of Ultima I to V for DOS, with files as those games have them.

Tiles are one-coloured: tile *n* is colour *n* % 16 on EGA and *n* % 4 on CGA, so a picture of a
map says which tile is where. The names of the files are in upper or lower case at random, as they
are from copy to copy.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Sequence

from tests.test_u6_lib import CLEAR_CODE, END_CODE, _pack_codes

EARLY = ["u1", "u2", "u3", "u4", "u5"]
WITH_FONTS = ["u3", "u4", "u5"]
WITH_WINDOWS = ["u4", "u5"]

SCREEN_CGA = 16384
SCREEN_EGA = 32000


@lru_cache(maxsize=None)
def packed(data: bytes) -> bytes:
    """*data* as Ultima V and VI pack it, starting over before the codes grow longer."""
    codes = []
    for start in range(0, len(data), 200):
        codes += [CLEAR_CODE, *data[start : start + 200]]
    return struct.pack("<I", len(data)) + _pack_codes([*codes, END_CODE])


def program(image: bytes) -> bytes:
    """A DOS program that isn't packed."""
    pages, rest = divmod(len(image) + 32, 512)
    words = (rest, pages + bool(rest), 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    return struct.pack("<2s13H", b"MZ", *words).ljust(32, b"\0") + image


def solid(count: int, side: int, how: str) -> bytes:
    """*count* tiles in one colour each: ``planes``, ``ega`` (packed) or ``cga``."""
    tiles = []
    for number in range(count):
        color = number % (4 if how == "cga" else 16)
        if how == "cga":
            row = bytes([color * 0x55]) * (side // 4)
        elif how == "ega":
            row = bytes([color * 0x11]) * (side // 2)
        else:
            row = b"".join(
                bytes([255 * (color >> plane & 1)]) * (side // 8) for plane in range(4)
            )
        tiles.append(row * side)
    return b"".join(tiles)


def patched(size: int, parts: Mapping[int, bytes], fill: int = 0) -> bytes:
    """*size* bytes of *fill*, with *parts* at their places."""
    data = bytearray([fill]) * size
    for at, part in parts.items():
        assert at + len(part) <= size
        data[at : at + len(part)] = part
    return bytes(data)


def _write(root: Path, files: Mapping[str, bytes]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for number, (name, data) in enumerate(files.items()):
        (root / (name.lower() if number % 3 == 1 else name)).write_bytes(data)
    return root


# -- Ultima I ---------------------------------------------------------------------------


def _u1_program() -> bytes:
    data, names, texts = 0xD480, 0x307C, 0x3800
    parts = {
        data + 0x18C8: bytes(range(84)),
        data + 0x191C: bytes(range(1, 85)),
        data + 0x31DC: b"\xff" * 8 * 150,
    }
    at, pointers = texts, [0]
    for number in range(1, 85):
        parts[data + at] = f"Place {number}\0".encode()
        pointers.append(at)
        at += 10
    parts[data + names] = struct.pack("<85H", *pointers)
    image = bytearray(patched(data + at, parts))
    struct.pack_into("<4H", image, data + 0x31DC + 8 * 2 * 15, 17, 7, 8, 50)
    return program(bytes(image))


def _u1_files() -> dict[str, bytes]:
    town = 38 * 18  # column after column
    return {
        # grass, woods; a sign, a town
        "MAP.BIN": patched(84 * 156, {0: b"\x12\x56"}),
        "TCD.BIN": patched(
            10 * town, {2 * town + 3 * 18 + 5: b"\x0b", 2 * town + 4 * 18 + 5: b"\x3c"}
        ),
        "OUT.EXE": _u1_program(),
        "EGATILES.BIN": solid(52, 16, "planes"),
        "CGATILES.BIN": solid(52, 16, "cga"),
        "EGATOWN.BIN": solid(51, 8, "planes"),
        "CGATOWN.BIN": solid(51, 8, "cga"),
        "EGAMOND.BIN": solid(19, 16, "planes"),
        "T1KSPACE.BIN": b"\x33" * 608 * 12,
        "T1KFIGHT.BIN": b"\x44" * 456 * 5,
        "CASTLE.16": b"\x12" * SCREEN_EGA,
        "CASTLE.4": b"\x1b" * SCREEN_CGA,
        "NIF.BIN": b"\xf0" * 40 * 168,
    }


# -- Ultima II --------------------------------------------------------------------------


def _u2_program() -> bytes:
    data, table, first = 0x7410, 0x05B0, 0x0700
    tiles = solid(64, 16, "cga")
    parts = {
        data + first + 66 * n: b"\x04\x10" + tiles[64 * n : 64 * n + 64]
        for n in range(64)
    }
    parts[data + table] = struct.pack("<64H", *(first + 66 * n for n in range(64)))
    return program(patched(data + first + 66 * 64, parts))


def _u2_creatures(*creatures: tuple[int, int, int, int, int, int]) -> bytes:
    """x, y, hits, code, what is under them and mood of each, from the second place on."""
    table = bytearray(256)
    for slot, creature in enumerate(creatures, 1):
        for row, value in enumerate(creature):
            table[32 * row + slot] = value
    return bytes(table)


def _u2_files() -> dict[str, bytes]:
    merchant, orc = 26 * 4, 1
    land = {0: bytes([4, 8]), 6 * 64 + 5: bytes([merchant])}
    dungeon = {0: b"\x80\xc0\xe0\x10\x20\x30\x40\x50", 256 + 1: b"\x80"}
    return {
        "ULTIMAII.EXE": _u2_program(),
        "MAPX20": patched(4096, land),
        "MONX20": _u2_creatures((5, 6, 9, merchant, 2 * 4, 0x81)),
        "MAPX25": patched(4096, dungeon),
        "MONX25": _u2_creatures((3, 2, 9, orc, 1, 0)),
        "MAPG10": bytes(4096),
        "MONSTERS": patched(
            8 * 256,
            {
                **{at: b"\x02\x01\0" for at in (0x80, 0xC0, 0xE0, 0xF0, 0xF8)},
                **{256 * n: bytes([3, 5, 4, 0x26, 0]) for n in range(1, 8)},
            },
        ),
        "PLAYER": bytes(256),
        "PICDRA": b"\x1b" * SCREEN_CGA,
        "PICOUT": b"\xe4" * SCREEN_CGA,
    }


# -- Ultima III -------------------------------------------------------------------------


def _u3_land(*, people: Sequence[tuple[int, int, int, int, int]] = ()) -> bytes:
    """Grass with *people*: tile, x, y, what they say and how they move."""
    said = [b"HELLO\0", b"GOOD\xffBYE\0"]
    starts = [4, 4 + len(said[0])]
    parts = {0x1000: struct.pack("<2H", *starts) + b"".join(said)}
    for slot, (tile, x, y, talk, moves) in enumerate(people):
        parts[y * 64 + x] = bytes([tile * 4])
        for start, value in zip(
            (0x1180, 0x11A0, 0x11C0, 0x11E0, 0x1200),
            (tile * 4, 8 * 4, x, y, moves << 6 | talk),
        ):
            parts[start + slot] = bytes([value])
    data = bytearray(patched(0x1230, {0: b"\x04" * 4096}))
    for at, part in parts.items():
        data[at : at + len(part)] = part
    return bytes(data)


def _u3_dungeon() -> bytes:
    cells = {0: b"\x80\xa0\xc0\x10\x20\x30\x40\x01\x02\x03\x04\x05\x06\x08\x60"}
    messages = [b"MINES OF\r\n MORINIA\0", *[b"\0"] * 7]
    starts, at = [], 16
    for message in messages:
        starts.append(at)
        at += len(message)
    table = struct.pack("<8H", *starts) + b"".join(messages)
    return patched(2048, cells) + table


def _u3_files() -> dict[str, bytes]:
    pirate, guard = 15, 18
    return {
        "SOSARIA.ULT": _u3_land(people=[(pirate, 9, 3, 0, 3)]),
        "EXODUS.BIN": b"program",
        "SHAPES.ULT": solid(80, 16, "cga"),
        "CHARSET.ULT": b"\0\0" * 8 + b"\x1b\xe4" * 8 * 127,
        "BRITISH.ULT": _u3_land(people=[(guard, 4, 2, 1, 0), (20, 5, 2, 2, 1)]),
        "MINE.ULT": _u3_dungeon(),
        "CNFLCT_G.ULT": bytes([1]) * 121 + bytes(71),
        "SHRINE.IMG": bytes([62]) * 121,
        "EXOD.IBM": b"\x1b" * SCREEN_CGA,
        "BLANK.IBM": b"\xe4" * SCREEN_CGA,
        "ANIMATE.DAT": b"\x1b" * 4 * 4 * 23 * 16,
        "PARTY.ULT": bytes(18 + 4 * 64),
        "ROSTER.ULT": bytes(20 * 64),
    }


# -- Ultima IV --------------------------------------------------------------------------


def runs(value: int, size: int) -> bytes:
    """*size* bytes of *value* as ``AVATAR.EXE`` packs them."""
    whole, rest = divmod(size, 256)
    return bytes([2, 0, value]) * whole + (bytes([2, rest, value]) if rest else b"")


def pcpaint(value: int, width: int = 320, height: int = 200) -> bytes:
    """A CGA picture of PCPaint's: one block, whose lines are all a run of *value*."""
    line = width // 4
    block = b"".join([b"\xaa" + bytes([line, value])] * height)
    head = struct.pack("<3H9sH", 0x1234, width, height, bytes(9), 0)
    size = struct.pack("<2HB", 5 + len(block), line * height, 0xAA)
    return head + struct.pack("<H", 1) + size + block


def _u4_town(*people: tuple[int, int, int, int, int]) -> bytes:
    """Grass with *people*: tile, x, y, how they move, what they say."""
    table = bytearray(256)
    for slot, person in enumerate(people):
        for row, value in zip((0, 1, 2, 6, 7), person):
            table[32 * row + slot] = value
    return bytes([4]) * 1024 + bytes(table)


def _u4_dungeon() -> bytes:
    cells = b"\xf0\xd2\xe0\xc0\xb0\xa0\x90\x81" + b"\x10\x20\x30\x40\x50\x60\x70\x03"
    room = patched(
        0x100, {0x10: b"\x90", 0x20: b"\x05", 0x30: b"\x06", 0x80: b"\x16" * 121}
    )
    return patched(512, {0: cells}) + room * 16


def _u4_files() -> dict[str, bytes]:
    return {
        "WORLD.MAP": patched(65536, {0: b"\x01", 1024: b"\x02", 8 * 1024: b"\x03"}),
        "AVATAR.EXE": program(bytes(64)),
        "SHAPES.EGA": solid(256, 16, "ega"),
        "SHAPES.CGA": solid(256, 16, "cga"),
        "LCB_1.ULT": _u4_town((0x5E, 3, 4, 0, 1)),
        "LCB_2.ULT": _u4_town(),
        "BRITAIN.ULT": _u4_town((0x51, 7, 1, 1, 0), (0x22, 8, 1, 0, 2)),
        "DECEIT.DNG": _u4_dungeon(),
        "GRASS.CON": patched(192, {0x40: b"\x04" * 121}, fill=0xFF),
        "SHRINE.CON": b"\x1e" * 121 + b"\xff" * 71,
        "CHARSET.EGA": b"\0" * 32 + b"\x12" * 32 * 127,
        "CHARSET.CGA": b"\0" * 16 + b"\x1b" * 16 * 127,
        "TITLE.EGA": literal_codes(b"\x35", SCREEN_EGA),
        "START.EGA": runs(0x71, SCREEN_EGA),
        "START.PIC": pcpaint(0x1B),
        "RUNE_0.EGA": runs(0x04, SCREEN_EGA),
        "RUNE_0.PIC": pcpaint(0xE4),
        "RUNE_5.EGA": runs(0x05, SCREEN_EGA),
    }


def literal_codes(value: bytes, size: int) -> bytes:
    """*size* times *value* as the introduction packs pictures, though in codes of a single
    byte each."""
    pair = (value[0] << 12 | value[0]).to_bytes(3, "big")
    return pair * (size // 2)


# -- Ultima V ---------------------------------------------------------------------------

U5_GROUNDS = (
    *(0, 2, 4, 7, 8, 10, 12, 14),
    *(0, 2, 4, 6, 8, 10, 12, 14),
    *(1, 6, 10, 11, 12, 13, 14, 15),
    *(0, 2, 4, 6, 8, 10, 12, 15),
)
"""The ground floors of the 32 places. Yew, both castles and Serpent's Hold have a basement."""


def _u5_tables() -> bytes:
    chunks = bytearray(b"\xff" * 256)
    chunks[0], chunks[17] = 0, 1
    writing = b"".join(
        text + b"\0" * (2 - len(text) % 2)
        for text in (b"[E@", b"FA_@]", *(b"WORD%d" % n for n in range(9)))
    )
    tables = {
        0x1E1A: bytes(U5_GROUNDS),
        0x1E8A: bytes(range(40)),
        0x1EB2: bytes(range(100, 140)),
        0x3876: bytes(chunks),
        0x6BB0: writing,
    }
    return patched(0x7000, {at + 0x10: part for at, part in tables.items()})


def _u5_people() -> bytes:
    """A guard in Britain: at 10, 5 upstairs from 8, at 3, 4 from 12 and 20, at 6, 7 from 18.
    And someone in the basement of Yew."""
    record = 0x240
    guard = bytes([1, 0, 1, 10, 3, 6, 5, 4, 7, 1, 0, 0, 8, 12, 18, 20])
    prisoner = bytes([0, 0, 0, 9, 9, 9, 2, 2, 2, 255, 255, 255, 0, 0, 0, 0])
    return patched(
        8 * record,
        {
            record + 16: guard,
            record + 0x201: b"\x71",
            record + 0x221: b"\x05",
            3 * record + 32: prisoner,
            3 * record + 0x202: b"\x52",
        },
    )


def _u5_field(tile: int, foe: bool = True) -> bytes:
    """11x11 tiles in lines of 32 bytes; a foe at 5, 6."""
    rows = [bytearray(bytes([tile]) * 11 + bytes(21)) for _ in range(11)]
    if foe:
        rows[5][11], rows[6][11], rows[7][11] = 0x90, 5, 6
    return b"".join(rows)


def _u5_look() -> bytes:
    texts = {0: b"*", 1: b"water", 5: b"grass"}
    texts |= {tile: b"a guard" for tile in range(0x170, 0x174)}
    texts |= {tile: b"a rat" for tile in range(0x190, 0x194)}
    words = [texts.get(tile, b"x") + b"\0" for tile in range(512)]
    starts, at = [], 1024
    for word in words:
        starts.append(at)
        at += len(word)
    return struct.pack("<512H", *starts) + b"".join(words)


def u5_pictures(
    sizes: Sequence[tuple[int, int]], few: bool = False, masks: bool = False
) -> bytes:
    """Pictures of colour 1, 2, ... as a ``.16`` or, when *few*, a ``.4`` file has them. With
    *masks* one sees through the whole of the first line."""
    table, held = [], b""
    start = 2 + 4 * len(sizes)
    for color, (width, height) in enumerate(sizes, 1):
        table.append(start + len(held))
        line = (width + 3) // 4 if few else (width + 7) // 8 * 4
        value = color % 4 * 0x55 if few else color % 16 * 0x11
        held += struct.pack("<2H", width, height) + bytes([value]) * line * height
        table.append(start + len(held) if masks else 0)
        if masks:
            wide = (width + 7) // 8
            held += struct.pack("<2H", width, height)
            held += b"\xff" * wide + bytes(wide * (height - 1))
    return packed(struct.pack(f"<H{len(table)}H", len(sizes), *table) + held)


def u5_stencils(widths: Sequence[int], height: int = 6) -> bytes:
    """Pictures of ink alone, as a ``.BIT`` file has them."""
    table, held = [], b""
    for width in widths:
        table.append(2 + 2 * len(widths) + len(held))
        line = (width + 7) // 8
        held += struct.pack("<2H", width, height) + b"\xff" * line * height
    return struct.pack(f"<H{len(table)}H", len(widths), *table) + held


def _u5_files() -> dict[str, bytes]:
    both = {
        "MON0": [(16, 12)] * 3,
        "ITEMS": [(8, 6)] * 20,
        "DNG1": [(24, 16)] * 2,
        "STORY1": [(40, 20)] * 3,
        "ULTIMA": [(48, 10)] * 2,
    }
    cells = b"\xb0\xb1\xa2\xc0\xd0\xe0\x51\x62" + b"\x10\x20\x30\x40\x70\x83\x08\xf3"
    files = {
        "BRIT.DAT": b"\x05" * 256 + b"\x06" * 256,
        "UNDER.DAT": patched(65536, {256: b"\x07"}),
        "DATA.OVL": _u5_tables(),
        "TILES.16": packed(solid(512, 16, "ega")),
        "TILES.4": packed(solid(512, 16, "cga")),
        "LOOK2.DAT": _u5_look(),
        "TOWNE.DAT": b"".join(bytes([level]) * 1024 for level in range(16)),
        "TOWNE.NPC": _u5_people(),
        "DUNGEON.DAT": patched(4096, {0: cells}),
        "DUNGEON.CBT": _u5_field(4) * 7 * 16,
        "BRIT.CBT": b"".join(_u5_field(n) for n in range(16)),
        "MISCMAPS.DAT": b"\x08" * 0x4C0,
        "IBM.CH": bytes(8) + b"\x81" * 8 * 127,
        "RUNES.CH": b"\x18" * 1024,
        "IBM.HCS": b"\x80\x01" * 12 * 128,
        "PROPORT.PCS": packed(u5_stencils([4, 3, 0, 9])),
        "WD.BIT": u5_stencils([40]),
        "TITLE.BIT": packed(u5_stencils([20, 30])),
        "INIT.GAM": bytes(4192),
    }
    for name, sizes in both.items():
        masks = name in ("MON0", "ITEMS")
        files[f"{name}.16"] = u5_pictures(sizes, masks=masks)
        files[f"{name}.4"] = u5_pictures(sizes, few=True, masks=masks)
    return files


_FILES = {
    "u1": _u1_files,
    "u2": _u2_files,
    "u3": _u3_files,
    "u4": _u4_files,
    "u5": _u5_files,
}


@lru_cache(maxsize=None)
def early_files(game_id: str) -> Mapping[str, bytes]:
    """File name -> contents of the made-up game."""
    return _FILES[game_id]()


def early_install(game_id: str, root: Path) -> Path:
    """The made-up game in the folder *root*."""
    return _write(root, early_files(game_id))
