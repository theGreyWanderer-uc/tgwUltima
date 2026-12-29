"""The pictures a Martian Dreams install has (``titan._meta.list_pictures`` provider):
objects drawn with tiles, as in Ultima VI, and portraits, parts of the screen and the
pictures of its story stored as Ultima VII shapes.

A ``MIDGAME`` file shows what happens at some point of the game in up to three steps. Entry 0
says nothing; each step has five: three lines of text, a picture, and the Avatar to put in
front of it, as a man and as a woman. ``*END*`` stands for a line that isn't there.
"""

from __future__ import annotations

__all__ = ["list_pictures"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import Part, part_name, picture_set, shape_frames, shape_parts
from titan.archives import open_archive
from titan.md.actor import AVATAR_FACES
from titan.md.game_profile import MD_PROFILE, resolve_martian_directory
from titan.md.palette_list import palette_files
from titan.md.references import read_martian_names
from titan.md.text_list import QUOTE_ENDS
from titan.pictures import ColorTable, Frame, PictureSet
from titan.protocols import Palette
from titan.u6.palette import U6Palette
from titan.u6.picture_list import (
    GetPalette,
    LibrarySet,
    library_portraits,
    library_sets,
    library_shapes,
    object_pictures,
    speaker_names,
    tile_sets,
)
from titan.u7.shape import U7Shape

_SETS = (
    LibrarySet(
        "windows",
        "Windows and panels",
        "gumps",
        dict.fromkeys(("MDSCREEN.LZC", "MDBACK.LZC", "MDMAP.LZC"), "game"),
    ),
    LibrarySet(
        "menu",
        "Main menu and titles",
        "gumps",
        dict.fromkeys(("MDMENU.LZC", "LOGOS.LZC"), "scenes"),
    ),
    LibrarySet(
        "pointers", "Mouse pointers", "gumps", {"MDCURSOR.PTR": "game"}, "pointer"
    ),
    LibrarySet(
        "title",
        "Title sequence",
        "scenes",
        {
            "TITLE.LZC": "title",
            **dict.fromkeys(
                (
                    "FAIR.LZC",
                    "LOWELL.LZC",
                    "FUSE.LZC",
                    "FLASH.LZC",
                    "FLIGHT.LZC",
                    "CABIN.LZC",
                    "MARS.LZC",
                    "CREDITS.LZC",
                ),
                "scenes",
            ),
        },
    ),
    LibrarySet(
        "introduction",
        "Introduction",
        "scenes",
        dict.fromkeys(
            (
                "SCENE1.LZC",
                "SCENE2.LZC",
                "SCENE3.LZC",
                "SCENE4A.LZC",
                "SCENE4B.LZC",
                "MOONGATE.LZC",
            ),
            "scenes",
        ),
    ),
    LibrarySet("creation", "Creating a character", "scenes", {"CREATE.LZC": "scenes"}),
    LibrarySet(
        "events",
        "Events in the game",
        "scenes",
        dict.fromkeys((f"MIDGAME{n}.LZC" for n in "123456789ABCD"), "game"),
    ),
    LibrarySet("obelisks", "Symbols on the obelisks", "scenes", {"MDREAM.LZC": "game"}),
    LibrarySet("ending", "Ending", "scenes", {"ENDGAME.LZC": "scenes"}),
)
"""The files with parts of the screen and with the pictures of the story."""
_STEP = 5
_NO_LINE = "*END*"
_AVATAR = "The Avatar, as a man and as a woman"


def _shape(data: bytes, palette: Palette) -> list[Frame]:
    return shape_frames(U7Shape.from_data(data), palette) if data else []


def _parts(path: Path, colors: GetPalette) -> list[Part]:
    if path.stem.upper().startswith("MIDGAME"):
        return _event(path, colors(0))
    if path.suffix.upper() != ".PTR":
        return library_shapes(path, U7Shape.from_data, colors)
    parts: list[Part] = []  # one shape, whose frames are the pointers
    with open_archive(path) as library:
        for entry in library.entries:
            shape = U7Shape.from_data(library.read(entry.index))
            parts += shape_parts(shape, colors(entry.index), lambda _n: "")
    return parts


def _event(path: Path, palette: Palette) -> list[Part]:
    """The pictures of a ``MIDGAME`` file, with what is said there."""
    with open_archive(path) as library:
        entries = {entry.index: library.read(entry.index) for entry in library.entries}
        slots = library.slots
    parts = []
    for first in range(1, slots, _STEP):
        lines = [
            " ".join(entries.get(n, b"").split(b"\0")[0].decode("cp437").split())
            for n in range(first, first + 3)
        ]
        said = " ".join(line for line in lines if line and line != _NO_LINE)
        for number, note in (
            (first + 3, said.replace("&", QUOTE_ENDS["&"])),
            (first + 4, _AVATAR),
        ):
            data = entries.get(number, b"")

            def draw(given: Optional[ColorTable], data: bytes = data) -> list[Frame]:
                return _shape(data, given or palette)

            count = U7Shape.count_frames_from_data(data)
            if count:
                parts.append(Part(part_name(path, number, slots), draw, count, note))
    return parts


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []  # without its palette there is nothing to draw with
    colors = root / "MDPAL"
    found = []
    if files(root, "OBJTILES.VGA") and files(root, "BASETILE"):

        def objects() -> PictureSet:
            names = read_martian_names(root)
            return object_pictures(root, names, U6Palette.from_file(colors), MD_PROFILE)

        found.append(
            picture_set(
                "objects",
                "Objects and people",
                root / "OBJTILES.VGA",
                objects,
                palette="game",
            )
        )
    for key, title, name in (
        ("portraits", "Portraits", "MDFACES.LZC"),
        ("figures", "Figures in the inventory", "MDINV.LZC"),
    ):
        for path in files(root, name):

            def portraits(
                path: Path = path, named: bool = key == "portraits"
            ) -> PictureSet:
                names = {}
                if named:
                    names = speaker_names(files(root, "TALK.LZC"))
                    names.update(dict.fromkeys(AVATAR_FACES, "Avatar"))
                return library_portraits(
                    [path],
                    U6Palette.from_file(colors),
                    _shape,
                    lambda _path, number: names.get(number, ""),
                )

            found.append(picture_set(key, title, path, portraits, palette="game"))
    found += tile_sets(
        root,
        lambda: read_martian_names(root),
        lambda: U6Palette.from_file(colors),
        MD_PROFILE,
    )
    palettes = {"game": lambda: U6Palette.from_file(colors)}
    for key, (path, _title) in palette_files(root).items():
        palettes[key] = lambda path=path: U6Palette.from_file(path)  # type: ignore[misc]
    return found + library_sets(root, _SETS, palettes, _parts)
