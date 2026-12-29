"""Files with something that moves in them, as each game stores it, built from the formats'
descriptions: a frame or two, a few pixels each."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence

import av
import numpy as np

from tests.test_u9_model import (
    _corner,
    _face,
    _limb_header,
    _lod,
    _material,
    _model_header,
)

# -- Ultima Online ----------------------------------------------------------------------


def _uo_frame(color: int, size: tuple[int, int], middle: tuple[int, int]) -> bytes:
    """A frame filled with the palette's colour *color*, a run for each row."""
    (width, height), (x, y) = size, middle
    data = struct.pack("<4h", x, y, width, height)
    for row in range(height):
        across, down = -x & 0x3FF, (row - y - height) & 0x3FF
        data += struct.pack("<I", across << 22 | down << 12 | width)
        data += bytes([color]) * width
    return data + struct.pack("<I", 0x7FFF7FFF)


def _uo_palette(colors: Sequence[int]) -> bytes:
    return struct.pack(f"<{len(colors)}H", *colors).ljust(512, b"\0")


def uo_side(
    *colors: int, size: tuple[int, int] = (3, 2), middle: tuple[int, int] = (1, 0)
) -> bytes:
    """An entry of ``anim.mul``: a frame in each of the 16-bit *colors*."""
    frames = [_uo_frame(n, size, middle) for n in range(len(colors))]
    at = 4 + 4 * len(frames)
    places = []
    for frame in frames:
        places.append(at)
        at += len(frame)
    table = struct.pack(f"<{len(frames) + 1}I", len(frames), *places)
    return _uo_palette(colors) + table + b"".join(frames)


def uo_packed_sides(*sides: Sequence[int]) -> bytes:
    """An entry of ``AnimationFrame1.uop``: the frames of all five sides, each with its own
    colours."""
    frames = [color for side in sides for color in side]
    table, body = b"", b""
    for number, color in enumerate(frames):
        here = 16 * number
        data = _uo_palette([color]) + _uo_frame(0, (3, 2), (1, 0))
        table += struct.pack(
            "<2H4hI", 0, number + 1, 0, 0, 0, 0, 16 * len(frames) + len(body) - here
        )
        body += data
    return b"AMOU" + bytes(28) + struct.pack("<2I", len(frames), 40) + table + body


# -- Ultima VIII ------------------------------------------------------------------------


def u8_moves(shapes: Mapping[int, Mapping[int, Sequence[int]]], repeat: int) -> bytes:
    """An ``ANIM.DAT``: shape -> move -> the frames it goes through, the first frame of each
    side being as much higher as the side's number. The second frame of a move is mirrored.
    """
    data = bytearray(8192)
    for shape, moves in shapes.items():
        struct.pack_into("<I", data, 4 * shape, len(data))
        table = len(data)
        data += bytes(256)
        for move, frames in moves.items():
            struct.pack_into("<I", data, table + 4 * move, len(data))
            data += struct.pack("<I", len(frames) | repeat << 16)
            for side in range(8):
                for step, frame in enumerate(frames):
                    data += struct.pack(
                        "<HbBH", frame + side, 0, 0, 0x4000 if step == 1 else 0
                    )
    return bytes(data)


# -- Ultima Underworld ------------------------------------------------------------------


def uw_frame(value: int, width: int = 2, height: int = 2) -> bytes:
    """A creature's frame, all of one colour of its palette, its feet at the bottom."""
    count = width * height
    assert 3 <= count < 16 and value < 16
    head = bytes((width, height, 1, height, 8)) + struct.pack("<H", 2)
    return head + bytes([count << 4 | value])


def _together(frames: Sequence[bytes], start: int) -> tuple[list[int], bytes]:
    places = []
    for frame in frames:
        places.append(start)
        start += len(frame)
    return places, b"".join(frames)


def uw1_page(
    base: int,
    slots: Mapping[int, Sequence[int]],
    palettes: Sequence[bytes],
    frames: Sequence[bytes],
) -> bytes:
    """A ``CRnnPAGE.Npp``: move -> its frames, the four palettes, the frames."""
    count = max(slots) - base + 1
    table = bytearray(b"\xff" * count)
    lists = b""
    for number, (slot, shown) in enumerate(slots.items()):
        table[slot - base] = number
        lists += bytes(shown).ljust(8, b"\xff")
    data = bytes((base, count)) + table + bytes([len(slots)]) + lists
    data += bytes([len(palettes)]) + b"".join(p.ljust(32, b"\0") for p in palettes)
    data += bytes((len(frames), 0))
    places, body = _together(frames, len(data) + 2 * len(frames))
    return data + struct.pack(f"<{len(places)}H", *places) + body


