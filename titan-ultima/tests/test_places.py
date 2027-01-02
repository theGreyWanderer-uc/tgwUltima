"""The places each game's maps have: the lists (titan._meta.list_placed with the subject
``places``) and the commands for them."""

from __future__ import annotations

import csv
import json
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
import typer.main

from tests.test_dungeon_siege import make_tank
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import _mul, _tiledata
from tests.test_placed import GAMES, _options, _run
from tests.test_placed import _configured as _placed_install
from tests.test_u7_places import _building
from tests.test_u9_gameplay_zones import _box, _encounter_table, _zone
from tests.test_u9_highway import _build as _u9_highway
from tests.test_u9_highway import _route
from tests.test_u9_spaces import _space_header
from tests.test_uo_installs_multis import _records
from tests.test_uo_render import _static_art
from titan import _config, _meta, _results
from titan._placed_list import area
from titan.cli import app
from titan.errors import InvalidDataError, TitanError
from titan.placed import Thing, thing_rows
from titan.u5laz.lazarus import LAZARUS_FILES
from titan.u7.places import MapScan, find_dungeons
from titan.u7.places.buildings import BuildingFinds
from titan.u9.flx_writer import write_flx

LISTED = ["u5laz", "u7bg", "u7si", "uo", "u9"]
"""The games titan knows places of."""


def test_a_place_that_covers_boxes_has_the_middle_of_the_largest() -> None:
    info = _meta.MapInfo("0", "Main world", {})
    town = area(
        3, "Trinsic", [[0, 0, 3, 3], [10, 20, 29, 39]], info, "a note", mayor=""
    )
    assert (town.kind, town.place, town.map) == (3, (19, 29, 0), "0")
    assert town.details == {
        "map": "Main world",
        "covers": "0, 0 to 3, 3; 10, 20 to 29, 39",
    }
    assert area(1, "x", [[0, 0, 3, 3]], middle=(2, 0), height=5).place == (2, 0, 5)
    assert area(1, "nowhere", []).place is None


# -- the dungeons of an Ultima VII map -----------------------------------------------------------


GRASS, CAVE, MOUNTAIN, DOOR = 1, 5, 200, 201
_SHAPES = {GRASS: "grass", CAVE: "cave floor", MOUNTAIN: "mountain top", DOOR: "door"}


def _mountain() -> SimpleNamespace:
    """Two chunks of cave floor, 32 to 63 across and 32 to 47 down, under a mountain that
    reaches four tiles further, but for a gap on the right. A door is in the cave."""
    grass, cave = ([(shape, 0)] * 256 for shape in (GRASS, CAVE))
    chunks = [[0] * 192 for _ in range(192)]
    chunks[2][2] = chunks[3][2] = 1
    chunks[9][9] = 1  # cave floor without a mountain over it
    chunks[191][191] = 7  # a template there isn't
    cover = [
        SimpleNamespace(tx=x, ty=y, tz=4, shape=MOUNTAIN, frame=0)
        for x in range(28, 68)
        for y in range(28, 52)
        if x < 64 or not 38 <= y <= 41
    ]
    cover.append(
        SimpleNamespace(tx=160, ty=160, tz=0, shape=MOUNTAIN, frame=0)
    )  # too low

    def entry(shape: int) -> SimpleNamespace:
        return SimpleNamespace(
            is_solid=False, is_water=False, is_door=shape == DOOR,
            footpad_tiles=lambda frame: (1, 1, 1),
        )  # fmt: skip

    return SimpleNamespace(
        game="bg", game_id="u7bg", map_num=0, shape_count=202, usecode=None, npcs=[],
        tfa={shape: entry(shape) for shape in _SHAPES}, fixed=cover,
        shape_name=lambda shape: _SHAPES.get(shape, ""),
        renderer=SimpleNamespace(terrain_map=chunks, terrains=[grass, cave]),
        ireg=[SimpleNamespace(tx=40, ty=40, tz=0, shape=DOOR, frame=0, quality=0)],
    )  # fmt: skip


