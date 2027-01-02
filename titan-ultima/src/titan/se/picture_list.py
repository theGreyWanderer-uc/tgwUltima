"""The pictures a Savage Empire install has (``titan._meta.list_pictures`` provider): objects
drawn with tiles, as in Ultima VI, and portraits, parts of the screen and the pictures of its
story stored as Ultima VII shapes.

What happens at some points of the game is in the ``MIDGAME`` files (:mod:`titan.u6.midgame`).
Which palette a picture is for is from the public project ``u6se-decompiled``; no code or text
is from there.
"""

from __future__ import annotations

__all__ = ["list_pictures"]

from pathlib import Path

from titan._archive_list import files, install_of
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import Part, picture_set, shape_frames, shape_parts
from titan.archives import open_archive
from titan.pictures import Frame, PictureSet
from titan.protocols import Palette
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.palette_list import scene_palettes
from titan.se.references import (
    face_names,
    read_savage_dialogue,
    read_savage_names,
)
from titan.u6.midgame import scene_parts
from titan.u6.palette import U6Palette
from titan.u6.picture_list import (
    GetPalette,
    LibrarySet,
    library_portraits,
    library_sets,
    library_shapes,
    object_pictures,
    tile_sets,
)
from titan.u7.shape import U7Shape

_SETS = (
    LibrarySet(
        "windows",
        "Windows and panels",
        "gumps",
        {"SCREEN.LZC": "game", "BKGRND.LZC": "game"},
    ),
    LibrarySet(
        "pointers", "Mouse pointers", "gumps", {"SECURSOR.PTR": "game"}, "pointer"
    ),
    LibrarySet("title", "Title sequence", "scenes", {"TITLE.LZC": "title"}),
    LibrarySet("introduction", "Introduction", "scenes", {"INTRO.LZC": "introduction"}),
    LibrarySet(
        "creation",
        "Menu, creating a character and credits",
        "scenes",
        {"CREATE.LZC": "story"},
        # the main menu and the credits
        others={("CREATE.LZC", number): "introduction" for number in (0, 6)},
    ),
    LibrarySet(
        "events",
        "Events in the game",
        "scenes",
        dict.fromkeys((f"MIDGAME{number}.LZC" for number in range(1, 6)), "game"),
    ),
    LibrarySet("ending", "Ending", "scenes", {"ENDGAME.LZC": "story"}),
)
"""The files with parts of the screen and with the pictures of the story."""


def _shape(data: bytes, palette: Palette) -> list[Frame]:
    return shape_frames(U7Shape.from_data(data), palette) if data else []


def _parts(path: Path, colors: GetPalette) -> list[Part]:
    if path.stem.upper().startswith("MIDGAME"):
        return scene_parts(path, colors(0))
    if path.suffix.upper() != ".PTR":
        return library_shapes(path, U7Shape.from_data, colors)
    parts: list[Part] = []  # one shape, whose frames are the pointers
    with open_archive(path) as library:
        for entry in library.entries:
            shape = U7Shape.from_data(library.read(entry.index))
            parts += shape_parts(shape, colors(entry.index), lambda _n: "")
    return parts


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []  # without its palette there is nothing to draw with
    colors = root / SE_PROFILE.palette_filename
    found = []
    if files(root, "OBJTILES.VGA") and files(root, "BASETILE"):

        def objects() -> PictureSet:
            names = read_savage_names(root)
            return object_pictures(root, names, U6Palette.from_file(colors), SE_PROFILE)

        found.append(
            picture_set(
                "objects",
                "Objects and people",
                root / "OBJTILES.VGA",
                objects,
                palette="game",
            )
        )
    for path in files(root, "FACES.LZC"):

        def portraits(path: Path = path) -> PictureSet:
            talk = read_savage_dialogue(root) if files(root, "TALK.LZC") else []
            names = face_names(talk)
            return library_portraits(
                [path],
                U6Palette.from_file(colors),
                _shape,
                lambda _path, number: names.get(number, ""),
            )

        found.append(
            picture_set("portraits", "Portraits", path, portraits, palette="game")
        )
    found += tile_sets(
        root,
        lambda: read_savage_names(root),
        lambda: U6Palette.from_file(colors),
        SE_PROFILE,
    )
    palettes = {"game": lambda: U6Palette.from_file(colors)}
    for key, (_path, read) in scene_palettes(root).items():
        palettes[key] = read
    return found + library_sets(root, _SETS, palettes, _parts)