def uw2_frames(palettes: Sequence[bytes], frames: Mapping[int, bytes]) -> bytes:
    """A ``CRnn.pp``: four palettes, and some of the creature's frames by their number."""
    data = b"".join(p.ljust(32, b"\0") for p in palettes).ljust(128, b"\0")
    places, body = _together(list(frames.values()), len(data) + 512)
    table = [0] * 256
    for number, place in zip(frames, places):
        table[number] = place
    return data + struct.pack("<256H", *table) + body


def uw2_lists(moves: Mapping[int, Sequence[Sequence[int]]]) -> bytes:
    """A creature's part of ``CR.AN``: move -> the frames for each of its eight sides."""
    data = bytearray(512)
    for move, sides in moves.items():
        for side, frames in enumerate(sides):
            at = 64 * move + 8 * side
            data[at : at + 8] = bytes(frames).ljust(7, b"\0") + bytes([len(frames)])
    return bytes(data)


def uw_effects(first: int, count: int) -> bytes:
    """An ``OBJECTS.DAT`` whose first effect has *count* pictures from *first* on."""
    data = bytearray(0xDA2 + 64)
    data[0xDA2 : 0xDA2 + 4] = bytes((0, 0, first, count))
    return bytes(data)


def film(
    *records: bytes,
    size: tuple[int, int] = (4, 2),
    speed: int = 5,
    back_to_start: bool = False,
    each: int = 256,
) -> bytes:
    """A film of DeluxePaint Animation with *each* records on a page. Colour 1 is red."""
    data = bytearray(2816)
    pages = [records[at : at + each] for at in range(0, len(records), each)]
    data[:4], data[16:20] = b"LPF ", b"ANIM"
    struct.pack_into("<H", data, 6, len(pages))
    struct.pack_into("<2H", data, 20, *size)
    data[26] = data[27] = back_to_start
    struct.pack_into("<IH", data, 64, len(records), speed)
    data[256 + 4 : 256 + 8] = bytes((0, 0, 255, 0))  # blue, green, red
    for number, page in enumerate(pages):
        lengths = [len(record) for record in page]
        line = struct.pack("<3H", number * each, len(page), sum(lengths))
        data[1280 + 6 * number : 1286 + 6 * number] = line
        start = 2816 + number * 0x10000
        data += bytes(start - len(data))
        data += line + bytes(2) + struct.pack(f"<{len(page)}H", *lengths)
        data += b"".join(page)
    return bytes(data)


def film_record(*operations: bytes) -> bytes:
    """A picture of a :func:`film`; without *operations*, the one before it again."""
    return b"B\0\0\0" + b"".join(operations) + b"\x80\0\0"


# -- Ultima IX --------------------------------------------------------------------------


def u9_model(limbs: Sequence[tuple[int, int, tuple[float, float, float]]]) -> bytes:
    """A model with a triangle, half a unit wide, for each limb: its ID, its parent's and
    where it is from there."""
    corners = [(0.0, 0.0, 0.0), (0.5, 0.0, 0.0), (0.0, 0.0, 0.5)]
    face = _face(tuple(_corner(n, uv=(n / 2, 0)) for n in range(3)))  # type: ignore[arg-type]
    lod = _lod(corners, [face], [_material(1025, first_face=0, face_count=1)])
    first = 0x90 + 8 * len(limbs)
    heads = b"".join(_limb_header(own, parent, at) for own, parent, at in limbs)
    table = b"".join(
        struct.pack("<2I", first + 0x30 * n, first + len(heads) + len(lod) * n)
        for n in range(len(limbs))
    )
    return _model_header(len(limbs), 1) + table + heads + lod * len(limbs)


