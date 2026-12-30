"""Dungeon Siege files and Lazarus maps, on tiny made-up tanks (``titan.dungeon_siege``)."""

from __future__ import annotations

import json
import struct
import zlib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from typer.testing import CliRunner

from titan import _meta, cli
from titan.dungeon_siege.asp import parse_asp
from titan.dungeon_siege.gas import parse_gas
from titan.dungeon_siege.objects import TemplateSet, read_objects
from titan.dungeon_siege.raw import decode_raw
from titan.dungeon_siege.sno import parse_sno
from titan.dungeon_siege.tank import Tank, TankSet
from titan.dungeon_siege.world import (
    SiegeMap,
    TerrainNode,
    WorldLayout,
    repeat_edges,
    solve_layout,
    spread_groups,
)
from titan.errors import InstallNotFoundError, InvalidDataError, UnsupportedError
from titan.u5laz import maps


# -- writers for the formats ----------------------------------------------------


def _name(text: str) -> bytes:
    data = struct.pack("<H", len(text)) + text.encode("cp1252") + b"\0"
    return data + bytes(-len(data) % 4)


def make_tank(
    path: Path,
    files: dict[str, bytes],
    *,
    priority: int = 0,
    kind: int = 0,
    chunk: int = 64,
    extra: int = 0,
) -> Path:
    """A tank of *files*; *kind* 1 packs them with zlib, *extra* bytes a chunk raw."""
    folders = {"": 0}
    for name in files:
        parts = name.split("/")[:-1]
        for depth in range(1, len(parts) + 1):
            folders.setdefault("/".join(parts[:depth]), 0)
    start = 4 + 4 * len(folders)
    offsets, at = {}, start
    for name in folders:
        offsets[name] = at
        at += 16 + len(_name(name.rsplit("/", 1)[-1]))
    dirs = struct.pack(f"<I{len(folders)}I", len(folders), *offsets.values())
    for name in folders:
        parent = offsets[name.rpartition("/")[0]] if name else 0
        dirs += struct.pack("<4I", parent, 0, 0, 0) + _name(name.rsplit("/", 1)[-1])

    records, data = [], b""
    for name, body in files.items():
        folder, _, base = name.rpartition("/")
        record = struct.pack(
            "<4I8x2H", offsets[folder], len(body), len(data), zlib.crc32(body), kind, 0
        ) + _name(base)
        if kind and body:
            table, packed_all = b"", b""
            for i in range(0, len(body), chunk):
                piece = body[i : i + chunk]
                split = len(piece) - min(extra, len(piece) - 1)
                packed = zlib.compress(piece[:split])
                tail = piece[split:]
                if kind == 1 and len(packed) >= len(piece):  # not worth packing
                    packed, tail = piece, b""
                table += struct.pack(
                    "<4I", len(piece), len(packed), len(tail), len(packed_all)
                )
                packed_all += packed + tail
            record += struct.pack("<2I", len(packed_all), chunk) + table
            data += packed_all
        else:
            data += body
        records.append(record)
    at, where = 4 + 4 * len(records), []
    for record in records:
        where.append(at)
        at += len(record)
    file_set = struct.pack(f"<I{len(where)}I", len(where), *where) + b"".join(records)

    header = bytearray(0x324)
    header[:8] = b"DSigTank"
    base = len(header) + len(dirs) + len(file_set)
    struct.pack_into(
        "<4I", header, 12, len(header), len(header) + len(dirs), base - 0x324, base
    )
    struct.pack_into("<I", header, 0x34, priority)
    path.write_bytes(bytes(header) + dirs + file_set + data)
    return path