def test_a_cave_is_floor_under_a_mountain() -> None:
    regions = [
        {
            "id": "hole",
            "name": "The Hole",
            "kind": "dungeon",
            "rects": [[30, 30, 70, 50]],
        },
        {"id": "lost", "name": "Lost", "kind": "dungeon", "anchor": [900, 900]},
        {"id": "town", "name": "Town", "kind": "town", "rects": [[0, 0, 100, 100]]},
    ]
    found = find_dungeons(_mountain(), regions)  # type: ignore[arg-type]
    [cave] = found.records
    assert (cave["name"], found.unplaced) == ("The Hole", ["Lost"])
    assert cave["bbox"] == {"tx0": 32, "ty0": 32, "tx1": 63, "ty1": 47}
    assert (cave["tile_count"], cave["center"]) == (512, [47.5, 39.5])
    assert (cave["rects"], cave["floor"]) == ([[32, 32, 63, 47]], {"cave floor": 512})
    # The two columns and eight rows of floor at most two tiles from the grass in the gap.
    assert cave["entrances"] == [{"tx": 62, "ty": 39, "tiles": 16}]
    assert (cave["doors"], cave["signs"]) == (1, [])
    assert sum(found.cover) == 40 * 24 - 4 * 4
    small = find_dungeons(_mountain(), min_tiles=513)  # type: ignore[arg-type]
    assert small.records == []


# -- made-up installs ------------------------------------------------------------------------

_BOOKMARKS = """[bookmarks] {
  [t:bookmark,n:tower] { description = "The tower"; position = 1,0,2,0x00000010; }
  [t:bookmark,n:abyss] { position = 0,0,0,0x00000099; }
  [t:other,n:thing] { position = 0,0,0,0x00000010; }
}"""
_STARTS = """[start_positions] {
  [t:start_group,n:default] {
    description = "A group"; [start_position] { id = 1; position = 3,0,1,0x00000010; }
  }
}"""
_PLACE_DATA = {
    "game": "u7-bg",
    "places": [],
    "regions": [
        {"id": "t", "name": "Trinsic", "kind": "town", "rects": [[0, 0, 99, 99]]},
        {"id": "h", "name": "The Hole", "kind": "dungeon", "rects": [[30, 30, 70, 50]]},
        {"id": "n", "name": "Nowhere", "kind": "town", "rects": []},
    ],
}


def _buildings(scan: object, places: object) -> BuildingFinds:
    shop = _building("b1", "Shop", [], [5.0, 5.0])
    shop["signs"] = [
        {
            "tx": 1,
            "ty": 1,
            "tz": 0,
            "text": "THE\nSHOP",
            "kind": "sign",
            "runic": False,
            "outside": True,
        }
    ] * 2
    ann = {"num": 7, "name": "Old_Ann", "start": [5, 5, 0], "schedule_here": []}
    ann |= dict.fromkeys(("starts_here", "sleeps_here", "works_here"), True)
    shop["npcs_at_start"] = [ann]
    shed = _building("b2", None, [], [500.0, 500.0])
    docks = {
        "status": "area", "id": "a", "name": "Docks", "town": None, "anchor": [60, 60],
        "rects": [[56, 56, 63, 63]],
    }  # fmt: skip
    return BuildingFinds(records=[shop, shed], places_other=[docks])


def _wall(x: float, y: float, z: float) -> bytes:
    """A wall of a space, through *x*, *y*, *z*."""
    return struct.pack("<I7fIi", 0, x, y, z, 0.0, 1.0, 0.0, -4.0, 0, 0)


