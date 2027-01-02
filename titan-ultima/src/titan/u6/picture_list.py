"""The pictures an Ultima VI install has (``titan._meta.list_pictures`` provider).

The game has no sprites as such: things are drawn with 16x16 tiles. ``BASETILE`` says which
tile each object number starts at, so an object's frames are the tiles from there to where
the next object starts, and ``TILEFLAG`` which of them stand for two or four tiles drawn
together. Martian Dreams and Savage Empire work the same way and use :func:`object_pictures`
too.

The parts of the screen and the pictures of the story are in ``.SHP`` and ``.PTR``
libraries, one frame of an Ultima VII shape in each entry, and in ``.BMP`` files: the width and
the height in two bytes each, then the pixels, all compressed. Nothing in the files says which
palette a picture is for; the game's program knows.
"""

from __future__ import annotations

__all__ = [
    "LibrarySet",
    "avatar_and_strangers",
    "library_portraits",
    "portrait_numbers",
    "library_sets",
    "library_shapes",
    "list_pictures",
    "object_frame_bytes",
    "object_frame_finder",
    "object_frames",
    "object_pictures",
    "tile_frame",
    "tile_sets",
]

import re
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence, Union

import numpy as np
from PIL import Image

from titan._archive_list import files, install_of
from titan._meta import OWN_PALETTE, Flavor, PictureSetInfo
from titan._picture_list import (
    Part,
    joined,
    more_files,
    part_name,
    picture_set,
    shape_frames,
)
from titan.archives import open_archive
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Frame, Picture, PictureSet
from titan.protocols import Palette
from titan.u6.actor import U6Actors
from titan.u6.game_profile import U6_PROFILE, U6GameProfile
from titan.u6.gamestate import OFFSET_PORTRAIT
from titan.u6.look import U6ObjectNames
from titan.u6.lzw import U6Lzw
from titan.u6.object import read_basetile
from titan.u6.palette import U6Palette
from titan.u6.palette_list import palette_files
from titan.u6.tile import TILE_DIM, U6AnimData, U6Tiles
from titan.u6.tileflag import U6TileFlagEntry, U6TileFlags
from titan.u7.shape import U7Shape

GROUND_TILES = 256
"""The map is made of the tiles below this: ``CHUNKS`` has one byte for each."""
PORTRAIT_SIZE = (56, 64)
_AVATAR, _PUSHME = 1, 130
_SHRINES = 192
"""The first person who is a shrine, or a conversation many have. None has a portrait."""
_STRANGERS = 224
"""The first of the people who come and go: those that eggs bring."""
_KINDS = {0x175: 191, 0x17E: 192, 0x16B: 193}
"""The portraits of a wisp, a guard and a gargoyle, whoever they are."""
_TALKS = {191: 201, 192: 202}
"""The conversations of the first two."""
_AVATAR_FACES = 194
"""The first portrait of ``PORTRAIT.Z``, numbered on from those of ``PORTRAIT.A`` and ``.B``."""
Cell = tuple[int, int, int]
GetPalette = Callable[[int], Palette]
"""The palette for an entry of a library, by its number."""


@dataclass(frozen=True)
class LibrarySet:
    """A set of the pictures in some files, for :func:`library_sets`."""

    key: str
    title: str
    subject: str
    files: Mapping[str, str]
    """Name -> key of the palette its pictures are drawn with."""
    noun: str = ""
    others: Mapping[tuple[str, int], str] = field(default_factory=dict)
    """The entries drawn with another palette, by file and number."""


_SETS = (
    LibrarySet(
        "windows",
        "Windows and panels",
        "gumps",
        dict.fromkeys(
            ("VELLUM1.SHP", "BLOCKS.SHP", "PAPER.BMP", "NEWMAGIC.BMP", "WORLDMAP.BMP"),
            "game",
        ),
    ),
    LibrarySet(
        "menu",
        "Main menu and title",
        "gumps",
        {"MAINMENU.SHP": "index:0", "TITLES.SHP": "index:0"},
    ),
    LibrarySet(
        "pointers",
        "Mouse pointers",
        "gumps",
        {"U6MCGA.PTR": "game", "INTRO.PTR": "game"},
        "pointer",
    ),
    LibrarySet(
        "introduction",
        "Introduction",
        "scenes",
        {"INTRO_1.SHP": "index:1", "INTRO_2.SHP": "index:2", "INTRO_3.SHP": "index:3"},
        # who made the game
        others={("INTRO_1.SHP", 69): "index:0", ("INTRO_1.SHP", 70): "index:0"},
    ),
    LibrarySet(
        "creation",
        "Creating a character",
        "scenes",
        {"WOODS.SHP": "index:4", "GYPSY.SHP": "index:5", "MONTAGE.SHP": "index:0"},
        # the potion
        others={("GYPSY.SHP", 198): "index:6", ("GYPSY.SHP", 199): "index:6"},
    ),
    LibrarySet(
        "rescue",
        "The rescue from the gargoyles",
        "scenes",
        {"INTRO.SHP": "index:7"},
    ),
    LibrarySet("ending", "Ending", "scenes", {"END.SHP": "ending"}),
)
"""The files with parts of the screen and with the pictures of the story."""