def make_sno(size: float = 10.0, texture: str = "b_t_xxx_floor") -> bytes:
    """A flat square with a door in the middle of each side: 1 east, 2 west,
    3 south, 4 north. Each door's Z axis points out of the square."""
    half = size / 2
    doors = {
        1: ((half, 0, 0), (0, 0, -1), (1, 0, 0)),
        2: ((-half, 0, 0), (0, 0, 1), (-1, 0, 0)),
        3: ((0, 0, half), (1, 0, 0), (0, 0, 1)),
        4: ((0, 0, -half), (-1, 0, 0), (0, 0, -1)),
    }
    data = b"SNOD" + struct.pack("<7I", 6, 2, len(doors), 0, 4, 2, 1)
    data += bytes(24 + 12 + 16 + 4)
    for door, (middle, x, z) in doors.items():
        data += struct.pack("<I12f", door, *middle, *x, 0, 1, 0, *z)
        data += struct.pack("<I", 0)
    for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        data += struct.pack("<6f", x * half, 0, z * half, 0, 1, 0)
        data += bytes(4) + struct.pack("<2f", (x + 1) / 2, (z + 1) / 2)
    data += texture.encode() + b"\0" + struct.pack("<3I", 0, 4, 6)
    return data + struct.pack("<6H", 0, 2, 1, 0, 3, 2)


def make_asp(
    bones: tuple[str, ...] = ("m_box",), textures: tuple[str, ...] = ("b_box",)
) -> bytes:
    """A flat 2 x 3 panel standing on the ground: Z up, stood up by its one bone."""

    def padded(text: str) -> bytes:
        return text.encode() + bytes(4 - len(text) % 4)

    tag = b"\x02\x03\0\0"
    names = b"".join(map(padded, textures + bones))
    data = b"BMSH" + tag
    data += struct.pack("<6I", len(names), len(bones), len(textures), 4, 1, 0) + names
    data += b"BSMM" + tag + struct.pack("<3I", 1, len(textures) - 1, 2)
    corners = ((0, 0), (2, 0), (2, 3), (0, 3))
    data += b"BVTX" + tag + struct.pack("<I", 4)
    data += b"".join(struct.pack("<3f", x, 0, z) for x, z in corners)
    data += b"BCRN" + tag + struct.pack("<I", 4)
    for i, (x, z) in enumerate(corners):
        data += struct.pack("<I3f4xI2f", i, 0, -1, 0, 0, x / 2, 1 - z / 3)
    data += b"BTRI" + tag + struct.pack("<3I", 2, 0, 4)
    data += struct.pack("<6I", 0, 1, 2, 0, 2, 3)
    half = 0.5**0.5
    pose = struct.pack("<7f", half, 0, 0, half, 0, 0, 0)
    pose += struct.pack("<7f", -half, 0, 0, half, 0, 0, 0)
    return data + b"RPOS" + tag + struct.pack("<I", len(bones)) + pose * len(bones)


TEMPLATES = b"""
[t:template,n:base_thing] { [aspect] { scale_base = 2; [textures] { 0 = b_other; } } }
[t:template,n:box] { specializes = Base_Thing; aspect:model = M_Box; }
[t:template,n:hidden] { specializes = box; [aspect] { force_no_render = true; } }
[t:template,n:marker] { specializes = box; aspect:textures:0 = b_u6p_objects_purplealpha; }
[t:template,n:mist] { [aspect] { model = m_i_glb_mist-large-01; } }
[t:template,n:nothing] { [aspect] { model = <none>; } }
[t:template,n:chest] { [aspect] { model = m_i_glb_chest-03; } }
"""


def placed(template: str, place: str, turn: str = "0,0,0,1", more: str = "") -> str:
    return (
        f"[t:{template},n:0x99] {{ [placement] {{ q orientation = {turn}; "
        f"p position = {place}; }} {more} }}"
    )


def make_raw(colour: tuple[int, int, int, int] = (200, 100, 50, 255)) -> bytes:
    red, green, blue, alpha = colour
    return (
        b"ipaR8888"
        + struct.pack("<4H", 0, 1, 2, 2)
        + bytes((blue, green, red, alpha)) * 4
    )


