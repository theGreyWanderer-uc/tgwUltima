"""The pictures of both Ultima Underworld games: the ``.GR`` files in ``DATA``, the
``.TR`` files with the textures of walls and floors, and the full screens, which are plain
pixels: a ``.BYT`` file each, or the entries of ``BYT.ARK`` in the second game.

The two games store them the same way (:mod:`titan.uw2.gr`, :mod:`titan.uw2.terrain`),
under nearly the same names.
"""

from __future__ import annotations

__all__ = [
    "TEXTURE_SETS",
    "ReadPalette",
    "icon_numbers",
    "list_uw_pictures",
    "object_names",
    "texture_names",
]

from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence

from PIL import Image

from titan._archive_list import files, install_of
from titan._meta import OWN_PALETTE, Flavor, PictureSetInfo
from titan._picture_list import Part, joined, more_files, part_name, picture_set
from titan.archives import open_archive
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Frame, Picture, PictureSet
from titan.protocols import Palette
from titan.uw2.gr import UW2GRArchive, UW2GRImage
from titan.uw2.strings import GameStrings, clean_display_name
from titan.uw2.terrain import TRArchive

OBJECT_NAMES = 4
"""The block of ``STRINGS.PAK`` that names objects, by number."""
CHARACTER_NAMES, FIRST_PORTRAIT = 7, 17
"""The block that names whom one talks to. Character *n*'s name is string *n* + 16, and
portrait 0 is character 1's (the door that talks and Jerry the Rat show it)."""

TEXTURE_NAMES, LAST_FLOOR = 10, 510
"""The block that names textures. As a wall, texture *n* is called string *n*; as a
floor, string 510 - *n*."""

_SETS = (
    ("objects", "Objects", "OBJECTS.GR"),
    ("portraits", "Portraits", "CHARHEAD.GR"),
    ("creature-portraits", "Portraits of creatures", "GENHEAD.GR"),
    ("player-portraits", "Portraits of the player", "HEADS.GR"),
    ("ghost-portraits", "Portraits of spirits", "GHED.GR"),
    ("weapons", "Weapons in the hand", "WEAPONS.GR"),
    ("weapons", "Weapons in the hand", "WEAP.GR"),
    ("effects", "Effects", "ANIMO.GR"),
    ("figures", "Figures in the inventory", "BODIES.GR"),
    ("armour-male", "Armour on the male figure", "ARMOR_M.GR"),
    ("armour-female", "Armour on the female figure", "ARMOR_F.GR"),
)
TEXTURE_SETS = (
    ("walls", "Walls and floors", "T64.TR", "wall floor"),  # the second game's only one
    ("walls", "Walls", "W64.TR", "wall"),
    ("floors", "Floors and ceilings", "F32.TR", "floor"),
    ("walls-small", "Walls, small", "W16.TR", "wall"),
    ("floors-small", "Floors and ceilings, small", "F16.TR", "floor"),
    ("doors", "Doors", "DOORS.GR", ""),
    ("furniture", "Pillars, signs and furniture", "TMOBJ.GR", ""),
    ("switches", "Switches", "TMFLAT.GR", ""),
)
_GUMP_SETS = (
    (
        "windows",
        "Windows and panels",
        (
            "PANELS.GR",
            "INV.GR",
            "CONVERSE.GR",
            "SCRLEDGE.GR",
            "3DWIN.GR",
            "CHAINS.GR",
            "DRAGONS.GR",
        ),
        "gump",
    ),
    (
        "buttons",
        "Buttons",
        ("LFTI.GR", "OPTBTNS.GR", "OPTB.GR", "OPBTN.GR", "CHRBTNS.GR", "BUTTONS.GR"),
        "button",
    ),
    (
        "gauges",
        "Compass, flasks and gems",
        ("COMPASS.GR", "FLASKS.GR", "POWER.GR", "EYES.GR", "GEMPT.GR"),
        "gump",
    ),
    ("icons", "Icons", ("SPELLS.GR", "QUESTION.GR", "VIEWS.GR"), "icon"),
    ("pointers", "Mouse pointers", ("CURSORS.GR",), "pointer"),
)
_BUTTON_PALETTES = {"uw1": {"OPBTN.GR": 2, "CHRBTNS.GR": 3}}
"""What the first game shows on a screen of its own has that screen's palette."""