def object_frames(
    basetile: Sequence[int], flags: Sequence[U6TileFlagEntry]
) -> dict[int, list[tuple[Cell, ...]]]:
    """Object number -> its frames, each the ``(dx, dy, tile)`` it is drawn with."""
    found = {}
    last = len(flags) - 1
    # In Savage Empire, several unused numbers start at the last tile, which is another's.
    taken = {last} if basetile.count(last) > 1 else set()
    starts = sorted({*basetile} - taken) + [len(flags)]
    for number, start in enumerate(basetile):
        # Object 0 is "nothing": its tiles are the ground's. Unused numbers repeat a start.
        if number == 0 or start == 0 or start in taken:
            continue
        taken.add(start)
        end = starts[starts.index(start) + 1]
        cells = [
            tuple(flags[tile].double_size_footprint(tile)) for tile in range(start, end)
        ]
        parts = {
            tile
            for anchor, group in zip(range(start, end), cells)
            for _dx, _dy, tile in group
            if tile != anchor
        }
        found[number] = [
            group for tile, group in zip(range(start, end), cells) if tile not in parts
        ]
    return found


def tile_frame(
    tiles: U6Tiles, cells: Sequence[Cell], palette: Union[ColorTable, Palette]
) -> Frame:
    """What the tiles *cells* show together. The game places the one at 0, 0."""
    left, top = min(x for x, _y, _t in cells), min(y for _x, y, _t in cells)
    right, bottom = max(x for x, _y, _t in cells), max(y for _x, y, _t in cells)
    image = Image.new(
        "RGBA", ((right + 1 - left) * TILE_DIM, (bottom + 1 - top) * TILE_DIM)
    )
    for x, y, tile in cells:
        part = tiles.to_pil_image(tile, palette)
        image.paste(part, ((x - left) * TILE_DIM, (y - top) * TILE_DIM), part)
    return Frame(image, (-left * TILE_DIM, -top * TILE_DIM))


def object_frame_bytes(folder: Path) -> dict[int, list[int]]:
    """For each picture in :func:`object_pictures`, what the frame byte of an object is that
    looks like each of its frames. The byte counts tiles, also those that are only parts of a
    larger frame."""
    basetile = read_basetile(folder / "BASETILE")
    flags = U6TileFlags.from_file(folder / "TILEFLAG")
    return {
        number: [
            next(tile for x, y, tile in cells if x == y == 0) - basetile[number]
            for cells in frames
        ]
        for number, frames in object_frames(basetile, flags).items()
    }


def object_frame_finder(
    folder: Path,
) -> Callable[[int, int], Optional[tuple[int, int]]]:
    """For an object's number and its frame byte: its picture in :func:`object_pictures` and
    which of that one's frames, or ``None``."""
    found = {
        (number, frame): (number, index)
        for number, frames in object_frame_bytes(folder).items()
        for index, frame in enumerate(frames)
    }
    return lambda number, frame: found.get((number, frame))


def object_pictures(
    folder: Path,
    names: U6ObjectNames,
    palette: Palette,
    profile: U6GameProfile = U6_PROFILE,
) -> PictureSet:
    """Everything that can stand on the map, by object number: things, people, animals."""
    tiles = U6Tiles.from_directory(folder, profile=profile)
    flags = U6TileFlags.from_file(folder / "TILEFLAG")
    basetile = read_basetile(folder / "BASETILE")
    frames = object_frames(basetile, flags)

    def name(number: int) -> str:
        entry = names.get_entry(basetile[number])
        return entry.singular() if entry else ""

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        return [tile_frame(tiles, cells, given or palette) for cells in frames[number]]

    return PictureSet(
        (Picture(number, name(number), len(group)) for number, group in frames.items()),
        draw,
    )


def _tiles(
    folder: Path,
    names: U6ObjectNames,
    palette: Palette,
    profile: U6GameProfile,
    ground: bool,
) -> PictureSet:
    """The ground's tiles with the frames ``ANIMDATA`` has for them, or every tile."""
    tiles = U6Tiles.from_directory(folder, profile=profile)
    frames = {number: [number] for number in range(tiles.num_tiles)}
    if ground:
        frames = {number: frames[number] for number in range(GROUND_TILES)}
        for path in files(folder, "ANIMDATA"):
            for entry in U6AnimData.from_file(path).entries:
                if entry.placeholder_tile in frames:
                    count = (entry.and_mask >> entry.shift) + 1
                    first = entry.first_frame_tile
                    frames[entry.placeholder_tile] = list(range(first, first + count))

    def name(number: int) -> str:
        entry = names.get_entry(number)
        return entry.singular() if entry else ""

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        return [
            Frame(tiles.to_pil_image(tile, given or palette)) for tile in frames[number]
        ]

    return PictureSet((Picture(n, name(n), len(f)) for n, f in frames.items()), draw)