def region_files(
    name: str,
    nodes: dict[int, dict[int, tuple[int, int]]],
    *,
    title: str = "",
    stitches: dict[str, dict[int, tuple[int, int]]] | None = None,
    north: str = "0,0,-1",
) -> dict[str, bytes]:
    """*nodes*: guid -> {door: (far guid, far door)}; *stitches*: region -> pairs."""
    root = f"world/maps/lazarus/regions/{name}/"
    body = "".join(
        f"[t:snode,n:0x{guid:08x}]{{ guid = 0x{guid:08x}; mesh_guid = 0x1; "
        'texsetabbr = "grs";'
        + "".join(
            f" [door*] {{ id = {door}; farguid = 0x{far:08x}; fardoor = {far_door}; }}"
            for door, (far, far_door) in doors.items()
        )
        + "}"
        for guid, doors in nodes.items()
    )
    helper = "".join(
        f"[t:stitch_editor,n:{other}] {{ dest_region = {other}; [node_ids] {{"
        + "".join(f"0x{k:x} = 0x{g:08x},{d};" for k, (g, d) in pairs.items())
        + "}}"
        for other, pairs in (stitches or {}).items()
    )
    texts = {
        "main.gas": f'[t:region,n:region] {{ description = "{title}"; }}',
        "terrain_nodes/nodes.gas": (
            f"[siege_node_list] {{ targetnode = 0x{next(iter(nodes)):08x}; {body} }}"
        ),
        "index/node_mesh_index.gas": "[node_mesh_index] { 0x00000001 = t_floor; }",
        "editor/stitch_helper.gas": f"[stitch_helper_data] {{ {helper} }}",
        "editor/hotpoints.gas": (
            "[hotpoints] { [t:hotpoint_directional,n:a] "
            f"{{ id = 0x1; direction = {north}; }} }}"
        ),
    }
    return {root + path: text.encode() for path, text in texts.items()}


def world_files() -> dict[str, bytes]:
    """Two overworld regions side by side, two Underworld caves and a dungeon."""
    return {
        "world/maps/lazarus/main.gas": b"[t:map,n:lazarus] { }",
        "world/maps/lazarus/info/hotpoints.gas": b"[hotpoints] { [north] { id = 0x1; } }",
        "art/terrain/t_floor.sno": make_sno(),
        "art/bitmaps/b_t_grs_floor.raw": make_raw(),
        **region_files(
            "ow-50",
            {0x10: {1: (0x11, 2)}, 0x11: {2: (0x10, 1)}},
            title="The sea",
            stitches={"ow-2": {7: (0x11, 1)}},
        ),
        **region_files("ow-2", {0x20: {}}, stitches={"ow-50": {7: (0x20, 2)}}),
        **region_files("uw-1", {0x30: {}}, title="none"),
        **region_files("uw-2", {0x40: {}}),
        **region_files("doom1", {0x50: {}}, title="Doom"),
    }


@pytest.fixture
def install(tmp_path: Path) -> SimpleNamespace:
    empty = make_tank(tmp_path / "empty.dsres", {"readme.txt": b"x"})
    world = make_tank(tmp_path / "Lazarus.dsmap", world_files(), kind=1, extra=3)
    resources = dict.fromkeys(maps._TANKS, empty) | {"map": world}
    return SimpleNamespace(resources=resources)


# -- formats --------------------------------------------------------------------


@pytest.mark.parametrize(("kind", "extra"), [(0, 0), (1, 0), (1, 5)])
def test_a_tanks_files_read_back(tmp_path: Path, kind: int, extra: int) -> None:
    files = {
        "top.txt": b"hello",
        "Art/Deep/a.raw": bytes(range(50)) + b"abcd" * 40,
        "art/empty.gas": b"",
    }
    path = make_tank(tmp_path / "a.dsres", files, kind=kind, extra=extra)
    with Tank(path) as tank:
        assert {name: tank.read(name) for name in tank.entries} == {
            name.lower(): body for name, body in files.items()
        }


def test_a_tank_opens_again_with_the_index_it_had(tmp_path: Path) -> None:
    path = make_tank(tmp_path / "a.dsres", {"a.txt": b"one", "b/c.txt": b"two"}, kind=1)
    with Tank(path) as tank:
        entries = tank.entries
    with Tank(path, entries) as again:
        assert again.entries is entries
        assert again.read("a.txt") == b"one" and again.read("b/c.txt") == b"two"


def test_a_tank_that_isnt_one_or_is_cut_short(tmp_path: Path) -> None:
    for body in (b"", b"not a tank", b"DSigTank" + bytes(30)):
        (tmp_path / "bad.dsres").write_bytes(body)
        with pytest.raises(InvalidDataError):
            Tank(tmp_path / "bad.dsres")
    path = make_tank(tmp_path / "cut.dsres", {"a.txt": b"0123456789"})
    path.write_bytes(path.read_bytes()[:-3])
    with Tank(path) as tank, pytest.raises(InvalidDataError, match="truncated"):
        tank.read("a.txt")


