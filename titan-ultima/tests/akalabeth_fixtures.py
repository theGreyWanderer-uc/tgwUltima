"""A made-up install of Akalabeth for DOS, with files as the game has them.

Its program is a tiny one of our own, packed and with names as the real one. Its functions draw
simple shapes, which say what they were asked for:

- a square of the world: a rectangle from its corner, 5 pixels wide and high for each number
  of the land;
- a monster: a line from 150, 80 to 150 + its number, 90 - the steps it is away;
- a thing in a dungeon: a rectangle, the wider the higher its number and the nearer it is.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Sequence

from tests.test_midi import midi

BITMAP, LAND, PASSAGE, COLOR, LEVEL = 0x954, 0x80, 0x764, 0x94C, 108
LIGHT_CYAN = 11
"""The colour of the world."""

MONSTERS = (
    "Skeleton", "Thief", "Giant Rat", "Orc", "Viper", "Carrion Crawler", "Gremlin", "Mimic",
    "Daemon", "Balrog",
)  # fmt: skip
SPEECH = (
    "ak.dat", ";", "Who? ", "Will you? ", "Go away!", "Press a Key", "You again?",
    "First kill a(n) ", "Go on!", "Ah...", "You did it!", "...Tell of it  ", "here!",
    "quotes.flg", "endgame.flg", "   Now try", "level ", "This is not", "enough.",
    "Now kill a(n) ",
)  # fmt: skip
TEXTS: Mapping[str, Sequence[str]] = {
    "main": ("   Introduction", "  Journey Onward", "intro.mid"),
    "runmenu__6akmenu": ("The Game", "quotes.flg"),
    "viewintro__7akworld": ("AACCWWWDD", "Hit a Key"),
    "hello__5akaux": ("Ready? ",),
    "instruct__5akaux": ("ak.dat", ";"),
    "charcreate__8charsave": ("Hit Points.....",),
    "shop__8charsave": ("Food", "N/A", "?????", "1-10"),
    "createworld__7akworld": ("(Please Wait)",),
    "rungame": ("over.mid", "North       "),
    "rundungeon": ("North", "A Trap!"),
    "attack__7akworld": ("Missed!    ",),
    "movemonsters__7akworld": ("Missed!  ", "Damage = "),
    "checkstatus__8charsave": ("H.P.=",),
    "savegame__8charsave": ("wb", "player.u0", "Saved!"),
    "death__8charsave": ("  The end  ",),
    "lb__8charsave": (*MONSTERS, *SPEECH),
}
"""Function -> what it writes."""
LISTS: Mapping[str, Sequence[str]] = {
    "shoutouts__5akaux": ("  Written by  ", "   ", "   ", "   ", "  Somebody  "),
    "quotes__5akaux": ("  It works!  ", "   -Nobody   "),
}
"""Function -> the lines that go up the screen."""


def _i32(value: int) -> bytes:
    return struct.pack("<i", value)


def _pushed(value: int) -> bytes:
    return b"\x68" + _i32(value)


_START, _END = b"\x55\x89\xe5", b"\xc9\xc3"
"""push ebp; mov ebp, esp, and leave; ret."""
_THIS = b"\x8b\x4d\x08"
"""mov ecx, [ebp+8]"""


def _through_bitmap() -> bytes:
    """Call the drawing function for a line that the bitmap has; the rest is pushed."""
    return b"\x8b\x81" + _i32(BITMAP) + b"\x50\x8b\x50\x1c\xff\x52\x14"


class _Linker:
    """Puts functions and the texts they use one after another, as the game's compiler did."""

    def __init__(self, start: int) -> None:
        self.start, self.memory = start, bytearray()
        self.names: dict[str, int] = {}
        self.texts: list[int] = []

    @property
    def here(self) -> int:
        return self.start + len(self.memory)

    def text(self, data: bytes) -> int:
        self.texts.append(self.here)
        self.memory += data
        return self.texts[-1]

    def function(self, name: str, code: bytes) -> None:
        self.names[name] = self.here
        self.memory += code

    def called(self, name: str, before: int) -> bytes:
        """A call of *name*, *before* bytes into the function that comes next."""
        return b"\xe8" + _i32(self.names[name] - (self.here + before + 5))


