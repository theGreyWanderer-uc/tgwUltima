"""The pictures an Ultima VII flavor has (``titan._meta.list_pictures`` provider): the
shapes of its VGA files, a mod's over the game's as Exult shows them, the pointers, and the
pictures of the main menu and the introduction.

Black Gate's introduction is in ``ENDSHAPE.FLX``, whatever the name says, and which of the
palettes in ``INTROPAL.DAT`` a picture is for only the program knows; what is here is how Exult
shows them. Serpent Isle's introduction and ending are films, but for one picture, the
Guardian's face, which talks in front of one of them (:mod:`titan.u7.scene_parts`).
"""

from __future__ import annotations

__all__ = [
    "MENU_FONTS",
    "flavor_target",
    "is_font",
    "layers",
    "list_pictures",
    "patched_from",
]

import struct
from dataclasses import replace
from pathlib import Path
from typing import Mapping, Optional, Sequence

from titan._archive_list import install_of
from titan._flic import read_film
from titan._meta import (
    OWN_PALETTE,
    Flavor,
    PictureSetInfo,
    flavor_config,
    list_mods,
)
from titan._picture_list import (
    Part,
    joined,
    listed_names,
    picture_set,
    shape_frames,
    shape_parts,
)
from titan.archives import open_archive
from titan.errors import InvalidDataError, TitanError
from titan.pictures import ColorTable, Frame, Picture, PictureSet
from titan.u7.archive_targets import ArchiveTarget
from titan.u7.container_gump import load_u7_container_gumps
from titan.u7.palette import U7Palette
from titan.u7.scene_parts import FILM, SHAPE, read_scene_parts
from titan.u7.shape import FIRST_OBJ_SHAPE, U7Shape
from titan.u7.shape_archive import find_archive
from titan.u7.shape_browser import ShapeLibrary, load_library, load_palette
from titan.u7.shape_validation import validate_u7_shape_data
from titan.u7.world import WorldQueryParams, load_query_metadata

_SETS = (
    ("objects", "Objects and people", "SHAPES.VGA", "sprites", "sprite"),
    ("portraits", "Portraits", "FACES.VGA", "sprites", "sprite"),
    ("effects", "Effects", "SPRITES.VGA", "sprites", "sprite"),
    ("figures", "Paper dolls", "PAPERDOL.VGA", "sprites", "sprite"),
    # Tiles of 8x8 pixels, up to 32 of a kind.
    ("ground", "Ground", "SHAPES.VGA", "tiles", "tile"),
    ("windows", "Windows and panels", "GUMPS.VGA", "gumps", "gump"),
)
"""Key, title, file, subject and what one picture is called."""
MENU_PALETTE = ("INTROPAL.DAT", 6)
"""Black Gate's palette for the main menu; Serpent Isle's are among the pictures."""
_TREES, _PATH = "Trees at night", "The path to the moongate"
_DESK, _SCREEN = "The desk", "The computer on the desk"
_BEGINS = "The quest begins, Christmas 1991"
_INTRODUCTION = {
    0: (_TREES, 5),
    1: (_TREES, 5),
    2: (_PATH, 5),
    3: (_PATH, 5),
    4: (_PATH, 5),
    5: (_PATH, 5),
    6: ("The map beside the computer", 1),
    7: (_SCREEN, 1),
    8: (_SCREEN, 1),
    9: (_SCREEN, 1),
    10: (_SCREEN, 1),
    11: (_DESK, 1),
    12: ("The Avatar's fist", 1),
    13: ("Ultima VII", 4),
    14: ("Butterfly", 4),
    15: (f"Ultima VII, The Black Gate. {_BEGINS}", 6),
    16: (_BEGINS, 6),
    17: ("Lord British presents", 3),
    18: ("Trees by day", 4),
    19: ("Noise on the screen", 2),
    20: ("A dot", 1),
    21: ("Something is obviously amiss.", 1),
    22: ("It has been a long time since your last visit to Britannia.", 1),
    23: ("The mystical Orb beckons you...", 1),
    24: ("It has opened gateways to Britannia in the past.", 1),
    25: ("Behind your house lies the circle of stones.", 5),
    26: ("Why is a Moongate already there?", 5),
    28: ("You have but one path to the answer...", 5),
    29: ("The title on the computer", 1),
    30: ("The Guardian's mouth", 2),
    31: ("The Guardian's forehead", 2),
    32: ("The Guardian's eyes", 2),
    33: ("The Guardian", 2),
    34: ("The Guardian", 2),
    35: ("The Guardian", 2),
    36: ("Ultima VII, The Black Gate", 6),
}
"""What each picture of Black Gate's introduction is, and its palette."""
_FACE_FILM = 4
"""The part of Serpent Isle's ``INTRO.DAT`` that the Guardian's face is shown over."""
SI_MENU_PALETTE, SI_BACKDROP_PALETTE = 26, 1
SI_BACKDROP = 0
MENU_FONTS = {
    "bg": {9: ("menu", "Main menu", 0), 3: ("guardian", "The Guardian's words", -2)},
    "si": {9: ("menu", "Main menu", 1)},
}
"""The fonts among the menu's pictures: key, title, and how many pixels their characters are
further apart than they are wide."""
_FONT_FRAMES = 91
"""How many frames the smallest font has: up to the letter Z."""