def _u9_places(static: Path) -> None:
    walls = [_wall(100, 200, 5), _wall(140, 210, 25), _wall(120, 290, 5)]
    # Each wall but the last says another follows.
    walls = [b"\1\0\0\0" + wall[4:] for wall in walls[:-1]] + walls[-1:]
    room = _space_header(name="Throne  room", plane_sentinel=1) + b"".join(walls)
    empty = _space_header(name="Void", world_map_id=77)
    write_flx(static / "spaces.flx", {1: room, 3: empty}, count=8)
    box = _box((10, 20, 5), (30, 41, 7))
    rats = _encounter_table(((1, 30), (2, 10)))
    zones = {
        1: _zone(1, (box,), flags=0x3, chance=25, table=rats, total_weight=40),
        2: _zone(2, (box, _box((100, 100, 0), (200, 200, 9))), flags=1),
        4: _zone(4, ()),
    }
    write_flx(static / "areas.flx", zones, count=8)
    points = [(7, 1254, 14640), (3, 1214, 13577), (9, 1, 2)]
    roads = [_route(7, 3, 42, [7, 3]), _route(3, 7, 42, [3, 7])]
    (static / "highway.dat").write_bytes(_u9_highway(points, roads))


def _uo_places(base: Path, workspace: Path) -> Path:
    """A ship, a house and something nameless, and a server's profile."""
    house = [(1, x, y, 0, 1) for x in range(3) for y in range(2)] + [(2, 0, 0, 7, 1)]
    multis = {
        0: _records(12, house[:2]),
        0x64: _records(12, house),
        0x70: _records(12, house + [(3, 1, 1, 0, 1)] * 8),  # mostly what can't be seen
    }
    index, body = _mul({n: (bytes(data), 0) for n, data in multis.items()}, 0x71)
    (base / "multi.idx").write_bytes(index)
    (base / "multi.mul").write_bytes(body)
    (base / "tiledata.mul").write_bytes(
        _tiledata({}, {1: "plank%s%", 2: "sail", 3: "nodraw"})
    )
    region = {
        "priority": 50,
        "level": 1,
        "order": 1,
        "no_housing": False,
        "allow": True,
    }
    regions = [
        {**region, "name": "Britain", "type": "TownRegion", "allow": False,
         "rects": [[10, 20, 5, 5, -128, 128], [30, 40, 20, 10, -128, 128]]},
        {**region, "name": "Field", "type": "NoHousingRegion", "no_housing": True,
         "rects": [[0, 0, 4, 4, -128, 128]]},
        {**region, "name": "", "type": "Region", "rects": []},
    ]  # fmt: skip
    path = workspace / "profile.json"
    profile = {
        "format": "titan-uo-server-profile", "version": 1, "name": "Test shard",
        "regions": {"Felucca": regions, "Malas": regions},
    }  # fmt: skip
    path.write_text(json.dumps(profile), encoding="utf-8")
    return path


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """The made-up install of ``tests/test_placed.py``, with places."""
    config_path, config, flavor = _placed_install(game_id, workspace, monkeypatch)
    base = workspace / "game"
    if game_id == "u5laz":
        info = "world/maps/lazarus/info/"
        make_tank(
            workspace / "lazarus" / "resources" / LAZARUS_FILES["lazarus_logic"],
            {
                info + "bookmarks.gas": _BOOKMARKS.encode(),
                info + "start_positions.gas": _STARTS.encode(),
            },
        )
    elif game_id == "u7bg":
        scan = _mountain()
        monkeypatch.setattr(MapScan, "load", lambda *args, **options: scan)
        monkeypatch.setattr("titan.u7.place_list.find_buildings", _buildings)
        monkeypatch.setattr(
            "titan.u7.place_list.load_place_data", lambda game: _PLACE_DATA
        )
    elif game_id == "uo":
        profile = _uo_places(base, workspace)
        text = config_path.read_text(encoding="utf-8")
        text += f"\n[uo.reference]\nserver_profile = '{profile.as_posix()}'\n"
        config_path.write_text(text, encoding="utf-8")
        config = _config.load_config(str(config_path))
        flavor = _meta.list_flavors(game_id, config)[0]
    elif game_id == "u9":
        _u9_places(base / "static")
    return config_path, config, flavor