def tile_sets(
    folder: Path,
    names: Callable[[], U6ObjectNames],
    palette: Callable[[], Palette],
    profile: U6GameProfile = U6_PROFILE,
) -> list[PictureSetInfo]:
    """The tiles of the ground, and all there are."""
    if not (files(folder, "MAPTILES.VGA") and files(folder, "OBJTILES.VGA")):
        return []
    return [
        picture_set(
            key,
            title,
            folder / name,
            lambda ground=key == "ground": _tiles(  # type: ignore[misc]
                folder, names(), palette(), profile, ground
            ),
            note,
            palette="game",
            subject="tiles",
            noun="tile",
        )
        for key, title, name, note in (
            ("ground", "Ground and walls", "MAPTILES.VGA", ""),
            ("all", "Every tile", "OBJTILES.VGA", "The parts objects are made of too"),
        )
    ]


def library_portraits(
    paths: Sequence[Path],
    palette: Palette,
    draw: Callable[[bytes, Palette], list[Frame]],
    name: Callable[[Path, int], str],
) -> PictureSet:
    """The entries of the libraries *paths*, numbered on from one file to the next.
    *name* gets the file and that number."""
    data: dict[int, bytes] = {}
    pictures = []
    first = 0
    for path in paths:
        with open_archive(path, "library") as library:
            for entry in library.entries:
                number, body = first + entry.index, library.read(entry.index)
                count = len(draw(body, palette))
                if count:
                    data[number] = body
                    pictures.append(Picture(number, name(path, number), count))
            first += library.slots
    return PictureSet(
        pictures, lambda number, given: draw(data[number], given or palette)
    )


def _portrait(data: bytes, palette: Palette) -> list[Frame]:
    width, height = PORTRAIT_SIZE
    if len(data) < width * height:
        raise InvalidDataError(f"a portrait has {len(data)} bytes, too few")
    pixels = np.frombuffer(data, np.uint8, width * height).reshape(height, width)
    image = Image.fromarray(pixels, mode="P")
    image.putpalette(palette.to_flat_rgb())
    return [Frame(image.convert("RGBA"))]


def portrait_numbers(
    paths: Sequence[Path],
    first: int,
    shared: Mapping[int, Optional[int]],
) -> dict[int, int]:
    """The number of each person's portrait in the libraries *paths*, where person *first* has
    the first one. *shared* has those whose isn't at their own number: which one they have, or
    ``None`` for no portrait."""
    there: set[int] = set()
    at = 0
    for path in paths:
        with open_archive(path, "library") as library:
            there.update(at + entry.index for entry in library.entries)
            at += library.slots
    whose = {**{first + number: number for number in there}, **shared}
    return {person: n for person, n in whose.items() if n is not None and n in there}


def avatar_and_strangers(objlist: bytes) -> dict[int, Optional[int]]:
    """Whose portrait in Ultima VI isn't the one of their number, by an ``OBJLIST``, for
    :func:`portrait_numbers`. The Avatar has the face the player chose, the wisps, guards and
    gargoyles that come and go have one for each kind, and shrines have none. What would be
    the Avatar's by the number is the Pushme Pullyu."""
    faces: dict[int, Optional[int]] = dict.fromkeys(range(_SHRINES, 256))
    faces.update({talk: number for number, talk in _TALKS.items()})
    for actor in U6Actors.parse(objlist)[_STRANGERS:]:
        faces[actor.actor_id] = _KINDS.get(actor.obj_n)
    chosen = objlist[OFFSET_PORTRAIT] if len(objlist) > OFFSET_PORTRAIT else 0
    faces[_AVATAR] = _AVATAR_FACES + chosen - 1 if chosen else None
    return faces


def speaker_names(paths: Sequence[Path]) -> dict[int, str]:
    """NPC number -> name, from the start of each conversation in ``CONVERSE.A``/``.B``:
    0xFF, the number, the name, then the next instruction."""
    names = {}
    for path in paths:
        with open_archive(path, "library") as library:
            for entry in library.entries:
                script = library.read(entry.index).lstrip(b"\0")
                name = re.match(rb"\xff(?s:.)([^\x80-\xff]+)", script)
                if name:
                    text = name[1].decode("cp437")
                    # A stop would end the name: "Dr_ Cat".
                    text = text.replace("_ ", ". ").replace("_", " ")
                    names[script[1]] = text.strip()
    return names