SCREEN_SIZE = (320, 200)
_SCREENS = {
    "MAIN": ("The game's screen", 0),
    "CONV": ("Conversation", 0),
    "BLNKMAP": ("Map", 1),
    "CHARGEN": ("Creating a character", 3),
    "OPSCR": ("Title", 2),
    "PRES1": ("Origin presents", 5),
    "PRES2": ("Blue Sky Productions", 5),
    "PRESD": ("Demo", 5),
    "WIN1": ("Congratulations", 7),
    "WIN2": ("Congratulations, without the words", 7),
}
"""The first game's screens by file: what it is, and its palette."""
_ARK_SCREENS = {
    0: ("Map", 1),
    1: ("Creating a character", 0),
    2: ("Conversation", 0),
    4: ("The game's screen", 0),
    5: ("Title", 0),
    6: ("Origin presents", 5),
    7: ("LookingGlass Technologies", 5),
    8: ("Congratulations", 0),
    9: ("Congratulations, without the words", 0),
}
"""The second game's, by entry of ``BYT.ARK``."""

ReadPalette = Callable[[Path, int], Palette]


def object_names(texts: GameStrings) -> dict[int, str]:
    """What objects are called, by their number."""
    return {
        number: clean_display_name(name, title_case=False)
        for number, name in enumerate(texts.blocks.get(OBJECT_NAMES, ()))
    }


def _names(key: str, strings: Optional[Path]) -> Mapping[int, str]:
    if strings is None or key not in ("objects", "portraits"):
        return {}
    texts = GameStrings.from_file(strings)
    if key == "objects":
        return object_names(texts)
    return dict(enumerate(texts.blocks.get(CHARACTER_NAMES, ())[FIRST_PORTRAIT:]))


def _open(
    key: str,
    path: Path,
    allpals: Optional[Path],
    strings: Optional[Path],
    palette: Palette,
) -> PictureSet:
    archive = UW2GRArchive.from_file(path, allpals)
    images = {
        image.index: image for image in archive.images if image.width * image.height
    }
    names = _names(key, strings)

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        return [Frame(images[number].to_image(given or palette))]  # type: ignore[arg-type]

    return PictureSet((Picture(n, names.get(n, "").strip()) for n in images), draw)


def texture_names(strings: Optional[Path], used_as: str) -> Callable[[int], str]:
    """How the game describes a texture seen as a wall, a floor or either."""
    if strings is None:
        return lambda number: ""
    texts = GameStrings.from_file(strings).blocks.get(TEXTURE_NAMES, ())

    def name(number: int) -> str:
        places = {"wall": number, "floor": LAST_FLOOR - number}
        found = [
            clean_display_name(texts[places[role]], title_case=False).strip()
            for role in used_as.split()
            if 0 <= places[role] < len(texts)
        ]
        return ", ".join(dict.fromkeys(filter(None, found)))

    return name


def _open_textures(
    path: Path, strings: Optional[Path], used_as: str, palette: Palette
) -> PictureSet:
    textures = {
        texture.index: texture for texture in TRArchive.from_file(path).textures
    }
    name = texture_names(strings, used_as)

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        return [Frame(textures[number].to_image((given or palette).to_flat_rgb()))]

    return PictureSet((Picture(number, name(number)) for number in textures), draw)


def _open_gumps(
    paths: Sequence[Path],
    allpals: Optional[Path],
    colors: Path,
    read_palette: ReadPalette,
    indexes: Mapping[str, int],
) -> PictureSet:
    """The images of several files; *indexes* has the palettes of those that aren't drawn
    with the first."""
    parts = []
    for path in paths:
        palette = read_palette(colors, indexes.get(path.name.upper(), 0))
        images = UW2GRArchive.from_file(path, allpals).images
        for image in images:

            def draw(
                given: Optional[ColorTable],
                image: UW2GRImage = image,
                palette: Palette = palette,
            ) -> list[Frame]:
                return [Frame(image.to_image(given or palette))]  # type: ignore[arg-type]

            if image.width * image.height:
                name = part_name(path, image.index, len(images))
                parts.append(Part(name, draw))
    return joined(parts)


def icon_numbers(data: Optional[Path]) -> dict[int, int]:
    """The numbers that the images of ``SPELLS.GR`` have in the set of icons, which begins with
    them and leaves out the empty ones."""
    allpals = next(iter(files(data, "ALLPALS.DAT")), None)
    drawn = [
        image.index
        for path in files(data, "SPELLS.GR")
        for image in UW2GRArchive.from_file(path, allpals).images
        if image.width * image.height
    ]
    return {index: number for number, index in enumerate(drawn)}


