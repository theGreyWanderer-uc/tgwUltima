"""Ultima Underworld I's levels and their maps, from a made-up install: a room of two by two
tiles, with stairs, a grating, a force field and a table."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from typer.testing import CliRunner

from tests.test_archives import _uw1_ark
from tests.test_pictures import _gr, _tr
from titan import _meta
from titan.cli import app
from titan.errors import InstallNotFoundError, InvalidDataError
from titan.uw1.levels import (
    FIRST_FLOOR,
    LEVEL_SIZE,
    TEXTURES_SIZE,
    UW1Levels,
    parse_uw1_level,
    parse_uw1_textures,
)
from titan.uw2.instances import (
    BRIDGE_ITEM,
    CHAIR_ITEM,
    FORCE_FIELD_ITEM,
    REMOVABLE_WALL_ITEM,
    TABLE_ITEM,
    THIN_WALL_ITEM,
    object_material,
    object_material_for,
    terrain_texture_id,
)
from titan.uw2.level import NO_TEXTURE, mapped_texture
from titan.uw2.map_render import (
    draw_textured_parallelogram,
    make_wall_pictures,
    wall_picture_line,
)

WALL, STAIRS, GRATING = 0, 1, 2  # places in the level's list of walls
FLOOR, CEILING = 3, 9  # and in its list of floors
ROOM = [(10, 10), (11, 10), (10, 11), (11, 11)]


def _object(
    item: int, *, x: int = 4, y: int = 4, heading: int = 0, owner: int = 0,
    flags: int = 0, then: int = 0, hidden: bool = False,
) -> bytes:  # fmt: skip
    return struct.pack(
        "<4H", item | flags << 9 | hidden << 14, 16 | heading << 7 | y << 10 | x << 13,
        40 | then << 6, owner,
    )  # fmt: skip


def _block() -> bytes:
    block = bytearray(LEVEL_SIZE)
    for x, y in ROOM:
        first = 256 if (x, y) == (10, 11) else 0
        # open, its floor at the second step
        words = (1 | 2 << 4 | FLOOR << 10, WALL | first << 6)
        struct.pack_into("<2H", block, (y * 64 + x) * 4, *words)
    objects = [
        _object(THIN_WALL_ITEM, y=7, owner=STAIRS, then=257),
        _object(REMOVABLE_WALL_ITEM, x=0, heading=6, owner=GRATING, then=258),
        _object(FORCE_FIELD_ITEM, owner=STAIRS, then=259),
        _object(THIN_WALL_ITEM, y=7, owner=GRATING, hidden=True, then=260),
        _object(TABLE_ITEM),
    ]
    block[0x5B00 : 0x5B00 + 40] = b"".join(objects)
    struct.pack_into("<H", block, 0x7C06, 0x7577)
    return bytes(block)


def _textures() -> bytes:
    """Three walls from the end of ``W64.TR`` on, and the floors in turn."""
    walls = [5, 4, 3] + [0] * 45
    return struct.pack("<58H", *walls, *range(10)) + bytes(range(6))


@pytest.fixture
def install(tmp_path: Path) -> Path:
    data = tmp_path / "game" / "DATA"
    data.mkdir(parents=True)
    levels = {n: _block() for n in range(9)}
    textures = {n + 18: _textures() for n in range(9)}
    (data / "LEV.ARK").write_bytes(_uw1_ark({**levels, **textures, 44: b""}))
    colors = bytearray(256 * 3 * 8)
    for n in range(1, 40):
        colors[n * 3 : n * 3 + 3] = bytes((n, 63 - n, n * 5 % 64))
    (data / "PALS.DAT").write_bytes(colors)
    (data / "W64.TR").write_bytes(_tr(64, *range(1, 7)))
    (data / "F32.TR").write_bytes(_tr(32, *range(11, 21)))
    (data / "COMOBJ.DAT").write_bytes(bytes(2 + 512 * 11))
    (data / "OBJECTS.DAT").write_bytes(bytes(3554))
    for name in ("DOORS", "TMOBJ", "TMFLAT", "OBJECTS", "ANIMO"):
        (data / f"{name}.GR").write_bytes(_gr(30))
    return data.parent


def _color(install: Path, number: int) -> tuple[int, int, int]:
    """The one colour of the made-up texture that has this palette number."""
    return UW1Levels(install)._palette().colors[number]


# -- the level --------------------------------------------------------------------------------


def test_a_levels_textures_are_a_list_of_walls_and_one_of_floors() -> None:
    textures = parse_uw1_textures(_textures())
    assert textures["entries"][:3] == [5, 4, 3] and len(textures["entries"]) == 48
    assert textures["floor_entries"] == [FIRST_FLOOR + n for n in range(10)]
    assert textures["ceiling_texture_runtime"] == FIRST_FLOOR + CEILING
    assert textures["door_raw"] == [0, 1, 2, 3, 4, 5]
    with pytest.raises(InvalidDataError, match="122 bytes, not 121"):
        parse_uw1_textures(_textures()[: TEXTURES_SIZE - 1])


def test_a_number_past_the_list_has_no_texture() -> None:
    textures = parse_uw1_textures(_textures())
    assert mapped_texture(textures, STAIRS) == 4
    assert mapped_texture(textures, FLOOR, floor=True) == FIRST_FLOOR + FLOOR
    assert mapped_texture(textures, 48) == NO_TEXTURE
    assert mapped_texture(textures, 10, floor=True) == NO_TEXTURE
    # the second game has one list for both
    assert mapped_texture({"entries": [7, 8]}, 1, floor=True) == 8


def test_a_level_is_read_with_its_own_floors_and_ceiling(install: Path) -> None:
    [level] = UW1Levels(install).load_levels([3])
    assert (level["game"], level["slot_index"]) == ("uw1", 3)
    assert (level["level_name"], level["world_name"]) == (
        "Level 3",
        "The Stygian Abyss",
    )
    tiles = {(t["x"], t["y"]): t for t in level["tiles"]}
    assert len(tiles) == 4096
    assert {at for at, t in tiles.items() if t["type_name"] == "open"} == set(ROOM)
    tile = tiles[10, 10]
    assert tile["texture_wall"] == 5 and tile["texture_floor"] == FIRST_FLOOR + FLOOR
    assert tile["texture_ceiling_runtime"] == FIRST_FLOOR + CEILING
    [last] = UW1Levels(install).load_levels([9])
    assert last["world_name"] == "The Ethereal Void"


def test_the_animations_of_a_level_are_in_a_block_of_their_own() -> None:
    row = struct.pack("<3H", 300 << 6, 0xFFFF, 0) + bytes((5, 6))
    animations = row.ljust(64 * 6, b"\0")
    with_them = parse_uw1_level(1, _block(), _textures(), animations)
    without = parse_uw1_level(1, _block(), _textures())
    assert with_them["animation_overlays"] != without["animation_overlays"]


def test_a_level_that_is_cut_off_says_so(install: Path) -> None:
    with pytest.raises(InvalidDataError, match="level 2 takes 100 bytes"):
        parse_uw1_level(2, bytes(100), _textures())
    path = install / "DATA" / "LEV.ARK"
    path.write_bytes(_uw1_ark({0: _block(), 9: b""}))
    with pytest.raises(InvalidDataError, match="10 blocks"):
        UW1Levels(install).load_levels([1])


def test_a_folder_without_the_game_says_so(install: Path, tmp_path: Path) -> None:
    with pytest.raises(InstallNotFoundError, match="Ultima Underworld I isn't in"):
        UW1Levels(tmp_path)
    with pytest.raises(ValueError, match="1 to 9, not 10"):
        UW1Levels(install).load_levels([10])
    assert UW1Levels(install / "DATA").data == UW1Levels(install).data


def test_the_textures_of_floors_come_after_those_of_walls(install: Path) -> None:
    images = UW1Levels(install).load_terrain_images()
    floors = range(FIRST_FLOOR, FIRST_FLOOR + 10)
    assert sorted(images) == [*range(6), *floors]
    assert images[5].size == (64, 64) and images[FIRST_FLOOR].size == (32, 32)
    assert images[5].getpixel((0, 0))[:3] == _color(install, 6)
    assert images[FIRST_FLOOR + 9].getpixel((0, 0))[:3] == _color(install, 20)


# -- what differs from the second game --------------------------------------------------------


def test_furniture_of_the_first_game_has_only_colours() -> None:
    for item in (TABLE_ITEM, CHAIR_ITEM):
        assert object_material(item, game="uw1") is None
        assert object_material(item) is not None


def test_a_bridge_can_look_like_one_of_the_levels_floors() -> None:
    level = parse_uw1_level(1, _block(), _textures())
    bridge = object_material(BRIDGE_ITEM, flags=2 + FLOOR, game="uw1")
    assert bridge is not None and terrain_texture_id(bridge, level) == (
        FIRST_FLOOR + FLOOR
    )


@pytest.mark.parametrize(
    "item", [FORCE_FIELD_ITEM, THIN_WALL_ITEM, REMOVABLE_WALL_ITEM]
)
@pytest.mark.parametrize("game", ["uw1", "uw2"])
def test_a_picture_on_a_wall_shows_one_of_the_levels_walls(
    item: int, game: str
) -> None:
    level = parse_uw1_level(1, _block(), _textures())
    shown = object_material_for({"item_id": item, "owner": STAIRS}, None, game)
    assert shown is not None and terrain_texture_id(shown, level) == 4


# -- the cutaway ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("heading", "x", "y", "expected"),
    [
        (0, 4, 7, ("front", (10, 12.0), (11, 12.0))),
        (4, 4, 0, ("back", (10, 11.0), (11, 11.0))),
        (2, 7, 4, ("right", (11.0, 11), (11.0, 12))),
        (6, 0, 4, ("left", (10.0, 11), (10.0, 12))),
        (0, 4, 4, ("front", (10, 11.5), (11, 11.5))),  # in the middle of its tile
    ],
)
def test_a_wall_picture_stands_where_its_place_and_heading_say(
    heading: int, x: int, y: int, expected: tuple
) -> None:
    tile = {"x": 10, "y": 11, "type_name": "open"}
    obj = {"heading": heading, "in_tile_x": x, "in_tile_y": y}
    assert wall_picture_line(tile, obj) == expected


def test_a_wall_picture_can_be_on_a_slanted_wall() -> None:
    tile = {"x": 10, "y": 11, "type_name": "diagonal_se"}
    line = wall_picture_line(tile, {"heading": 3, "in_tile_x": 4, "in_tile_y": 4})
    assert line == ("diagonal", (10, 11), (11, 12))


class _Args:
    tile_size = 64
    lift_pixels = 4.0
    floor_height_per_lift = 8.0
    wall_height_scale = 1.0
    max_wall_height = 24.0
    orientation = "display"
    no_obstruction_clip = False


def test_stairs_and_gratings_are_drawn_but_not_force_fields() -> None:
    level = parse_uw1_level(1, _block(), _textures())
    tiles = {(t["x"], t["y"]): t for t in level["tiles"]}
    objects = {o["slot"]: o for o in level["objects"]}
    found = make_wall_pictures(tiles[10, 11], level, objects, tiles, 0, 64, _Args())
    assert [p.texture_id for p in found] == [4, 3]
    for picture in found:
        top, _, base, _ = picture.quad
        assert (base[0] - top[0], base[1] - top[1]) == (24, 24)
    assert not make_wall_pictures(tiles[11, 11], level, objects, tiles, 0, 64, _Args())


def test_a_panel_is_drawn_within_its_own_edges() -> None:
    canvas = Image.new("RGBA", (40, 40), (9, 9, 9, 255))
    texture = Image.new("RGBA", (2, 1), (200, 0, 0, 255))
    texture.putpixel((1, 0), (0, 200, 0, 128))
    draw_textured_parallelogram(
        canvas, texture, ((10, 10), (30, 10), (14, 20), (34, 20))
    )
    pixels = np.asarray(canvas)
    assert pixels[12, 13].tolist() == [200, 0, 0, 255]
    assert pixels[12, 28].tolist() == [4, 104, 4, 255]  # half of what was there
    assert pixels[19, 12].tolist() == [9, 9, 9, 255]  # left of the slanted edge
    assert (pixels[21:] == [9, 9, 9, 255]).all() and (pixels[:10, :, 0] == 9).all()
    # one that is partly, or wholly, off the picture
    draw_textured_parallelogram(canvas, texture, ((-10, -5), (5, -5), (-10, 5), (5, 5)))
    assert np.asarray(canvas)[0, 1].tolist()[3] == 255
    draw_textured_parallelogram(
        canvas, texture, ((50, 50), (60, 50), (50, 60), (60, 60))
    )


# -- the commands -----------------------------------------------------------------------------


def _run(install: Path, command: str, output: Path, *options: str):
    argv = ["uw1", command, "--game-dir", str(install), "-o", str(output), *options]
    return CliRunner().invoke(app, argv)


def test_map_render_draws_the_floor_the_walls_and_the_stairs(
    install: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    options = ("--level", "1", "--level", "9", "--resolution", "full", "--no-objects")
    result = _run(install, "map-render", out, *options)
    assert result.exit_code == 0, result.output
    assert sorted(path.name[:9] for path in out.iterdir()) == ["level_001", "level_009"]
    picture = Image.open(next(out.glob("level_001*"))).convert("RGB")
    counts = {color: n for n, color in picture.getcolors(1 << 20) or []}
    assert counts[_color(install, 11 + FLOOR)] > 4000
    # the stairs hang on the room's far wall, which is darker than their texture
    shades = {
        tuple(whole(part * shade) for part in _color(install, 5))
        for shade in (0.68, 0.74, 0.86, 0.94)
        for whole in (int, round)  # older Pillow cuts off, newer rounds
    }
    assert any(counts.get(shade, 0) > 500 for shade in shades), counts
    plain = tmp_path / "plain"
    assert (
        _run(install, "map-render", plain, *options, "--no-flat-objects").exit_code == 0
    )
    without = Image.open(next(plain.glob("level_001*"))).convert("RGB")
    colors = {color for _, color in without.getcolors(1 << 20) or []}
    assert not colors & shades


def test_map_grid_and_map_extract_take_the_games_own_level_numbers(
    install: Path, tmp_path: Path
) -> None:
    result = _run(install, "map-grid", tmp_path / "grid", "--level", "2")
    assert result.exit_code == 0, result.output
    [grid] = (tmp_path / "grid").iterdir()
    assert grid.name.startswith("level_002")
    result = _run(install, "map-extract", tmp_path / "json")
    assert result.exit_code == 0, result.output
    names = [f"level_{n:03d}.json" for n in range(1, 10)]
    assert sorted(path.name for path in (tmp_path / "json").iterdir()) == names
    level = json.loads((tmp_path / "json" / names[1]).read_text(encoding="utf-8"))
    assert level["level_name"] == "Level 2" and len(level["tiles"]) == 4096


def test_map_3d_export_writes_a_level_as_glb(install: Path, tmp_path: Path) -> None:
    out = tmp_path / "glb"
    result = _run(install, "map-3d-export", out, "--level", "4")
    assert result.exit_code == 0, result.output
    [path] = out.glob("*.glb")
    assert path.name.startswith("uw1_level_004")
    data = path.read_bytes()
    assert data[:4] == b"glTF" and b"ncanny" not in data


def test_the_map_commands_say_what_is_wrong(install: Path, tmp_path: Path) -> None:
    result = _run(tmp_path, "map-render", tmp_path / "out")
    assert result.exit_code == 78 and "Ultima Underworld I isn't in" in result.output
    assert _run(install, "map-render", tmp_path / "out", "--level", "10").exit_code == 2
    (install / "DATA" / "LEV.ARK").write_bytes(_uw1_ark({0: b"short"}))
    result = _run(install, "map-extract", tmp_path / "out")
    assert result.exit_code not in (0, 1) and "9 levels need 27" in result.output


def test_a_front_end_is_told_of_the_nine_levels(install: Path) -> None:
    config = {"uw1": {"game": {"base": str(install)}}}
    [flavor] = _meta.list_flavors("uw1", config)
    maps = _meta.list_maps(flavor, config)
    assert [(m.key, m.title, dict(m.args)) for m in maps] == [
        (f"level:{n}", f"Level {n}", {"level": str(n)}) for n in range(1, 10)
    ]
    assert maps[0].notes == ("The Stygian Abyss",)
    assert maps[8].notes == ("The Ethereal Void",)
    assert _meta.map_command("uw1") == ("uw1", "map-render")
    (install / "DATA" / "LEV.ARK").write_bytes(b"\3")
    assert _meta.list_maps(flavor, config) == []