def _drawing(link: _Linker) -> None:
    for name in (
        *("rect", "clear", "textout", "create_sub_bitmap"),
        *("floor", "atan"),
    ):
        link.function(name, b"\xc3")

    made = link.called("create_sub_bitmap", len(_START))
    link.function(
        "___7akworld", _START + made + _THIS + b"\x89\x81" + _i32(BITMAP) + _END
    )

    # The square in the middle of the view: its left top corner is at 113, 52.
    land = _THIS + b"\x8b\x81" + _i32(LAND + (10 * 21 + 10) * 4) + b"\x85\xc0"
    drawn = _pushed(LIGHT_CYAN)
    drawn += b"\x8d\x54\x80" + bytes([52]) + b"\x52"  # 52 + 5 * land
    drawn += b"\x8d\x54\x80" + bytes([113]) + b"\x52"
    drawn += _pushed(52) + _pushed(113) + _pushed(0)
    before = len(_START + land) + 2 + len(drawn)
    drawn += link.called("rect", before)
    cross = b"\x83\x79" + bytes([LEVEL, 0])  # cmp [ecx+108], 0
    line = b"".join(map(_pushed, (LIGHT_CYAN, 80, 144, 78, 142))) + _through_bitmap()
    cross += b"\x75" + bytes([len(line)]) + line  # jne
    link.function(
        "drawworld__7akworld",
        _START + land + b"\x74" + bytes([len(drawn)]) + drawn + cross + _END,
    )

    code = _START + _THIS
    for steps in range(1, 6):
        seen = b"\x8b\x81" + _i32(PASSAGE + ((1 + steps) * 11 + 1) * 4)
        code += seen + b"\x83\xf8\x04"  # cmp eax, 4: a door, and what has more
        shape = b"\x8b\x51" + bytes([LEVEL]) + b"\x83\xc2\x1e\x52"  # 30 + the level
        shape += _pushed(100 - steps) + b"\x8d\x90" + _i32(170 - steps) + b"\x52"
        shape += _pushed(80 + steps) + _pushed(150 + steps) + _pushed(0)
        shape += link.called("rect", len(code) + 2 + len(shape))
        code += b"\x7c" + bytes([len(shape)]) + shape  # jl
    link.function("drawdungeon__7akworld", code + _END)

    code = _START + _THIS + b"\x8b\x45\x0c\x8b\x55\x10"
    code += b"\xff\xb1" + _i32(COLOR) + b"\xf7\xda\x83\xc2\x5a\x52"
    code += b"\x8d\x80" + _i32(150) + b"\x50" + _pushed(80) + _pushed(150)
    link.function("drawmonsters__7akworld", code + _through_bitmap() + _END)


def letter(code: int) -> bytes:
    """A letter of the game's own font: in each row the bits of its number."""
    return bytes([code]) * 8


@lru_cache(maxsize=None)
def image() -> tuple[bytes, int]:
    """The 32-bit program, as its linker wrote it, and where ``drawmonsters`` is in it."""
    link = _Linker(0x1000)
    _drawing(link)
    for name, texts in TEXTS.items():
        places = [link.text(text.encode() + b"\0") for text in texts]
        link.function(name, b"".join(map(_pushed, places)) + b"\xc3")
    for name, lines in LISTS.items():
        places = [link.text(line.encode() + b"\0") for line in lines]
        table = link.text(b"".join(map(_i32, places)))
        link.function(name, _pushed(table) + b"\xc3")
    data_at = 0x4000
    data = b"".join(map(letter, range(32, 256)))
    names = [
        *((f"_{name}", at, 1) for name, at in link.names.items()),
        ("__font_8x8", data_at, 2),
        *((f"LC{n}", at, 1) for n, at in enumerate(link.texts)),
    ]
    strings, symbols = bytearray(4), b""
    for name, at, section in names:
        label = name.encode()
        if len(label) > 8:
            place = len(strings)
            strings += label + b"\0"
            label = bytes(4) + _i32(place)
        symbols += label.ljust(8, b"\0")
        symbols += struct.pack("<IhHBB", at, section, 0, 3 if name[0] == "L" else 2, 0)
    struct.pack_into("<I", strings, 0, len(strings))
    code_at = 20 + 2 * 40
    parts = [(b".text", 0x1000, bytes(link.memory)), (b".data", data_at, data)]
    head, held, at = b"", b"", code_at
    for name, address, part in parts:
        head += name.ljust(8, b"\0") + struct.pack("<4I", 0, address, len(part), at)
        head += bytes(16)
        held += part
        at += len(part)
    coff = struct.pack("<2H3I2H", 0x14C, len(parts), 0, at, len(names), 0, 0)
    drawn = code_at + link.names["drawmonsters__7akworld"] - 0x1000
    return coff + head + held + symbols + strings, drawn