def flavor_target(flavor: Flavor, config: dict) -> Optional[ArchiveTarget]:
    """The folders the flavor's files come from: the game's, and what goes over them."""
    install = install_of(flavor, config)
    if install is None:
        return None
    static = install.resources.get("static")
    patch = None
    if flavor.kind in ("mod", "exult-game"):
        key = flavor.args.get("mod", "")
        mod = next((m for m in list_mods(flavor.game_id, config) if m.key == key), None)
        if mod is not None:
            patch = mod.paths.get("patch")
            static = mod.paths.get("static", static)  # an Exult game's own STATIC
    elif flavor.engine == "exult":
        patch = install.root / "patch"
    if static is None:
        return None
    return ArchiveTarget(flavor.title, static, patch or static)


def layers(target: ArchiveTarget, name: str) -> tuple[list[Path], bool]:
    """The file in the game's folder and in the one over it, and whether that has it."""
    layered = target.patch != target.static
    over = find_archive(target.patch, name) if layered else None
    base = find_archive(target.static, name) if target.static else None
    return [path for path in (base, over) if path], over is not None


def patched_from(flavor: Flavor) -> str:
    """Where what isn't the game's own comes from."""
    return f"From {flavor.title}" if flavor.kind == "mod" else "From the patch folder"


def _window_names(
    target: ArchiveTarget, game: str, exult_flx: Optional[str]
) -> dict[int, str]:
    """The windows by what opens them: ``"desk, nightstand, drawers"``. Exult's data and
    a mod's have the list; without it the windows have no names."""
    assert target.static is not None
    layered = (
        target.patch.is_dir() and target.patch.resolve() != target.static.resolve()
    )
    static = str(target.static)
    try:
        windows = load_u7_container_gumps(target, game, exult_flx=exult_flx).mappings
        _, names, _, _ = load_query_metadata(
            WorldQueryParams(
                static_dir=static,
                base_static=static,
                patch_dir=str(target.patch) if layered else None,
                game=game,
                exult_flx_path=exult_flx,
            )
        )
    except (TitanError, OSError, ValueError):
        return {}
    things: dict[int, list[str]] = {}
    for shape, (window, _source) in windows.items():
        name = names.get(shape) if names else ""
        things.setdefault(window, []).append(name.strip("\0 "))
    return {window: listed_names(names) for window, names in things.items()}