def test_lzo_is_refused(tmp_path: Path) -> None:
    path = make_tank(tmp_path / "a.dsres", {"a.txt": b"0123456789"}, kind=2)
    with Tank(path) as tank, pytest.raises(UnsupportedError, match="LZO"):
        tank.read("a.txt")


def test_the_higher_priority_tank_wins_whatever_the_order(tmp_path: Path) -> None:
    mod = make_tank(tmp_path / "mod.dsres", {"a": b"mod"}, priority=0x4000)
    base = make_tank(tmp_path / "base.dsres", {"a": b"base", "b": b"base"})
    for paths in ([mod, base], [base, mod]):
        with TankSet(paths) as files:
            assert files.read("A") == b"mod"
            assert files.read("b") == b"base"
            assert "c" not in files


def test_between_equal_tanks_the_first_wins(tmp_path: Path) -> None:
    one = make_tank(tmp_path / "one.dsres", {"a": b"one", "b": b"one"}, priority=0x4000)
    two = make_tank(tmp_path / "two.dsres", {"a": b"two", "c": b"two"}, priority=0x4000)
    base = make_tank(tmp_path / "base.dsres", {"a": b"base"})
    for paths, first in (([base, one, two], one), ([two, base, one], two)):
        with TankSet(paths) as files:
            owner = files.owner("a")
            assert owner is not None and owner.path == first
            assert files.read("a").decode() == first.stem
            assert (files.read("b"), files.read("c")) == (b"one", b"two")


def test_gas_survives_missing_braces() -> None:
    root = parse_gas('[t:region,n:a] { title = "x; y"; [inner] { n = 3; }')
    region = root.section(type="region")
    assert region.get("title") == "x; y"
    assert region.section("inner").get("n") == "3"


def test_sno_and_raw() -> None:
    mesh = parse_sno(make_sno())
    assert mesh.positions.shape == (4, 3)
    assert mesh.surfaces[0].faces.tolist() == [[0, 2, 1], [0, 3, 2]]
    assert mesh.doors[1][:3, 3].tolist() == [5, 0, 0]
    with pytest.raises(InvalidDataError):
        parse_sno(make_sno()[:-4])
    with pytest.raises(InvalidDataError):
        parse_sno(b"nope")

    assert decode_raw(make_raw()).getpixel((1, 1)) == (200, 100, 50, 255)
    with pytest.raises(InvalidDataError):
        decode_raw(make_raw()[:-1])


@pytest.mark.parametrize("bones", [("m_box",), ("m_box", "AP_light"), ("GRIP", "x")])
def test_a_rigid_model_is_stood_up_by_its_bone(bones: tuple[str, ...]) -> None:
    model = parse_asp(make_asp(bones))
    assert np.allclose(model.positions.min(axis=0), [0, 0, 0], atol=1e-6)
    assert np.allclose(model.positions.max(axis=0), [2, 3, 0], atol=1e-6)
    assert np.allclose(model.normals, [0, 0, 1], atol=1e-6)
    # V is 0 at the bottom, where the file has 1.
    assert model.uvs[0].tolist() == [0, 0] and model.uvs[2].tolist() == [1, 1]
    assert model.bones == bones and model.textures == ("b_box",)


def test_a_model_that_bends_is_upright_already() -> None:
    model = parse_asp(make_asp(("Bone01", "Bone02")))
    assert np.allclose(model.positions.max(axis=0), [2, 0, 3])


def test_damaged_models() -> None:
    for body in (b"", b"nope", make_asp()[:100], make_asp().replace(b"BCRN", b"XXXX")):
        with pytest.raises(InvalidDataError):
            parse_asp(body)


# -- objects ----------------------------------------------------------------------