SETS = {
    "u5laz": [("places", "place", 3)],
    "u7bg": [
        ("towns", "town", 1),
        ("buildings", "building", 3),
        ("dungeons", "dungeon", 1),
    ],
    "u7si": [("zones", "zone", 32)],
    "uo": [("facet:0", "region", 3), ("houses", "house", 3)],
    "u9": [("rooms", "room", 2), ("zones", "zone", 3), ("roads", "point", 3)],
}
_HOUSE = {"size": "3 x 2", "pieces": 7, "height": 7, "made_of": "plank, sail"}
KNOWN: dict[str, dict[tuple[str, int], tuple[str, str, object, str, dict]]] = {
    # game: set and number -> name, note, place, map and details
    "u5laz": {
        ("places", 0): ("a new game starts here", "", None, "region:doom1", {"map": "doom1: Doom"}),
        ("places", 2): (
            "tower", "The tower", None, "region:doom1", {"ground": "0x00000010"},
        ),
        ("places", 1): ("abyss", "", None, "", {"map": None, "ground": "0x00000099"}),
    },
    "u7bg": {
        ("towns", 1): ("Trinsic", "", (49, 49, 0), "0", {"covers": "0, 0 to 99, 99"}),
        ("buildings", 1): (
            "Shop",
            "Trinsic",
            (5, 5, 0),
            "0",
            {
                "covers": "0, 0 to 9, 9", "kind": "building", "rooms": 1, "doors": 1,
                "sign": "THE SHOP", "people": "Old Ann",
            },
        ),
        ("buildings", 2): ("", "", (500, 500, 0), "0", {"sign": None}),
        ("buildings", 3): (
            "Docks", "Trinsic", (60, 60, 0), "0", {"kind": "open place", "rooms": None},
        ),
        ("dungeons", 1): (
            "The Hole",
            "Trinsic",
            (47.5, 39.5, 0),
            "0",
            {"covers": "32, 32 to 63, 47", "tiles": 512, "ways_in": "62, 39", "doors": 1},
        ),
    },
    "u7si": {},
    "uo": {
        ("facet:0", 1): (
            "Britain",
            "town",
            (39, 44, 0),
            "facet:0",
            {"covers": "10, 20 to 14, 24; 30, 40 to 49, 49", "houses": "not allowed"},
        ),
        ("facet:0", 2): (
            "Field", "no housing", (1, 1, 0), "facet:0",
            {"houses": "allowed if its middle is outside"},
        ),
        ("facet:0", 3): ("", "", None, "facet:0", {"houses": "allowed"}),
        ("houses", 0): ("Small ship, facing north", "", None, "", {"pieces": 2}),
        ("houses", 0x64): ("Stone and plaster house", "", None, "", _HOUSE),
        ("houses", 0x70): ("", "plank, sail", None, "", {**_HOUSE, "pieces": 15}),
    },
    "u9": {
        ("rooms", 1): (
            "Throne room", "", (120, 245, 5), "region:9",
            {"walls": 3, "covers": "100, 200 to 140, 290"},
        ),
        ("rooms", 3): ("Void", "", None, "", {"walls": None}),
        ("zones", 1): (
            "Monsters: chest, apple",
            "",
            (20, 30, 5),
            "region:9",
            {
                "monsters": "chest (75%), apple (25%)", "chance_percent": 25,
                "covers": "10, 20 to 30, 41", "sets_something_off": True,
            },
        ),
        ("zones", 2): (
            "Sets something off", "", (150, 150, 5), "region:9", {"monsters": None},
        ),
        ("zones", 4): ("", "", None, "region:9", {"covers": None}),
        ("roads", 3): ("", "", (1214, 13577, 0), "region:9", {"leads_to": "7", "routes": 2}),
        ("roads", 9): ("", "", (1, 2, 0), "region:9", {"leads_to": None, "routes": None}),
    },
}  # fmt: skip