def _open(
    library: ShapeLibrary,
    patched: str,
    ground: bool,
    titles: Optional[Mapping[int, str]] = None,
) -> PictureSet:
    """*titles* names the shapes; without it the library does."""
    # SHAPES.VGA starts with the ground's tiles.
    first = FIRST_OBJ_SHAPE if library.is_shapes and not ground else 0
    end = FIRST_OBJ_SHAPE if ground else len(library.archive.effective.records)
    own = library.archive.selected.records if patched else []
    names = library.frame_names

    def picture(number: int) -> Picture:
        frames = U7Shape.count_frames_from_data(
            library.archive.effective.records[number], is_tile=ground
        )
        mine = number < len(own) and bool(own[number])
        name = library.name(number) if titles is None else titles.get(number, "")
        return Picture(number, name, frames, patched if mine else "")

    def frame_name(number: int, frame: int) -> str:
        found = names.get(number, frame) if names else ""
        return "" if found == library.name(number) else found

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        shape = library.shape(number)
        view = library if given is None else replace(library, palette=given)
        return [
            Frame(
                image,
                None
                if ground
                else (frame.hotspot_x_from_left, frame.hotspot_y_from_top),
                frame_name(number, index),
            )
            for index, (frame, image) in enumerate(
                zip(shape.frames, view.images(shape, number))
            )
        ]

    return PictureSet((picture(n) for n in library.ids if first <= n < end), draw)


def _open_pointers(path: Path, target: ArchiveTarget) -> PictureSet:
    """The one shape whose frames are the mouse pointers."""
    palette, _ = load_palette(target)
    data = path.read_bytes()
    validate_u7_shape_data(data)
    return joined(shape_parts(U7Shape.from_data(data), palette, lambda _n: ""))


def _is_shape(data: bytes) -> bool:
    try:
        validate_u7_shape_data(data)
    except InvalidDataError:
        return False
    return True


def is_font(data: bytes) -> bool:
    """Whether *data* is a shape with a frame for each character."""
    return _is_shape(data) and U7Shape.count_frames_from_data(data) >= _FONT_FRAMES


def _records(paths: Sequence[Path], patched: str) -> dict[int, tuple[bytes, str]]:
    """The entries of an archive, the later of *paths* over the earlier, with the note
    *patched* on those of the second."""
    records = {}
    for path, note in zip(paths, ("", patched)):
        with open_archive(path) as archive:
            for entry in archive.entries:
                records[entry.index] = archive.read(entry.index), note
    return records


def _mended(data: bytes) -> bytes:
    """The game's noise says its one frame starts at 0xC1000008. Only the last byte is wrong,
    which is no part of any place in so small a shape."""
    if len(data) < 8:
        return data
    size, first = struct.unpack_from("<II", data)
    if 8 < size <= len(data) and size <= first and first & 0xFFFFFF == 8:
        return data[:7] + b"\0" + data[8:]
    return data


def _open_introduction(
    paths: Sequence[Path], patched: str, palette_file: Path
) -> PictureSet:
    shapes = {
        number: (_mended(data), note)
        for number, (data, note) in sorted(_records(paths, patched).items())
    }

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        _name, index = _INTRODUCTION.get(number, ("", 0))
        palette = given or U7Palette.from_file(str(palette_file), palette_index=index)
        return shape_frames(U7Shape.from_data(shapes[number][0]), palette)

    return PictureSet(
        (
            Picture(number, _INTRODUCTION.get(number, ("",))[0], count, note)
            for number, (data, note) in shapes.items()
            if (count := U7Shape.count_frames_from_data(data))
        ),
        draw,
    )


def _open_scene_shapes(paths: Sequence[Path]) -> PictureSet:
    shapes: dict[int, tuple[str, bytes]] = {}
    films: dict[int, tuple[str, bytes]] = {}
    for path in paths:
        data = path.read_bytes()
        shapes.update(read_scene_parts(data, SHAPE))
        films.update(read_scene_parts(data, FILM))
    if _FACE_FILM not in films:
        raise InvalidDataError(f"{paths[0]}: film {_FACE_FILM} isn't there")
    colors = read_film(films[_FACE_FILM][1])[0].palette(0)
    palette = ColorTable(list(zip(colors[::3], colors[1::3], colors[2::3])))
    parts = []
    for name, data in shapes.values():

        def draw(given: Optional[ColorTable], data: bytes = data) -> list[Frame]:
            return shape_frames(U7Shape.from_data(data), given or palette)

        title = {"guardian": "The Guardian"}.get(name, name)
        parts.append(Part(title, draw, U7Shape.count_frames_from_data(data)))
    return joined(parts)