def test_objects_inherit_from_templates(tmp_path: Path) -> None:
    things = "".join(
        (
            placed("BOX", "1,2,3,0x10", "0,0.7071068,0,0.7071068"),
            placed("box", "0,0,0,0x10", more="[aspect] { scale_multiplier = 0.5; }"),
            placed("hidden", "0,0,0,0x10"),
            placed("nothing", "0,0,0,0x10"),
            placed("unknown", "0,0,0,0x10"),
            "[t:box,n:0x1] { }",  # never placed
        )
    )
    files = {
        "world/contentdb/templates/a.gas": TEMPLATES,
        "r/objects/non_interactive.gas": things.encode(),
        # Mostly people and monsters, but Lazarus has its chests there.
        "r/objects/actor.gas": (
            placed("box", "0,0,0,0x10") + placed("chest", "4,5,6,0x10")
        ).encode(),
    }
    with TankSet([make_tank(tmp_path / "a.dsres", files)]) as tanks:
        first, second, chest = read_objects(tanks, "r", TemplateSet(tanks))
    assert (first.template, first.model, first.node) == ("box", "m_box", 0x10)
    assert first.textures == ((0, "b_other"),)
    # Twice the size, a quarter turn about Y (X goes to -Z), then moved.
    assert np.allclose(first.matrix @ [1, 0, 0, 1], [1, 2, 1, 1], atol=1e-5)
    assert np.allclose(second.matrix, np.eye(4))
    assert (chest.model, chest.matrix[0, 3]) == ("m_i_glb_chest-03", 4)


# -- putting the world together -------------------------------------------------


def _solve(tmp_path: Path, files: dict[str, bytes], names: list[str], **options):
    with TankSet([make_tank(tmp_path / "w.dsmap", files)]) as tanks:
        siege_map = SiegeMap(tanks, "lazarus")
        regions = [siege_map.region(name) for name in names]
        layout = solve_layout(siege_map, regions, **options)
        nodes = [node for region in regions for node in region.nodes.values()]
        return layout, spread_groups(siege_map, layout, nodes)


def _at(layout, guid: int) -> np.ndarray:
    return layout.transforms[guid][:3, 3]


def test_doors_place_nodes_within_and_across_regions(tmp_path: Path) -> None:
    layout, spread = _solve(tmp_path, world_files(), ["ow-50", "ow-2"])
    assert len(layout.groups) == 1 and spread is layout
    assert not layout.mismatched and not layout.dangling and not layout.unplaced
    start = _at(layout, 0x10)
    assert np.allclose(_at(layout, 0x11) - start, [10, 0, 0])
    assert np.allclose(_at(layout, 0x20) - start, [20, 0, 0])


def test_the_map_is_turned_north_up(tmp_path: Path) -> None:
    files = world_files() | region_files(
        "ow-50", {0x10: {1: (0x11, 2)}, 0x11: {}}, north="1,0,0"
    )
    layout, _ = _solve(tmp_path, files, ["ow-50"])
    # The node's own +X is north, so its neighbour on that side is at -Z.
    assert np.allclose(_at(layout, 0x11) - _at(layout, 0x10), [0, 0, -10])


def test_an_impossible_door_pair_is_reported(tmp_path: Path) -> None:
    files = world_files() | region_files(
        "ow-50", {1: {1: (2, 2)}, 2: {1: (3, 2)}, 3: {1: (1, 2)}}
    )
    layout, _ = _solve(tmp_path, files, ["ow-50"])
    assert [round(gap) for _, gap in layout.mismatched] == [30]


def test_a_world_that_repeats_is_cut_at_the_corner(tmp_path: Path) -> None:
    """A ring of three regions, each a column of 25 squares."""
    files = world_files()
    names = ["ow-1", "ow-2", "ow-3"]
    for i, name in enumerate(names):
        east, west = names[(i + 1) % 3], names[i - 1]

        def guid(row: int, i: int = i) -> int:
            return 0x100 * (i + 1) + row

        def pair(left: int, row: int) -> int:
            return left * 100 + row + 1

        files |= region_files(
            name,
            {guid(r): {3: (guid(r + 1), 4)} if r < 24 else {} for r in range(25)},
            stitches={
                east: {pair(i, r): (guid(r), 1) for r in range(25)},
                west: {pair((i - 1) % 3, r): (guid(r), 2) for r in range(25)},
            },
        )
    for corner, order in (("ow-2", (2, 3, 1)), ("ow-3", (3, 1, 2))):
        layout, _ = _solve(tmp_path, files, names, corner=corner)
        assert [np.round(w).tolist() for w in layout.wraps] == [[30, 0, 0]]
        assert not layout.mismatched
        across = [_at(layout, 0x100 * i)[0] for i in order]
        assert np.allclose(np.diff(across), 10)