def library_sets(
    folder: Path,
    sets: Iterable[LibrarySet],
    palettes: Mapping[str, Callable[[], Palette]],
    read: Callable[[Path, GetPalette], list[Part]],
) -> list[PictureSetInfo]:
    """*sets* as far as the files are there, and their palettes among *palettes*. *read* gets
    the pictures of one file."""
    found = []
    for info in sets:
        used = {
            path: key
            for name, key in info.files.items()
            if key in palettes
            for path in files(folder, name)
        }
        if not used:
            continue

        def load(
            info: LibrarySet = info, used: Mapping[Path, str] = used
        ) -> PictureSet:
            colors = lru_cache(maxsize=None)(lambda key: palettes[key]())
            parts: list[Part] = []
            for path, key in used.items():
                name = path.name.upper()
                parts += read(
                    path,
                    lambda n, name=name, key=key: colors(  # type: ignore[misc]
                        info.others.get((name, n), key)
                    ),
                )
            return joined(parts)

        keys = {*used.values(), *info.others.values()}
        first, *more = used
        found.append(
            picture_set(
                info.key,
                info.title,
                first,
                load,
                more_files(len(more)),
                palette=OWN_PALETTE if len(keys) > 1 else keys.pop(),
                subject=info.subject,
                noun=info.noun,
            )
        )
    return found


def library_shapes(
    path: Path, read: Callable[[bytes], U7Shape], colors: GetPalette
) -> list[Part]:
    """The entries of a library that are shapes, called after their place in it."""
    with open_archive(path) as library:
        found = {entry.index: library.read(entry.index) for entry in library.entries}
    parts = []
    for number, data in found.items():
        shape = read(data)

        def draw(
            given: Optional[ColorTable],
            shape: U7Shape = shape,
            palette: Palette = colors(number),
        ) -> list[Frame]:
            return shape_frames(shape, given or palette)

        if shape.frames:
            name = part_name(path, number, len(found))
            parts.append(Part(name, draw, len(shape.frames)))
    return parts


def _bitmap(path: Path, palette: Palette) -> Part:
    data = U6Lzw.decompress(path.read_bytes())
    width, height = struct.unpack_from("<HH", data) if len(data) > 4 else (0, 0)
    if not width * height or len(data) < 4 + width * height:
        raise InvalidDataError(f"{path}: not a picture of {width}x{height} pixels")
    pixels = np.frombuffer(data, np.uint8, width * height, 4).reshape(height, width)

    def draw(given: Optional[ColorTable]) -> list[Frame]:
        image = Image.fromarray(pixels, mode="P")
        image.putpalette((given or palette).to_flat_rgb())
        return [Frame(image.convert("RGBA"))]

    return Part(path.name, draw)


def _parts(path: Path, colors: GetPalette) -> list[Part]:
    if path.suffix.upper() == ".BMP":
        return [_bitmap(path, colors(0))]
    return library_shapes(path, U7Shape.from_frame, colors)


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    colors = files(root, "U6PAL")
    if colors and files(root, "OBJTILES.VGA") and files(root, "BASETILE"):

        def objects() -> PictureSet:
            names = U6ObjectNames.from_file(root / "LOOK.LZD")
            return object_pictures(root, names, U6Palette.from_file(colors[0]))

        found.append(
            picture_set(
                "objects",
                "Objects and people",
                root / "OBJTILES.VGA",
                objects,
                palette="game",
            )
        )
    faces = files(root, "PORTRAIT.A", "PORTRAIT.B", "PORTRAIT.Z")
    if colors and faces:

        def portraits() -> PictureSet:
            names = speaker_names(files(root, "CONVERSE.A", "CONVERSE.B"))

            def name(path: Path, number: int) -> str:
                if path.suffix.upper() == ".Z":  # one for each way the Avatar can look
                    return "Avatar"
                if number in _KINDS.values():
                    return names.get(_TALKS.get(number, 0), "Gargoyle")
                return names.get(number + 1 if number else _PUSHME, "")

            return library_portraits(
                faces, U6Palette.from_file(colors[0]), _portrait, name
            )

        found.append(
            picture_set("portraits", "Portraits", faces[0], portraits, palette="game")
        )
    if colors:
        found += tile_sets(
            root,
            lambda: U6ObjectNames.from_file(root / "LOOK.LZD"),
            lambda: U6Palette.from_file(colors[0]),
        )
    palettes = {
        key: lambda path=path, number=number: U6Palette.from_file(path, number)
        for key, (path, number, _title) in palette_files(root).items()
    }
    if colors:
        palettes["game"] = lambda: U6Palette.from_file(colors[0])
    return found + library_sets(root, _SETS, palettes, _parts)
