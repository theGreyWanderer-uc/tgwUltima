"""The pictures an Ultima Online client has (``titan._meta.list_pictures`` provider):
the art of its items and of its land, the land's textures, the shapes of its lights, and
its gumps. They carry their own colours, so no palette applies."""

from __future__ import annotations

__all__ = ["house_names", "list_pictures"]

from pathlib import Path
from typing import Optional

from PIL import Image

from titan._archive_list import files, install_of
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import listed_names, picture_set
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Frame, Picture, PictureSet
from titan.uo.gump import UOGumpSource
from titan.uo.indexed import UOIndexedFile
from titan.uo.light import UOLightDecoder
from titan.uo.multi import UOMultiComponent, UOMultis
from titan.uo.render import UOArtSource, UOTexmapSource, color16_image
from titan.uo.server_profile import builtin_house_entries
from titan.uo.spells import FIRST_PICTURE
from titan.uo.spells import NAMES as SPELLS
from titan.uo.tiledata import UOTileData

WEARABLE = 0x00400000
"""The flag of an item one can put on; its ``anim_id`` says how it looks when worn."""
MALE, FEMALE, _END = 50000, 60000, 0x10000
_SHIPS = (
    "Small ship",
    "Small dragon ship",
    "Medium ship",
    "Medium dragon ship",
    "Large ship",
    "Large dragon ship",
)
_HEADINGS = ("north", "east", "south", "west")
"""The first multis are ships: each kind four times, once for every way it can sail."""
_HOUSE_NAMES = {
    0x0064: "Stone and plaster house",
    0x0066: "Field stone house",
    0x0068: "Small brick house",
    0x006A: "Wooden house",
    0x006C: "Wood and plaster house",
    0x006E: "Thatched-roof cottage",
    0x0074: "Brick house",
    0x0076: "Two-story wood and plaster house",
    0x0078: "Two-story stone and plaster house",
    0x007A: "Tower",
    0x007C: "Small stone keep",
    0x007E: "Castle",
    0x008C: "Large house with patio",
    0x0096: "Marble house with patio",
    0x0098: "Small stone tower",
    0x009A: "Two-story log cabin",
    0x009C: "Sandstone house with patio",
    0x009E: "Two-story villa",
    0x00A0: "Small stone workshop",
    0x00A2: "Small marble workshop",
    0x147C: "3-story customizable keep",
    0x147D: "3-story customizable castle",
    0x147E: "The Trinsic Keep",
    0x147F: "The Gothic Rose Castle",
    0x1480: "The Elsa Castle",
    0x1481: "The Spires",
    0x1482: "The Castle of Oceania",
    0x1483: "The Feudal Castle",
    0x1484: "The Robin's Nest",
    0x1485: "The Traditional Keep",
    0x1486: "The Villa Crowley",
    0x1487: "The Darkthorn Keep",
    0x1488: "The Sandalwood Keep",
    0x1489: "The Casa Moga",
    0x148A: "The Robin's Roost Castle",
    0x148B: "The Camelot Castle",
    0x148C: "The Lacrimae in Caelo Castle",
    0x148D: "The Okinawa Castle",
    0x148E: "The Sandstone Castle",
    0x148F: "The Grimswind Sisters Castle",
}
"""What the client's messages call the houses one can place. Those take seconds to unpack."""
_HALF_TILE, _PER_HEIGHT = 22, 4
"""Half of a tile as it's drawn, across and down, and how far up a step of height goes."""
_GUMPS = (
    ("windows", "Windows and buttons", 0, MALE),
    ("clothes-male", "Worn on the male figure", MALE, FEMALE),
    ("clothes-female", "Worn on the female figure", FEMALE, _END),
)
"""Key, title and range of numbers. A worn item's picture is its ``anim_id`` further than
the start of the figure's range."""