def test_groups_that_dont_connect_are_spread_apart(tmp_path: Path) -> None:
    layout, spread = _solve(tmp_path, world_files(), ["uw-2", "uw-1"])
    assert len(layout.groups) == 2
    offset = _at(spread, 0x40) - _at(spread, 0x30)
    assert np.max(np.abs(offset)) == pytest.approx(50)  # the square, then the gap


# -- Lazarus --------------------------------------------------------------------


def test_regions_are_listed_in_number_order(install) -> None:
    with maps.LazarusMap(install) as lazarus:
        regions = lazarus.regions()
    assert [(r.name, r.title, r.layer) for r in regions] == [
        ("doom1", "Doom", ""),
        ("ow-2", "", "overworld"),
        ("ow-50", "The sea", "overworld"),
        ("uw-1", "", "underworld"),
        ("uw-2", "", "underworld"),
    ]


def test_an_incomplete_install_says_what_is_missing(install) -> None:
    del install.resources["terrain"]
    with pytest.raises(InstallNotFoundError, match="terrain"):
        maps.LazarusMap(install)


def test_the_scene_has_the_layers_terrain(install, tmp_path: Path) -> None:
    trimesh = pytest.importorskip("trimesh")
    with maps.LazarusMap(install) as lazarus:
        over = lazarus.export_glb(tmp_path / "ow.glb")
        under = lazarus.export_glb(tmp_path / "uw.glb", layer="underworld")
        one = lazarus.export_glb(tmp_path / "one.glb", region="OW-2")
        two = lazarus.export_glb(tmp_path / "two.glb", region="ow-2, OW-50,ow-2")
        with pytest.raises(ValueError, match="nope"):
            lazarus.export_glb(tmp_path / "x.glb", region="ow-2,nope")
    assert (over.nodes, over.triangles, over.parts) == (3, 6, 1)
    assert (under.nodes, under.parts) == (2, 2)
    assert one.nodes == 1 and not one.missing_textures
    assert (two.nodes, two.parts) == (3, 1)  # joined, and neither drawn twice
    size = np.subtract(over.bounds[1], over.bounds[0])
    assert np.allclose(size, [30, 0, 10])
    scene = trimesh.load(tmp_path / "ow.glb")
    assert np.allclose(scene.extents, [30, 0, 10])


def test_the_scene_has_what_stands_on_the_terrain(tmp_path: Path) -> None:
    pytest.importorskip("trimesh")
    things = placed("box", "0,0,0,0x50") + placed("marker", "0,0,0,0x50")
    things += placed("mist", "0,0,0,0x50")
    things += placed("box", "0,0,0,0x7777")  # its terrain isn't in the map
    files = world_files() | {
        "world/contentdb/templates/a.gas": TEMPLATES,
        "world/maps/lazarus/regions/doom1/objects/non_interactive.gas": things.encode(),
        "art/meshes/m_box.asp": make_asp(),
        "art/bitmaps/b_other.raw": make_raw(),
    }
    world = make_tank(tmp_path / "Lazarus.dsmap", files)
    with maps.LazarusMap(
        SimpleNamespace(resources=dict.fromkeys(maps._TANKS, world))
    ) as lazarus:
        full = lazarus.export_glb(tmp_path / "a.glb", region="doom1")
        bare = lazarus.export_glb(tmp_path / "b.glb", region="doom1", objects=False)
    assert (full.objects, full.skipped_objects, full.triangles) == (1, 1, 4)
    assert full.bounds[1][1] == pytest.approx(6)  # 3 high, scale 2
    assert (bare.objects, bare.triangles) == (0, 2)


