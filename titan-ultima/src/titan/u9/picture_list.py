"""The flat pictures an Ultima IX flavor has (``titan._meta.list_pictures`` provider).

The game's things are 3D models. One archive holds the textures of all of them and every
other flat picture, kept apart by number: the ground's below 512, the ones on the screen
below 1024, then the models'. The pictures of things one carries lie among the last, and
``TYPENAME.FLX`` says which they are. So do three of the spells' (:mod:`titan.u9.spells`).
"""

from __future__ import annotations

__all__ = ["FONTS", "Textures", "list_pictures", "stored_textures"]

import math
import struct
from pathlib import Path
from typing import Callable, Iterable, Iterator, Mapping, Optional

from PIL import Image

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PictureSetInfo
from titan._palettes import palette_file
from titan._picture_list import listed_names, picture_set
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Frame, Picture, PictureSet
from titan.u9.flx_archive import U9FlxArchive, U9FlxFile
from titan.u9.map_list import region_name
from titan.u9.model import U9ModelError, material_texture_ids
from titan.u9.model_naming import names_for_model
from titan.u9.palette import U9Palette
from titan.u9.sdinfo import U9SdInfo
from titan.u9.spells import PICTURES as SPELLS
from titan.u9.spells import read_spells
from titan.u9.text import U9TextArchive
from titan.u9.texture import decode_frame, parse_texture_set
from titan.u9.typename import DEFAULT_OBJECT_ICON_ID, U9TypeNames
from titan.u9.types_dat import U9TypesDat

FIRST_ICON, FIRST_MODEL_TEXTURE = 512, 1024
"""Where the pictures on the screen start, and the models' textures."""
_TEXTURES = (
    ("bitmap16.flx", "sdInfo16.flx"),
    ("bitmapC.flx", "sdInfoC.flx"),
    ("bitmapsh.flx", "sdInfo.flx"),
)
"""The same pictures three times, best first: 16-bit, compressed, 256 colours. Beside each
is the file that says how its pictures are stored, where two of them say it wrong."""

FONTS = {
    544: "Orange",
    611: "White",
    514: "Engraved, small",
    515: "Engraved, large",
    546: "Small capitals, pink",
    547: "Small capitals, red",
    548: "Small capitals, yellow",
    555: "Small capitals, orange",
    556: "Small capitals, blue",
    558: "Small capitals, green",
    559: "Small capitals, violet",
    604: "Blackletter, red",
    605: "Blackletter, black",
    606: "Handwriting",
    607: "Illuminated capitals",
    608: "Illuminated capitals, the rest",
    609: "Runes",
    610: "Gargish and moon phases",
}
"""The pictures on the screen that are fonts, and what each looks like."""

Names = Mapping[int, str]


class Textures:
    """An archive of textures, read one at a time: the best one has 320 MB."""

    def __init__(self, path: Path, info: Optional[Path], colors: Optional[Path]):
        self._file = U9FlxFile(path)
        self._palette = U9Palette.from_file(colors) if colors else None
        self._formats = (
            {r.index: r.format_selector for r in U9SdInfo.from_file(info).records()}
            if info
            else {}
        )
        # An entry's header has its number of frames at 8.
        self._frames = {
            number: struct.unpack_from("<I", head, 8)[0] if len(head) >= 12 else 1
            for number, head in self._file.heads(12).items()
        }

    @property
    def slots(self) -> int:
        return self._file.num_entries

    def __iter__(self) -> Iterator[int]:
        return iter(self._frames)

    def pictures(
        self, numbers: Iterable[int], names: Names = {}, notes: Names = {}
    ) -> list[Picture]:
        return [
            Picture(n, names.get(n, ""), self._frames[n], notes.get(n, ""))
            for n in sorted(numbers)
            if self._frames.get(n)
        ]

    def draw(self, number: int, _palette: Optional[ColorTable] = None) -> list[Frame]:
        return texture_frames(
            self._file.read_entry(number), self._palette, self._formats.get(number)
        )


def stored_textures(static: Optional[Path]) -> tuple[Optional[Path], Optional[Path]]:
    """The best archive of textures in the folder *static*, and what goes with it."""
    for name, info in _TEXTURES:
        path = next(iter(files(static, name)), None)
        if path is not None:
            return path, next(iter(files(static, info)), None)
    return None, None


def texture_frames(
    data: bytes, palette: Optional[U9Palette], selector: Optional[int] = None
) -> list[Frame]:
    """The frames of a texture as it's stored in an archive. *selector* is its format as the
    archive's ``sdInfo`` has it."""
    frames = []
    for info in parse_texture_set(data).frames:
        frame = decode_frame(data, info.index, palette, selector=selector)
        size = (frame.width, frame.height)
        image = Image.frombytes("RGBA", size, frame.pixels_rgba)
        anchor = (info.anchor_x, info.anchor_y)
        # Only what the game puts on the screen has one.
        frames.append(Frame(image, anchor if any(anchor) else None))
    return frames