def u9_clip(
    number: int, source: str, parts: Mapping[int, Sequence[tuple[float, ...]]]
) -> bytes:
    """A clip of ``anim.flx``: part -> how it's turned in each picture, ``w, x, y, z``.
    *source* is the file it was made from."""
    name = source.encode()
    count = max(map(len, parts.values()))
    words = [*parts, -559038737]
    data = struct.pack("<7i", number, 0, count - 1, count, 30, 33, len(name)) + name
    data += struct.pack(f"<{len(words) + 1}i", len(words), *words)
    data += struct.pack("<i", len(parts))
    for part, turns in parts.items():
        data += struct.pack("<2i4s", part, 4, b"PART") + struct.pack("<i", len(turns))
        for step, turn in enumerate(turns):
            data += struct.pack("<i10f", 33 * step, *turn, 0, 0, 0, 1, 1, 1)
    return data + struct.pack("<i", 0)


# -- Dungeon Siege ----------------------------------------------------------------------


def prs(
    bones: Mapping[
        str, tuple[Sequence[tuple[float, ...]], Sequence[tuple[float, ...]]]
    ],
    *,
    seconds: float = 0.2,
    version: int = 4,
    marks: Iterable[tuple[float, bytes]] = (),
    more: bytes = b"",
) -> bytes:
    """A PRS file. *bones*: name -> its turns (a moment and ``x, y, z, w``) and its places (a
    moment and ``x, y, z``), as many of both before version 3."""
    text = b"".join(n.encode() + bytes(4 - len(n) % 4) for n in bones)
    tag = bytes((version, 0, 0, 0))
    data = b"ANIM" + tag
    data += struct.pack("<2If3f4f4fI", len(text), len(bones), seconds, *[0.0] * 11, 0)
    data += text
    marks = list(marks)
    if marks:
        data += b"NOTE" + tag + struct.pack("<I", len(marks))
        data += b"".join(struct.pack("<f4s", *mark) for mark in marks)
    data += more
    for number, (turns, places) in enumerate(bones.values()):
        data += b"KLST" + tag + struct.pack("<2I", number, 0)
        if version < 3:
            data += struct.pack("<I", len(turns))
            for turn, place in zip(turns, places):
                data += struct.pack("<8f", *turn, *place[1:])
            continue
        data += struct.pack("<2I", len(turns), len(places))
        data += b"".join(struct.pack("<5f", *turn) for turn in turns)
        data += b"".join(struct.pack("<4f", *place) for place in places)
    return data + b"AEND" + tag


def asp_with_bones(
    bones: Sequence[tuple[str, int, tuple[float, float, float]]],
    corners: Sequence[tuple[tuple[float, float, float], Mapping[int, float]]],
    *,
    texture: str = "b_box",
    version: tuple[int, int] = (4, 0),
    order: Optional[Sequence[int]] = None,
) -> bytes:
    """A model of one triangle that bends. *bones*: name, the one it hangs on, where it is
    from there. *corners*: where each is, and how much it follows which bones."""

    def padded(text: str) -> bytes:
        return text.encode() + bytes(4 - len(text) % 4)

    tag = bytes((*version, 0, 0))
    names = b"".join(map(padded, (texture, *(name for name, _, _ in bones))))
    data = b"BMSH" + tag
    data += struct.pack("<6I", len(names), len(bones), 1, len(corners), 1, 0) + names
    data += b"BONH" + tag
    for number, (_name, parent, _place) in enumerate(bones):
        data += struct.pack("<3I", number, parent, 0)
    data += b"BSMM" + tag + struct.pack("<3I", 1, 0, 1)
    data += b"WCRN" + tag + struct.pack("<I", len(corners))
    first = 0 if version[0] >= 4 else 1
    for place, follows in corners:
        weights = [*follows.values(), 0.0, 0.0, 0.0, 0.0][:4]
        held = [*(bone + first for bone in follows), 0, 0, 0, 0][:4]
        data += struct.pack("<3f4f4B3f4B2f", *place, *weights, *held, *(0, 0, 1),
                            *[255] * 4, 0, 0)  # fmt: skip
    data += b"BTRI" + tag + struct.pack("<3I", 1, 0, len(corners))
    data += struct.pack("<3I", *(order or (0, 1, 2)))
    data += b"RPOS" + tag + struct.pack("<I", len(bones))
    whole: list[tuple[float, ...]] = []
    for number, (_name, parent, place) in enumerate(bones):
        before = whole[parent] if parent < number else (0.0, 0.0, 0.0)
        whole.append(tuple(a + b for a, b in zip(before, place)))
        away = [-value for value in whole[-1]]
        data += struct.pack("<7f", 0, 0, 0, 1, *away)
        data += struct.pack("<7f", 0, 0, 0, 1, *place)
    return data