@pytest.mark.parametrize(
    ("setting", "triangles"),
    [
        ("", 0),
        ("hasalpha = false;", 0),
        ("b hasalpha = true;", 2),
        ("alphatest = true;", 2),
    ],
)
def test_terrain_is_solid_unless_its_texture_says_otherwise(
    tmp_path: Path, setting: str, triangles: int
) -> None:
    """Dungeon Siege's beaches and cliffs have empty alpha that the game ignores."""
    pytest.importorskip("trimesh")
    files = world_files() | {
        "art/bitmaps/b_t_grs_floor.raw": make_raw((200, 100, 50, 0)),
        "art/terrain/t_floor.sno": make_sno(),
        "world/contentdb/templates/a.gas": TEMPLATES,
        "world/maps/lazarus/regions/doom1/objects/non_interactive.gas": placed(
            "box", "0,0,0,0x50"
        ).encode(),
        "art/meshes/m_box.asp": make_asp(),
        "art/bitmaps/b_other.raw": make_raw(),
    }
    if setting:
        files["art/bitmaps/b_t_grs_floor.gas"] = (
            f"[t:tsd,n:b_t_grs_floor] {{ {setting} }}".encode()
        )
    world = make_tank(tmp_path / "Lazarus.dsmap", files)
    with maps.LazarusMap(
        SimpleNamespace(resources=dict.fromkeys(maps._TANKS, world))
    ) as lazarus:
        scene = lazarus.export_glb(tmp_path / "a.glb", region="doom1")
    assert scene.triangles == 4 - triangles  # the box always, the floor if solid


def test_gangplanks_are_left_out(tmp_path: Path) -> None:
    pytest.importorskip("trimesh")
    files = world_files()
    index = "world/maps/lazarus/regions/ow-2/index/node_mesh_index.gas"
    plank = "t_u6p_u6pwtr_plank_ship2shore"
    files[index] = files[index].replace(b"t_floor", plank.encode())
    files[f"art/terrain/{plank}.sno"] = make_sno()
    world = make_tank(tmp_path / "Lazarus.dsmap", files)
    with maps.LazarusMap(
        SimpleNamespace(resources=dict.fromkeys(maps._TANKS, world))
    ) as lazarus:
        assert lazarus.export_glb(tmp_path / "a.glb").nodes == 2  # of 3


def test_holes_in_a_texture_show_what_is_behind(tmp_path: Path) -> None:
    """VTK alone paints the colour hidden under the holes, or sorts leaves wrong."""
    trimesh = pytest.importorskip("trimesh")
    pytest.importorskip("pyvista")
    from PIL import Image

    from titan._render_glb import render_glb

    leaf = Image.new("RGBA", (64, 64), (255, 0, 0, 0))
    leaf.paste((255, 0, 0, 255), (0, 0, 16, 64))  # solid, then half there, then a hole
    leaf.paste((255, 0, 0, 128), (16, 0, 32, 64))
    ground = Image.new("RGB", (64, 64), (0, 255, 0))
    scene = trimesh.Scene()
    for name, image, height in (("leaf", leaf, 1), ("ground", ground, 0)):
        corners = [(0, height, 4), (4, height, 4), (4, height, 0), (0, height, 0)]
        mesh = trimesh.Trimesh(corners, [(0, 1, 2), (0, 2, 3)], process=False)
        mesh.visual = trimesh.visual.texture.TextureVisuals(
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
            material=trimesh.visual.material.PBRMaterial(
                baseColorTexture=image,
                metallicFactor=0.0,
                roughnessFactor=1.0,
                alphaMode="MASK" if name == "leaf" else "OPAQUE",
            ),
        )
        scene.add_geometry(mesh, geom_name=name)
    (tmp_path / "a.glb").write_bytes(scene.export(file_type="glb"))
    render_glb(
        tmp_path / "a.glb",
        tmp_path / "a.png",
        width=80,
        height=80,
        view="top",
        background="#0000ff",
        background_top="#0000ff",
        solid_cutouts=True,
    )
    picture = Image.open(tmp_path / "a.png").convert("RGB")
    for x in (12, 30):  # the half-there part doesn't let the background through
        red, green, blue = picture.getpixel((x, 40))
        assert red > 3 * max(green, blue)
    red, green, _ = picture.getpixel((60, 40))
    assert green > 3 * red


def test_the_picture_size_follows_the_scene_and_the_limit() -> None:
    scene = SimpleNamespace(bounds=((0, 0, 0), (100, 0, 50)), frame=None)
    assert maps._picture_size(scene, "top", 6) == (600, 300)
    assert maps._picture_size(scene, "south", 6)[1] < 300
    assert maps._picture_size(scene, "top", 1000) == (16384, 8192)
    scene.frame = ((0, 0, 0), (100, 0, 25))
    assert maps._picture_size(scene, "top", 6) == (600, 150)