def _places(flavor: _meta.Flavor, config: dict) -> list[_meta.PlacedSetInfo]:
    return _meta.list_placed(flavor, config, "places")


@pytest.mark.parametrize("game_id", LISTED)
def test_where_a_games_places_are(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    sets = _places(flavor, config)
    opened = {info.key: info.open() for info in sets}
    assert [(i.key, i.noun, len(opened[i.key].entries)) for i in sets] == SETS[game_id]
    assert all(info.path.exists() and info.title for info in sets)
    maps = {"", *(info.key for info in _meta.list_maps(flavor, config))}
    for (key, number), (name, note, place, on, details) in KNOWN[game_id].items():
        [thing] = opened[key].read(number)
        assert isinstance(thing, Thing) and (thing.kind, thing.role) == (
            number,
            "place",
        )
        assert (thing.name, thing.note) == (name, note), (key, number)
        assert (thing.place, thing.map) == (place, on), (key, number)
        found = {name: thing.details.get(name) for name in details}
        assert found == details, (key, number)
    for placed in opened.values():  # a front end can show any of them on its map
        for line in placed.entries:
            assert all(thing.map in maps for thing in placed.read(line.index))


def test_serpent_isle_has_the_zones_its_scripts_ask_for(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u7si", workspace, monkeypatch)
    [zones] = _places(flavor, config)
    things = [zones.open().read(line.index)[0] for line in zones.open().entries]
    assert all(thing.name and thing.place and "id" in thing.details for thing in things)
    # Named as the game's own spell In Wis names them, each once.
    names = {int(thing.details["id"]): thing.name for thing in things}
    assert len(set(names.values())) == len(names)
    found = [names[number] for number in (13, 3, 8, 11, 17, 24, 25, 31)]
    assert found == [
        "Monitor", "Fawn", "Ice Plains", "Isles of the Mad Mage", "Temple of Discipline",
        "Spinebreaker Mountains", "Sunrise Isle", "Dream World",
    ]  # fmt: skip


def test_a_mods_map_may_be_another(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, base = _configured("u7bg", workspace, monkeypatch)
    for kind, count in (("mod", 0), ("exult-game", 0), ("exult", 3)):
        flavor = _meta.Flavor("u7bg", "x", "x", kind, base.install)  # type: ignore[arg-type]
        assert len(_places(flavor, config)) == count


@pytest.mark.parametrize(
    ("game_id", "gone", "left"),
    [
        ("u5laz", "../lazarus/resources/Lazarus.dsmap", []),
        ("uo", "multi.mul", ["facet:0"]),
        ("uo", "tiledata.mul", ["facet:0"]),
        ("uo", "../profile.json", ["houses"]),
        ("u9", "static/spaces.flx", ["zones", "roads"]),
        ("u9", "static/areas.flx", ["rooms", "roads"]),
        ("u9", "static/highway.dat", ["rooms", "zones"]),
    ],
)
def test_places_without_a_file(
    game_id: str,
    gone: str,
    left: list[str],
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    path = workspace / "game" / gone
    if game_id == "u9":
        [info] = [
            info for info in _places(flavor, config) if info.path.name == path.name
        ]
        path.write_bytes(b"\xff" * 5)
        with pytest.raises((TitanError, ValueError)):
            info.open()
    path.unlink()
    assert [info.key for info in _places(flavor, config)] == left


def test_lazarus_without_named_places(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _placed_install("u5laz", workspace, monkeypatch)
    [places] = _places(flavor, config)
    assert places.open().entries == ()


def test_zones_of_ultima_ix_without_the_names_of_monsters(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u9", workspace, monkeypatch)
    (workspace / "game" / "static" / "TYPENAME.FLX").unlink()
    zones = {info.key: info for info in _places(flavor, config)}["zones"]
    assert zones.open().read(1)[0].name == "Monsters: type 1, type 2"


def test_houses_are_drawn_from_their_pieces(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uo", workspace, monkeypatch)
    base = workspace / "game"
    art = {
        0x4000 + 1: _static_art(4, 4, 0x7C00),
        0x4000 + 2: _static_art(2, 6, 0x001F),
    }
    data = _mul({number: (pixels, 0) for number, pixels in art.items()}, 0x4000 + 8)
    (base / "artidx.mul").write_bytes(data[0])
    (base / "art.mul").write_bytes(data[1])
    sets = {info.key: info for info in _meta.list_pictures(flavor, config, "sprites")}
    [listed] = [info for info in _places(flavor, config) if info.key == "houses"]
    assert listed.pictures == "houses" and sets["houses"].noun == "house"
    houses = sets["houses"].open()
    assert [(p.index, p.name) for p in houses.pictures] == [
        (0, "Small ship, facing north"), (0x64, "Stone and plaster house"), (0x70, ""),
    ]  # fmt: skip
    [frame] = houses.frames(0x64)
    # Three tiles one way and two the other, each half a tile of 44 pixels from the next. The
    # sail's foot is 7 * 4 pixels above the line that the first tile ends at, 44 down.
    assert frame.image.size == (3 * 22 + 4, 5 * 22 - (44 - 7 * 4 - 6))
    colors = {color[:3] for _, color in frame.image.getcolors() if color[3]}  # type: ignore[union-attr]
    assert colors == {(255, 0, 0), (0, 0, 255)}
    (base / "art.mul").write_bytes(b"")
    with pytest.raises(InvalidDataError):
        sets["houses"].open().frames(0x64)


# -- the commands ----------------------------------------------------------------------------


def test_the_games_with_places_have_the_commands() -> None:
    root = typer.main.get_command(app)
    for game in _meta.GAMES:
        listed = game.id in LISTED or game.id == "akalabeth"
        assert _meta.has_placed(game.id, "places") == listed
        commands = root.commands[game.cli_group].commands
        path = _meta.placed_command(game.id, "places")
        assert (path is None) != ("placeset-export" in commands), game.id
        if path is None:
            continue
        assert path == (game.cli_group, "placeset-export")
        for name in ("list", "export"):
            params = {p.name: p for p in commands[f"placeset-{name}"].params}
            assert params["numbers"].opts == ["--places"] and "save" not in params
            info = _meta.command_meta(game.cli_group, f"placeset-{name}")
            assert info is not None and info.subject == "places"
            assert info.action == ("view" if name == "list" else name)
    assert set(LISTED) < set(GAMES)


@pytest.mark.parametrize("game_id", LISTED)
def test_the_listed_arguments_export_the_places(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)
    for info in _places(flavor, config):
        found = info.open()
        first = found.entries[0].index
        path = _meta.placed_command(game_id, "places")
        command = [*path, info.args["placed_map"], *_options(game_id)]  # type: ignore[misc]
        result = _run(config_path, *command, "--places", f"{first}", "--format", "json")
        assert result.exit_code == 0, result.output
        [file] = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        rows = json.loads(Path(file).read_text(encoding="utf-8"))
        assert rows == json.loads(json.dumps(list(thing_rows(found, [first]))))
        assert f"of {info.title} -> " in result.output


def test_places_as_text_and_a_table(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("uo", workspace, monkeypatch)
    result = _run(config, "uo", "placeset-list")
    assert "facet:0  Felucca; profile.json; Test shard" in result.output
    result = _run(config, "uo", "placeset-list", "facet:0")
    assert (
        "3 regions" in result.output
        and "Britain: town (Felucca, 39, 44, 0)" in result.output
    )
    out = ("-o", "regions.csv")
    assert _run(config, "uo", "placeset-export", "facet:0", *out).exit_code == 0
    with (workspace / "regions.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [(row["name"], row["x"], row["houses"]) for row in rows][:2] == [
        ("Britain", "39", "not allowed"),
        ("Field", "1", "allowed if its middle is outside"),
    ]