def _open_menu(
    paths: Sequence[Path], patched: str, palette_file: Optional[Path]
) -> PictureSet:
    """The shapes, but for the fonts, among the menu's texts, music and palettes; the later of *paths* go over
    the earlier. *palette_file* is Black Gate's; Serpent Isle's are in the archive."""
    records = _records(paths, patched)
    if palette_file:
        palettes = {
            None: U7Palette.from_file(str(palette_file), palette_index=MENU_PALETTE[1])
        }
    else:
        palettes = {
            picture: U7Palette.from_raw_bytes(records[slot][0])
            for picture, slot in (
                (None, SI_MENU_PALETTE),
                (SI_BACKDROP, SI_BACKDROP_PALETTE),
            )
            if slot in records
        }
        if None not in palettes:
            raise InvalidDataError(
                f"{paths[0]}: the menu's palette, {SI_MENU_PALETTE}, isn't there"
            )
    shapes = {
        n: found
        for n, found in records.items()
        if _is_shape(found[0]) and not is_font(found[0])
    }

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        own = palettes.get(number, palettes[None])
        return shape_frames(U7Shape.from_data(shapes[number][0]), given or own)

    return PictureSet(
        (
            Picture(number, "", U7Shape.count_frames_from_data(data), note)
            for number, (data, note) in sorted(shapes.items())
        ),
        draw,
    )


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    target = flavor_target(flavor, config)
    if target is None or target.static is None:
        return []
    game = "bg" if flavor.game_id == "u7bg" else "si"
    exult = flavor_config(flavor, config).get("exult", {}).get("paths", {})
    where = patched_from(flavor)
    found = []
    bundle = exult.get(f"{game}_flx")

    def changed(over: bool) -> str:
        return where.replace("From", "With changes from", 1) if over else ""

    for key, title, name, subject, noun in _SETS:
        paths, over = layers(target, name)
        if not paths:
            continue

        def load(
            key: str = key, path: Path = paths[-1], patched: str = where if over else ""
        ) -> PictureSet:
            titles = _window_names(target, game, bundle) if key == "windows" else None
            library = load_library(target, game, path, exult_flx=bundle)
            return _open(library, patched, key == "ground", titles)

        found.append(
            picture_set(
                key,
                title,
                paths[-1],
                load,
                changed(over),
                palette="slot:0",
                subject=subject,
                noun=noun,
            )
        )
    pointers, over = layers(target, "POINTERS.SHP")
    if pointers:
        found.append(
            picture_set(
                "pointers",
                "Mouse pointers",
                pointers[-1],
                lambda: _open_pointers(pointers[-1], target),
                where if over else "",
                palette="slot:0",
                subject="gumps",
                noun="pointer",
            )
        )
    menu, over = layers(target, "MAINSHP.FLX")
    colors, _ = layers(target, MENU_PALETTE[0]) if game == "bg" else ([], False)
    if menu and (colors or game == "si"):
        found.append(
            picture_set(
                "menu",
                "Main menu",
                menu[-1],
                lambda: _open_menu(menu, where, colors[-1] if colors else None),
                changed(over),
                palette=OWN_PALETTE,
                subject="gumps",
            )
        )
    scenes, over = layers(target, "ENDSHAPE.FLX" if game == "bg" else "INTRO.DAT")
    if scenes and (colors or game == "si"):
        found.append(
            picture_set(
                "introduction",
                "Introduction",
                scenes[-1],
                lambda: (
                    _open_introduction(scenes, where, colors[-1])
                    if game == "bg"
                    else _open_scene_shapes(scenes)
                ),
                changed(over),
                palette=OWN_PALETTE,
                subject="scenes",
            )
        )
    return found