# -- Ultima VII's scenes -------------------------------------------------------------------


def flic_colors(
    first: int, *colors: tuple[int, int, int], kind: int = 11
) -> tuple[int, bytes]:
    """A block that sets *colors* from number *first* on; of kind 11 they go up to 63."""
    data = struct.pack("<HBB", 1, first, len(colors)) + b"".join(map(bytes, colors))
    return kind, data


def flic_pixels(*rows: bytes) -> tuple[int, bytes]:
    """A block with all pixels: each row as it is."""
    return 15, b"".join(bytes([1, 256 - len(row)]) + row for row in rows)


def flic_change(row: int, column: int, pixels: bytes) -> tuple[int, bytes]:
    """A block that changes some pixels of one row."""
    return 12, struct.pack("<2H3B", row, 1, 1, column, len(pixels)) + pixels


def flic(
    *pictures: Sequence[tuple[int, bytes]],
    size: tuple[int, int] = (3, 3),
    speed: int = 7,
    kind: int = 0xAF11,
    first_is_whole: bool = False,
) -> bytes:
    """A film as the games have it: a block's length is made even, but the byte that makes it
    so is missing in the first picture (unless *first_is_whole*)."""
    made = b""
    # The last picture leads back to the first and isn't counted.
    for number, blocks in enumerate((*pictures, ())):
        body = b""
        for block, data in blocks:
            odd = len(data) % 2
            body += struct.pack("<IH", 6 + len(data) + odd, block) + data
            body += bytes(odd if number or first_is_whole else 0)
        made += struct.pack("<IHH8x", 16 + len(body), 0xF1FA, len(blocks)) + body
    start = (128 + len(made), kind, len(pictures), *size, 8, 3, speed)
    return struct.pack("<I6HI", *start).ljust(128, b"\0") + made


def u7_scenes(*parts: tuple[bytes, bytes, bytes]) -> bytes:
    """``INTRO.DAT`` or ``ENDGAME.DAT``: each part's kind, name and data."""
    data = b"INTR"
    for kind, name, held in parts:
        held = name.ljust(8, b"\0") + held
        data += kind + struct.pack(">I", len(held)) + held + bytes(len(held) % 2)
    return b"FORM" + struct.pack(">I", len(data)) + data


def video(path: Path, greys: Sequence[int], *, sound: bool = True) -> Path:
    """An MPEG-1 film as Ultima IX has them, 30 pictures a second, each all in one of the
    *greys*; every twelfth doesn't build on another. In an MPEG file, or what the name says."""
    kind = None if path.suffix in (".avi", ".mp4") else "mpeg"
    with av.open(str(path), "w", format=kind) as made:
        if greys:
            options = {"g": "12", "bf": "2", "qmin": "1", "qmax": "2"}
            seen = made.add_stream("mpeg1video", rate=30, options=options)
            settings = seen.codec_context
            settings.width, settings.height, settings.pix_fmt = 64, 48, "yuv420p"
        if sound:
            heard = made.add_stream("mp2", rate=44100, layout="stereo")
        for number, grey in enumerate(greys):
            pixels = np.full((48, 64, 3), grey, np.uint8)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = number
            made.mux(seen.encode(frame))
        if greys:
            made.mux(seen.encode(None))
        for piece in range((len(greys) or 30) * 1470 // 1152 if sound else 0):
            wave = 8000 * np.sin(np.arange(1152) / 8) + piece
            samples = np.repeat(wave.astype(np.int16), 2).reshape(1, -1)
            said = av.AudioFrame.from_ndarray(samples, format="s16", layout="stereo")
            said.sample_rate, said.pts = 44100, piece * 1152
            made.mux(heard.encode(said))
        if sound:
            made.mux(heard.encode(None))
    return path


def write(folder: Path, files: Mapping[str, bytes]) -> None:
    """The *files* in *folder*, which is made if need be."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