def _item_names(typenames: Optional[Path]) -> dict[int, str]:
    """The pictures of things one carries, each with the things it stands for."""
    if typenames is None:
        return {}
    things: dict[int, list[str]] = {}
    for entry in U9TypeNames.from_file(typenames):
        icon = entry.object_icon_id
        if icon >= FIRST_ICON and icon != DEFAULT_OBJECT_ICON_ID:
            things.setdefault(icon, []).append(entry.name or "")
    return {icon: listed_names(names) for icon, names in things.items()}


def _spell_names(texts: Optional[Path]) -> dict[int, str]:
    """The pictures of the spells and rituals in the spellbook. Two spells have the same one."""
    if texts is None:
        return {}
    entries = U9TextArchive.from_file(texts).entries()
    try:
        spells = read_spells({entry.index: entry.text for entry in entries})
    except InvalidDataError:
        return {}
    things: dict[int, list[str]] = {}
    for spell in spells:
        if spell.number in SPELLS:
            things.setdefault(SPELLS[spell.number], []).append(spell.name)
    return {picture: listed_names(names) for picture, names in things.items()}


def _model_names(
    models: Path, types: Optional[Path], typenames: Optional[Path]
) -> dict[int, str]:
    """The textures 3D models use, named after what looks like those models."""
    archive = U9FlxArchive.from_file(models)
    named = (
        (U9TypesDat.from_file(types), U9TypeNames.from_file(typenames))
        if types and typenames
        else None
    )
    things: dict[int, list[str]] = {}
    for model in archive.used_entry_indices():
        try:
            textures = material_texture_ids(archive.read_entry(model))
        except U9ModelError:
            continue
        names = names_for_model(model, *named) if named else []
        for texture in textures:
            things.setdefault(texture, []).extend(names)
    return {texture: listed_names(names) for texture, names in things.items()}


def _open_map(path: Path, info: Optional[Path], colors: Optional[Path]) -> PictureSet:
    """A region's ground as one picture cut into tiles: number *x* + *y* times the tiles in
    a row. They are stored with the bottom row first."""
    textures = Textures(path, info, colors)
    columns = math.isqrt(textures.slots)

    def draw(number: int, palette: Optional[ColorTable]) -> list[Frame]:
        return [
            Frame(frame.image.transpose(Image.Transpose.FLIP_TOP_BOTTOM))
            for frame in textures.draw(number, palette)
        ]

    names = {n: f"{n % columns}, {n // columns}" for n in textures}
    return PictureSet(textures.pictures(names, names), draw)


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None

    def find(name: str) -> Optional[Path]:
        return next(iter(files(static, name)), None)

    colors = palette_file(flavor, config)
    models, typenames, types = map(find, ("sappear.flx", "TYPENAME.FLX", "TYPES.DAT"))
    path, info = stored_textures(static)
    found: list[PictureSetInfo] = []

    def add(
        key: str,
        title: str,
        load: Callable[[Textures], list[Picture]],
        *notes: str,
        subject: str = "sprites",
    ) -> None:
        assert path is not None

        def open_set() -> PictureSet:
            textures = Textures(path, info, colors)
            return PictureSet(load(textures), textures.draw)

        found.append(picture_set(key, title, path, open_set, *notes, subject=subject))

    if path is not None:
        if typenames is not None:

            def items(textures: Textures) -> list[Picture]:
                names = _item_names(typenames)
                return textures.pictures(names, names)

            add("items", "Things in the inventory", items)

        def ground(textures: Textures) -> list[Picture]:
            return textures.pictures(n for n in textures if n < FIRST_ICON)

        spells = set(SPELLS.values())

        def objects(textures: Textures) -> list[Picture]:
            used = _model_names(models, types, typenames) if models else {}
            items = _item_names(typenames)
            numbers = {
                n
                for n in textures
                if n >= FIRST_MODEL_TEXTURE
                and (n in used or n not in items and n not in spells)
            }
            notes = {n: "No model uses it" for n in numbers if n not in used}
            return textures.pictures(numbers, used, notes if models else {})

        add("ground", "Ground", ground, subject="tiles")
        add("objects", "Textures of 3D models", objects, subject="tiles")
    maps = {
        int(path.suffix[1:]): path
        for path in files(static, "texture16.*")
        if path.suffix[1:].isdecimal()
    }
    for region, panels in sorted(maps.items()):

        def open_map(panels: Path = panels) -> PictureSet:
            return _open_map(panels, None, colors)

        name, _ = region_name(region)
        found.append(
            picture_set(
                f"map-{region}",
                f"Ground of {name} as one picture",
                panels,
                open_map,
                "Cut into tiles, numbered by their place",
                subject="tiles",
                noun="tile",
            )
        )
    if path is not None:

        def windows(textures: Textures) -> list[Picture]:
            numbers = {
                n
                for n in textures
                if n in spells
                or FIRST_ICON <= n < FIRST_MODEL_TEXTURE
                and n not in FONTS
            }
            return textures.pictures(numbers, _spell_names(find("misctext.flx")))

        title = "Windows, buttons, spells and maps"
        add("windows", title, windows, subject="gumps")
    return found