def _open_screens(
    paths: Sequence[Path], colors: Path, read_palette: ReadPalette
) -> PictureSet:
    screens: list[tuple[str, str, int, bytes]] = []
    for path in paths:
        if path.suffix.upper() == ".ARK":
            with open_archive(path) as archive:
                for entry in archive.entries:
                    title, index = _ARK_SCREENS.get(entry.index, ("", 0))
                    place = part_name(path, entry.index, archive.slots)
                    screens.append((title, place, index, archive.read(entry.index)))
        else:
            title, index = _SCREENS.get(path.stem.upper(), ("", 0))
            screens.append((title, path.name, index, path.read_bytes()))
    width, height = SCREEN_SIZE
    parts = []
    for title, place, index, data in screens:
        if len(data) < width * height:
            raise InvalidDataError(
                f"{place}: {len(data)} bytes are too few for a screen"
            )
        pixels = data[: width * height]

        def draw(
            given: Optional[ColorTable],
            pixels: bytes = pixels,
            palette: Palette = read_palette(colors, index),
        ) -> list[Frame]:
            image = Image.frombytes("P", SCREEN_SIZE, pixels)
            image.putpalette((given or palette).to_flat_rgb())
            return [Frame(image.convert("RGBA"))]

        parts.append(Part(title or place, draw, note=place if title else ""))
    return joined(parts)


def _gump_sets(
    game: str, data: Path, colors: Path, read_palette: ReadPalette
) -> list[PictureSetInfo]:
    indexes = _BUTTON_PALETTES.get(game, {})
    found = []
    for key, title, names, noun in _GUMP_SETS:
        paths = [path for name in names for path in files(data, name)]
        if not paths:
            continue

        def load(paths: Sequence[Path] = paths) -> PictureSet:
            allpals = next(iter(files(data, "ALLPALS.DAT")), None)
            return _open_gumps(paths, allpals, colors, read_palette, indexes)

        others = any(path.name.upper() in indexes for path in paths)
        found.append(
            picture_set(
                key,
                title,
                paths[0],
                load,
                more_files(len(paths) - 1),
                palette=OWN_PALETTE if others else "index:0",
                subject="gumps",
                noun=noun,
            )
        )
    screens = files(data, "BYT.ARK") or files(data, "*.BYT")
    if screens:
        found.append(
            picture_set(
                "screens",
                "Full screens",
                screens[0],
                lambda: _open_screens(screens, colors, read_palette),
                more_files(len(screens) - 1),
                palette=OWN_PALETTE,
                subject="gumps",
                noun="screen",
            )
        )
    return found


def list_uw_pictures(
    flavor: Flavor, config: dict, read_palette: ReadPalette
) -> list[PictureSetInfo]:
    """What an install of either game has. *read_palette* reads one of ``PALS.DAT``."""
    install = install_of(flavor, config)
    colors = install.resources.get("palette") if install else None
    if install is None or colors is None or not colors.is_file():
        return []
    data = colors.parent
    found = []
    for key, title, name in _SETS:
        for path in files(data, name):

            def load(key: str = key, path: Path = path) -> PictureSet:
                allpals, strings = (
                    next(iter(files(data, other)), None)
                    for other in ("ALLPALS.DAT", "STRINGS.PAK")
                )
                return _open(key, path, allpals, strings, read_palette(colors, 0))

            found.append(picture_set(key, title, path, load, palette="index:0"))
    for key, title, name, used_as in TEXTURE_SETS:
        for path in files(data, name):

            def load_textures(
                key: str = key, path: Path = path, used_as: str = used_as
            ) -> PictureSet:
                allpals, strings = (
                    next(iter(files(data, other)), None)
                    for other in ("ALLPALS.DAT", "STRINGS.PAK")
                )
                palette = read_palette(colors, 0)
                if used_as:
                    return _open_textures(path, strings, used_as, palette)
                return _open(key, path, allpals, None, palette)

            found.append(
                picture_set(
                    key, title, path, load_textures, palette="index:0", subject="tiles"
                )
            )
    return found + _gump_sets(flavor.game_id, data, colors, read_palette)