def test_a_world_that_repeats_goes_on_past_its_edges(install) -> None:
    """Three 10 m squares in a row from north to south, cut open every 30 m."""
    nodes = [TerrainNode(guid, "ow-2", "t_floor", "grs") for guid in (1, 2, 3)]
    transforms = {node.guid: np.eye(4) for node in nodes}
    for node in nodes:
        transforms[node.guid][2, 3] = node.guid * 10
    layout = WorldLayout(
        transforms,
        (frozenset({"ow-2"}),),
        dict.fromkeys(transforms, 0),
        (np.array([50.0, 0, 0]), np.array([0, 0, 30.0])),
        (),
        0,
        (),
        0,
    )
    with maps.LazarusMap(install) as lazarus:
        shown, copies, source = repeat_edges(lazarus.map, layout, nodes, 4)
        (west, _, north), (east, _, south) = lazarus._frame(layout, nodes)
        assert repeat_edges(lazarus.map, replace(layout, wraps=()), nodes, 4)[1] == []
    assert sorted(source.values()) == [1, 3]
    places = {source[c.guid]: shown.transforms[c.guid][2, 3] for c in copies}
    assert places == {1: 40, 3: 0}  # the first again after the last, and before it
    assert len(layout.transforms) == 3
    assert (west, north, east, south) == (-5, 5, 5, 35 + maps._SHOWN_SEA)


def test_the_top_view_has_north_up_and_east_right() -> None:
    from titan._render_glb import fit_orthographic_camera

    camera = fit_orthographic_camera(
        (0, 100, 0, 10, 0, 50), width=200, height=100, fit_margin=1.0, view="top"
    )
    assert np.allclose(camera.view_up, (0, 0, -1))
    assert camera.position[1] > 10
    assert camera.parallel_scale == pytest.approx(25)


def test_a_part_of_the_scene_can_fill_the_picture() -> None:
    from titan._render_glb import fit_orthographic_camera

    camera = fit_orthographic_camera(
        (0, 100, 5, 5, 0, 50),
        width=200,
        height=100,
        fit_margin=1.0,
        view="top",
        scene_bounds=(0, 100, -40, 60, 0, 900),
    )
    assert camera.parallel_scale == pytest.approx(25)
    near, far = camera.clipping_range  # nothing above or below is cut off
    assert near < camera.position[1] - 60 and far > camera.position[1] + 40


# -- commands and the map list --------------------------------------------------


@pytest.fixture
def command(install, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("titan.u5laz.cli._install", lambda game_dir: install)
    return lambda *args: CliRunner().invoke(cli.app, ["u5laz", *map(str, args)])


def test_region_list_json(command) -> None:
    result = command("region-list", "--format", "json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)[0] == {
        "name": "doom1",
        "title": "Doom",
        "layer": "",
    }


def test_an_unknown_region_is_a_usage_error(command, tmp_path: Path) -> None:
    for name in ("map-render", "map-export-glb"):
        result = command(name, "--region", "ow-2,nope", "-o", tmp_path / "out")
        assert result.exit_code == 2
        assert "nope" in result.output


def test_export_says_when_parts_are_only_side_by_side(command, tmp_path: Path) -> None:
    pytest.importorskip("trimesh")
    result = command(
        "map-export-glb", "--layer", "underworld", "-o", tmp_path / "u.glb"
    )
    assert result.exit_code == 0, result.output
    assert "2 areas that don't connect" in result.output


def test_the_map_list(install, monkeypatch: pytest.MonkeyPatch) -> None:
    from titan.u5laz import map_list

    monkeypatch.setattr(map_list, "flavor_config", lambda flavor, config: {})
    monkeypatch.setattr(map_list, "configured_install", lambda game, config: install)
    found = map_list.list_maps(None, {})
    assert [(m.key, m.title) for m in found[:4]] == [
        ("overworld", "Overworld"),
        ("underworld", "Underworld"),
        ("region:doom1", "doom1: Doom"),
        ("region:ow-2", "ow-2"),
    ]
    # each map leaves out the option that would choose another one
    assert found[0].args == {"layer": "overworld", "region": ""}
    assert found[2].args == {"region": "doom1", "layer": ""}
    assert _meta.has_maps("u5laz")
    assert _meta.map_command("u5laz") == ("u5laz", "map-render")