def _open(client: Path, tiledata: Optional[Path]) -> PictureSet:
    art = UOArtSource.from_client(client)
    names = (
        {tile.tile_id: tile.singular for tile in UOTileData.from_file(tiledata).statics}
        if tiledata
        else {}
    )

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        pixels = art.static(number)
        if pixels is None:
            raise InvalidDataError(f"item {number} has no readable art")
        height, width = pixels.shape
        # The bottom middle of the art stands on the bottom corner of the item's tile.
        return [Frame(color16_image(pixels), (width // 2, height - 1))]

    return PictureSet(
        (Picture(number, names.get(number, "")) for number in art.static_ids()),
        draw,
    )


def _open_land(client: Path, tiledata: Optional[Path]) -> PictureSet:
    art = UOArtSource.from_client(client)
    land = UOTileData.from_file(tiledata).land if tiledata else []
    names = {tile.tile_id: tile.name.strip() for tile in land}

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        pixels = art.land(number)
        if pixels is None:
            raise InvalidDataError(f"land tile {number} has no readable art")
        return [Frame(color16_image(pixels))]

    return PictureSet((Picture(n, names.get(n, "")) for n in art.land_ids()), draw)


def _open_textures(mul: Path, index: Path, tiledata: Optional[Path]) -> PictureSet:
    """What sloping land is drawn with, named after the land that uses it."""
    textures = UOTexmapSource(mul, index)
    used_by = UOTileData.from_file(tiledata).land_by_texture if tiledata else {}

    def name(number: int) -> str:
        names = (
            [tile.name.strip() for tile in used_by.get(number, ())] if number else []
        )
        return ", ".join(dict.fromkeys(filter(None, names)))

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        pixels = textures.get(number)
        if pixels is None:
            raise InvalidDataError(f"texture {number} is damaged")
        return [Frame(color16_image(pixels))]

    return PictureSet((Picture(n, name(n)) for n in textures.ids()), draw)


def _open_lights(mul: Path, index: Path) -> PictureSet:
    entries = UOIndexedFile.from_mul_idx(mul, index).entries

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        image = UOLightDecoder.decode(entries[number])
        if image is None:
            raise InvalidDataError(f"light {number} is damaged")
        return [Frame(image)]

    return PictureSet((Picture(number) for number in entries), draw)


def _open_gumps(
    path: Path, index: Optional[Path], tiledata: Optional[Path], first: int, end: int
) -> PictureSet:
    gumps = UOGumpSource.from_mul(path, index) if index else UOGumpSource.from_uop(path)
    named = {FIRST_PICTURE + n: [name] for n, name in enumerate(SPELLS)}
    worn: dict[int, list[str]] = {} if first else named
    if first and tiledata:
        for item in UOTileData.from_file(tiledata).statics:
            if item.flags & WEARABLE and item.anim_id:
                worn.setdefault(first + item.anim_id, []).append(item.singular)

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        pixels = gumps.get(number)
        if pixels is None:
            raise InvalidDataError(f"gump {number} is damaged")
        return [Frame(color16_image(pixels))]

    return PictureSet(
        (
            Picture(number, listed_names(worn.get(number, ())))
            for number in gumps.numbers
            if first <= number < end
        ),
        draw,
    )


def house_names(multis: UOMultis, tiledata: UOTileData) -> dict[int, str]:
    """What houses and ships are called."""
    plots = {
        house.multi_id: house.type_name
        for house in builtin_house_entries(multis, tiledata)
        if house.multi_id not in _HOUSE_NAMES
    }
    ships = {
        kind * len(_HEADINGS) + way: f"{name}, facing {heading}"
        for kind, name in enumerate(_SHIPS)
        for way, heading in enumerate(_HEADINGS)
    }
    named = {**ships, **_HOUSE_NAMES, **plots}
    return {number: named[number] for number in multis.multis if number in named}


def _open_houses(client: Path, tiledata: Path) -> PictureSet:
    """Houses and ships, put together from the art of their pieces."""
    art = UOArtSource.from_client(client)
    items = UOTileData.from_file(tiledata)
    multis = UOMultis.from_client(client)

    def behind(part: UOMultiComponent) -> tuple[int, int, int, bool, int]:
        """Pieces are drawn from the back corner on, and from the ground up; of two at one
        height, what is flat first."""
        flat = (
            part.item_id >= len(items.statics) or not items.statics[part.item_id].height
        )
        return part.x + part.y, part.x, part.z, not flat, part.item_id

    def draw(number: int, _palette: Optional[ColorTable]) -> list[Frame]:
        pieces = []
        for part in sorted(multis.multis[number].visible_components, key=behind):
            pixels = art.static(part.item_id)
            if pixels is not None:
                height, width = pixels.shape
                x = (part.x - part.y) * _HALF_TILE - width // 2
                y = (part.x + part.y + 2) * _HALF_TILE - part.z * _PER_HEIGHT - height
                pieces.append((x, y, color16_image(pixels)))
        if not pieces:
            raise InvalidDataError(f"no piece of house {number} has any art")
        left, top = (min(piece[side] for piece in pieces) for side in (0, 1))
        size = (
            max(x + image.width for x, _, image in pieces) - left,
            max(y + image.height for _, y, image in pieces) - top,
        )
        whole = Image.new("RGBA", size)
        for x, y, image in pieces:
            whole.alpha_composite(image, (x - left, y - top))
        return [Frame(whole, (-left, 2 * _HALF_TILE - top))]

    names = house_names(multis, items)
    return PictureSet(
        (Picture(number, names.get(number, "")) for number in sorted(multis.multis)),
        draw,
    )


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    paths = files(root, "artLegacyMUL.uop") or files(root, "art.mul")
    tiledata = next(iter(files(root, "tiledata.mul")), None)
    found = [
        picture_set("objects", "Items", path, lambda: _open(root, tiledata))
        for path in paths
    ]
    if paths and tiledata:
        found += [
            picture_set(
                "houses",
                "Houses and ships",
                path,
                lambda: _open_houses(root, tiledata),
                noun="house",
            )
            for path in files(root, "MultiCollection.uop") or files(root, "multi.mul")
        ]
    found += [
        picture_set(
            "ground",
            "Ground",
            path,
            lambda: _open_land(root, tiledata),
            subject="tiles",
            noun="tile",
        )
        for path in paths
    ]
    for path, index in zip(files(root, "texmaps.mul"), files(root, "texidx.mul")):

        def textures(path: Path = path, index: Path = index) -> PictureSet:
            return _open_textures(path, index, tiledata)

        title = "Ground on slopes"
        found.append(picture_set("slopes", title, path, textures, subject="tiles"))
    for path, index in zip(files(root, "light.mul"), files(root, "lightidx.mul")):

        def lights(path: Path = path, index: Path = index) -> PictureSet:
            return _open_lights(path, index)

        found.append(
            picture_set(
                "lights",
                "Shapes of light",
                path,
                lights,
                subject="tiles",
                noun="light",
            )
        )
    archives: list[tuple[Path, Optional[Path]]] = [
        (path, None) for path in files(root, "gumpartLegacyMUL.uop")
    ]
    if not archives:
        archives += zip(files(root, "gumpart.mul"), files(root, "gumpidx.mul"))
    for path, index in archives:
        for key, title, first, end in _GUMPS:

            def gumps(
                path: Path = path,
                index: Optional[Path] = index,
                first: int = first,
                end: int = end,
            ) -> PictureSet:
                return _open_gumps(path, index, tiledata, first, end)

            found.append(picture_set(key, title, path, gumps, subject="gumps"))
    return found