def squeezed(data: bytes) -> bytes:
    """*data* as WDOSX packs a piece: with a repeat for each run of bytes that came before."""
    out = bytearray(data[:1])
    flags, used = 0, 8

    def bit(value: int) -> None:
        nonlocal flags, used
        if used == 8:
            flags, used = len(out), 0
            out.append(0)
        out[flags] |= value << (7 - used)
        used += 1

    def number(value: int) -> None:
        digits = bin(value)[3:]
        for place, digit in enumerate(digits):
            bit(int(digit))
            bit(place + 1 < len(digits))

    last: dict[bytes, int] = {}
    at, after_byte, known = 1, True, 0
    while at < len(data):
        while known < at:
            last[data[known : known + 4]] = known
            known += 1
        start = last.get(data[at : at + 4])
        if start is None or at + 4 > len(data):
            bit(0)
            out.append(data[at])
            at, after_byte = at + 1, True
            continue
        length = 4
        while at + length < len(data) and data[start + length] == data[at + length]:
            length += 1
        back = at - start
        bit(1)
        number(length - (back >= 0x781))
        number((back - 1 >> 6) + 2 + after_byte)
        for place in range(5, -1, -1):
            bit(back - 1 >> place & 1)
        at, after_byte = at + length, False
    return bytes(out)


def wrapped(program: bytes) -> bytes:
    """``AK.EXE``: *program* in pieces behind the part that starts it."""
    pieces = []
    for start in range(0, len(program), 4096):
        piece = program[start : start + 4096]
        small = squeezed(piece)
        pieces.append(small if len(small) < len(piece) else piece)
    table, at = b"", 0
    for piece in pieces:
        table += struct.pack("<I", at)
        at += len(piece)
    size = 32 + len(table) + at
    entry = b"WFSE" + struct.pack("<3I", size, len(program), 0)
    entry += b"WdosxMain".ljust(16, b"\0")
    return b"MZ" + bytes(62) + entry + table + b"".join(pieces)


def font(letters: Sequence[tuple[int, int, int]]) -> bytes:
    """A font of ``AK.DAT``, whose letters are a width, a height and a shade."""
    return b"\xff\xff" + b"".join(
        struct.pack(">2H", width, height) + bytes([shade]) * width * height
        for width, height, shade in letters
    )


OBJECTS: Sequence[tuple[bytes, str, bytes]] = (
    (b"DATA", "akins", b";;  Once upon;a time.;~;;Keys:;  Z  Stats;~"),
    (b"DATA", "aklb1", b";; Welcome;here.;;`"),
    (b"DATA", "aklb2", b";;Good!;;First kill;a(n);   Good luck.;~`"),
    (b"DATA", "aklb3", b";;  Well;done.;`"),
    (b"FONT", "ARIAL_BLACK", font([(3, 5, 0), (4, 5, 254), (2, 5, 128)])),
    (b"FONT", "NEAT_FONT", font([(6, 9, 0), (7, 9, 191)])),
    (b"info", "GrabberInfo", b"For the grabber\0"),
)


def datafile(objects: Sequence[tuple[bytes, str, bytes]] = OBJECTS) -> bytes:
    """A datafile of the Allegro library, packed without a single repeat."""
    plain = b"ALL." + struct.pack(">I", len(objects))
    for kind, name, data in objects:
        for about, text in ((b"DATE", "11-15-1997"), (b"NAME", name)):
            plain += b"prop" + about + struct.pack(">I", len(text)) + text.encode()
        plain += kind + struct.pack(">2I", len(data), len(data)) + data
    pieces = (plain[at : at + 8] for at in range(0, len(plain), 8))
    return b"slh!" + b"".join(b"\xff" + piece for piece in pieces)


def player(
    lucky: int = 1234,
    *,
    name: bytes = b"Ada\0left over",
    kind: bytes = b"M",
    place: tuple[int, int] = (3, 4),
    quest: int = -3,
    visited: int = 1,
) -> bytes:
    """A saved game, ``PLAYER.U0``."""
    character, owned = (20, 18, 15, 12, 10, 33), (40, 1, 0, 2, 0, 1)
    after = (lucky, 5, *place, 0, 0, 1, 0, 0, quest, visited, 0)
    return struct.pack("<12i24sc3x12i", *character, *owned, name, kind, *after)


def _song(beats: int) -> bytes:
    """A note as long as *beats*, at 120 a minute."""
    return midi(b"\0\x90\x3c\x40" + bytes([0x80 | beats * 480 >> 7, beats * 480 & 127])
                + b"\x80\x3c\0\0\xff\x2f\0")  # fmt: skip


@lru_cache(maxsize=None)
def akalabeth_files() -> Mapping[str, bytes]:
    """File name -> contents of the made-up game."""
    return {
        "AK.EXE": wrapped(image()[0]),
        "AK.DAT": datafile(),
        "INTRO.MID": _song(1),
        "OVER.MID": _song(2),
        "SHOP.MID": _song(3),
        "LORDBRIT.MID": _song(4),
        "DUNGEON.MID": _song(5),
    }


def akalabeth_install(root: Path) -> Path:
    """The made-up game in the folder *root*; two of its files have names in lower case, as
    copies on Linux may."""
    root.mkdir(parents=True, exist_ok=True)
    for name, data in akalabeth_files().items():
        lower = name in ("AK.DAT", "SHOP.MID")
        (root / (name.lower() if lower else name)).write_bytes(data)
    return root
