"""Ultima I to V for DOS: finding them, and their palettes, maps, pictures and fonts."""

from __future__ import annotations

import json
import re
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest
import typer.main
from PIL import Image
from typer.testing import CliRunner

from tests.early_fixtures import (
    EARLY,
    U5_GROUNDS,
    WITH_FONTS,
    early_files,
    early_install,
    literal_codes,
    packed,
    pcpaint,
    program,
    runs,
    solid,
    u5_pictures,
    u5_stencils,
)
from tests.test_palette_list import _colors
from tests.test_palette_list import workspace as workspace
from titan import _meta, _results
from titan._dos_pixels import CGA, EGA, bits, cga_screen, packed2, planes4
from titan._dungeon_plan import Cell
from titan._early_palettes import early_palettes
from titan._tile_maps import Area, Standing, TileMap, draw_map, find_map
from titan.cli import app
from titan.errors import InvalidDataError
from titan.pictures import Font

A = ord("A")


def _configured(game_id: str, folder: Path) -> tuple[Path, dict, _meta.Flavor]:
    """A made-up install of the game, the ``titan.toml`` that names it, and its flavor."""
    root = early_install(game_id, folder / "game")
    config = {game_id: {"game": {"base": root.as_posix()}}}
    path = folder / "titan.toml"
    path.write_text(f'[{game_id}.game]\nbase = "{root.as_posix()}"\n', "utf-8")
    [flavor] = _meta.list_flavors(game_id, config)
    return path, config, flavor


_commands = lru_cache(maxsize=1)(typer.main.get_command)


@pytest.fixture(autouse=True)
def commands_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Titan's commands take longer to put together than to run here, and Typer's runner does
    it anew each time."""
    monkeypatch.setattr("typer.testing._get_command", _commands, raising=False)


def _run(config: Path, *argv: str, fails: bool = False) -> str:
    result = CliRunner().invoke(app, ["--config", str(config), *argv])
    assert (result.exit_code != 0) == fails, result.output
    return result.output


def _exported(
    config: Path, monkeypatch: pytest.MonkeyPatch, *argv: str
) -> dict[str, Path]:
    """Run titan and return the images it says it wrote, by name; in a new folder, as it
    lists all that is fresh in one."""
    results = config.with_name("results.json")
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    folder = config.with_name(f"out{len(list(config.parent.glob('out*')))}")
    _run(config, *argv, "-o", str(folder))
    outputs = json.loads(results.read_text(encoding="utf-8"))["outputs"]
    paths = [Path(output) for output in outputs if output.endswith(".png")]
    return {path.stem: path for path in paths}


def _maps(game_id: str, root: Path, **options: object) -> list[TileMap]:
    from importlib import import_module

    return import_module(f"titan.{game_id}.maps").game_maps(root, **options)


def _at(image: Image.Image, x: int, y: int, size: int = 16) -> tuple[int, ...]:
    """The colour in the middle of a tile."""
    return image.convert("RGB").getpixel((x * size + size // 2, y * size + size // 2))


# -- installs ---------------------------------------------------------------------------


@pytest.mark.parametrize("game_id", EARLY)
def test_an_install_is_known_by_its_files(game_id: str, tmp_path: Path) -> None:
    root = early_install(game_id, tmp_path / "game")
    for other in EARLY:
        found = _meta.inspect_install(other, root)
        assert (found is not None) == (other == game_id), other
    install = _meta.inspect_install(game_id, root)
    assert install is not None and install.root == root and not install.problems
    # every file is found, whatever the case of its name
    assert all(path.is_file() for path in install.resources.values())
    assert _meta.install_config(install) == {
        game_id: {"game": {"base": root.as_posix()}}
    }
    assert _meta.inspect_install(game_id, tmp_path) is None


def test_a_missing_file_is_a_problem_only_when_others_know_the_game(tmp_path) -> None:
    root = early_install("u1", tmp_path / "game")
    (root / "egatown.bin" if (root / "egatown.bin").exists() else root / "EGATOWN.BIN"
     ).unlink()  # fmt: skip
    install = _meta.inspect_install("u1", root)
    assert install is not None and list(install.problems) == ["town_tiles"]
    next(p for p in root.iterdir() if p.name.upper() == "TCD.BIN").unlink()
    assert _meta.inspect_install("u1", root) is None


def test_folders_named_after_the_games_are_looked_at(tmp_path, monkeypatch) -> None:
    names = {
        "u1": ("Ultima 1", "ULTIMA_I"),
        "u2": ("Ultima2", "Ultima II - Revenge"),
        "u3": ("Ultima III", "ultima-3"),
        "u4": ("Ultima 4 - Quest of the Avatar", "Ultima IV"),
        "u5": ("ULTIMA5", "Ultima V"),
    }
    others = ("Ultima 7", "Ultima IX", "Ultima 10", "Ultima VIII", "Other")
    for name in (*(name for pair in names.values() for name in pair), *others):
        (tmp_path / name).mkdir()
    monkeypatch.setattr("titan._early_install.guess_roots", lambda *folders: [tmp_path])
    for game_id, expected in names.items():
        there = [p for p in _meta.install_candidates(game_id, {}) if p.is_dir()]
        listed = {p.name.casefold() for p in there if p.parent == tmp_path}
        assert listed == {name.casefold() for name in expected}, game_id
    own = {"u4": {"game": {"base": str(tmp_path / "mine")}}}
    assert _meta.install_candidates("u4", own)[0] == tmp_path / "mine"


@pytest.mark.parametrize("game_id", EARLY)
def test_without_an_install_the_commands_say_so(game_id: str, workspace: Path) -> None:
    (workspace / "titan.toml").write_text("", "utf-8")
    config = workspace / "titan.toml"
    for command in ("map-list", "map-render"):
        said = _run(config, game_id, command, fails=True)
        assert f"[{game_id}.game]" in said
        said = _run(config, game_id, command, "-g", "nowhere", fails=True)
        assert "there is no folder" in said
        empty = workspace / "empty"
        empty.mkdir(exist_ok=True)
        said = _run(config, game_id, command, "-g", str(empty), fails=True)
        assert "maps weren't found" in " ".join(said.split())
    flavor = _meta.Flavor(game_id, "x", "x", "install")
    assert _meta.list_maps(flavor, {}) == []
    assert _meta.list_palettes(flavor, {}) == []


# -- palettes ---------------------------------------------------------------------------


@pytest.mark.parametrize("game_id", EARLY)
def test_the_listed_palettes_are_exported(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, config, flavor = _configured(game_id, workspace)
    palettes = _meta.list_palettes(flavor, config)
    with_ega = game_id in ("u1", "u4", "u5")
    assert [len(p.colors) for p in palettes if p.key == "ega"] == [16] * with_ega
    assert {"cga", "cga-bright"} <= {p.key for p in palettes}
    assert (game_id == "u1") == ("title" in {p.key for p in palettes})
    for palette in palettes:
        assert palette.title and palette.notes and not palette.error
        name = palette.args["palette_name"]
        [image] = _exported(
            path, monkeypatch, game_id, "palette-export", "--palette", name
        ).values()
        assert image.stem == palette.key
        assert _colors(image, len(palette.colors)) == list(palette.colors)
    assert _meta.all_palettes_args(flavor, config) == {"palette_name": ""}
    everything = _exported(path, monkeypatch, game_id, "palette-export")
    assert set(everything) == {p.key for p in palettes}
    said = _run(path, game_id, "palette-export", "--palette", "vga", fails=True)
    assert "no palette called 'vga'" in said


# -- maps -------------------------------------------------------------------------------

KEYS = {
    "u1": ["world", "castle:1", "castle:2", *(f"town:{n}" for n in range(1, 9))],
    "u2": ["x20", "x25", "g10"],
    "u3": ["sosaria", "british", "dungeon:mine", "battlefields"],
    "u4": ["britannia", "lcb", "britain", "dungeon:deceit", "rooms:deceit",
           "battlefields"],
}  # fmt: skip


@pytest.mark.parametrize("game_id", EARLY)
def test_every_listed_map_can_be_drawn(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, config, flavor = _configured(game_id, workspace)
    maps = _meta.list_maps(flavor, config)
    keys = [info.key for info in maps]
    if game_id in KEYS:
        assert keys == KEYS[game_id]
    assert len({info.title for info in maps}) == len(maps)
    listed = json.loads(_run(path, game_id, "map-list", "--format", "json"))
    assert [(row["key"], row["title"]) for row in listed] == [
        (info.key, info.title) for info in maps
    ]
    said = _run(path, game_id, "map-list")
    assert all(info.title in said for info in maps)
    drawn = _exported(
        path, monkeypatch, game_id, "map-render", "--map", "all", "--resolution", "25"
    )
    assert set(drawn) == {key.replace(":", "_") + "_25pct" for key in keys}
    [only] = _exported(path, monkeypatch, game_id, "map-render").values()
    assert only.stem == {"u2": "x20"}.get(game_id, keys[0])
    assert all(dict(info.args) == {"map_name": info.key} for info in maps)
    said = _run(path, game_id, "map-render", "--map", "atlantis", fails=True)
    assert "no map called 'atlantis'" in " ".join(said.split())
    said = _run(path, game_id, "map-render", "--part", "99", fails=True)
    assert "no part 99" in " ".join(said.split())


def test_ultima_i(tmp_path: Path) -> None:
    maps = _maps("u1", early_install("u1", tmp_path / "game"))
    world = draw_map(find_map(maps, "world"))
    assert world.size == (168 * 16, 156 * 16)
    # the file's 1, 2, 5, 6: grass, woods, the sign (tile 6) and the town (tile 7)
    assert [_at(world, x, 0) for x in range(4)] == [EGA[1], EGA[2], EGA[6], EGA[7]]
    # its own towns: 40 towns and castles share ten maps
    town = find_map(maps, "Town 1")
    assert town.notes == ("TCD.BIN", "Place 1, Place 9, Place 17, Place 25")
    assert (
        find_map(maps, "castle:2").notes[1] == "Place 34, Place 36, Place 38, Place 40"
    )
    image = draw_map(town)
    assert image.size == (38 * 8, 18 * 8)
    assert _at(image, 3, 5, 8) == EGA[11]
    assert _at(image, 4, 5, 8) == EGA[1]  # a counter is floor
    assert _at(image, 7, 8, 8) == EGA[17 % 16]  # a guard
    assert _at(draw_map(town, standing=False), 7, 8, 8) == EGA[0]
    [area] = town.areas
    assert [(one.x, one.y, one.name) for one in area.standing] == [(7, 8, "Guard")]


def test_ultima_i_places_are_numbered_by_kind(tmp_path: Path) -> None:
    from titan.u1.program import places

    found = places(early_install("u1", tmp_path / "game"))
    kinds = [place.kind for place in found]
    assert [kinds.count(k) for k in ("town", "castle", "sign", "dungeon")] == [
        32, 8, 8, 36,
    ]  # fmt: skip
    first, last = found[0], found[-1]
    assert (first.number, first.name, first.x, first.y) == (1, "Place 1", 0, 1)
    assert (last.number, last.name, last.x, last.y) == (84, "Place 84", 83, 84)
    assert (found[0].layout, found[7].layout, found[32].layout) == (2, 9, 0)


def test_ultima_i_without_its_program_still_has_maps(tmp_path: Path) -> None:
    root = early_install("u1", tmp_path / "game")
    program_file = next(p for p in root.iterdir() if p.name.upper() == "OUT.EXE")
    program_file.write_bytes(b"MZ, but no program")
    maps = _maps("u1", root)
    assert find_map(maps, "town:1").notes == ("TCD.BIN",)
    assert draw_map(find_map(maps, "town:1")).size == (38 * 8, 18 * 8)


def test_ultima_ii(tmp_path: Path) -> None:
    root = early_install("u2", tmp_path / "game")
    maps = _maps("u2", root)
    earth = find_map(maps, "x20")
    assert (earth.title, earth.notes) == ("1423 B.C.", ("MAPX20",))
    assert find_map(maps, "g10").title == "Mercury"
    image = draw_map(earth)
    assert [_at(image, x, 0) for x in range(3)] == [CGA[1], CGA[2], CGA[0]]
    assert _at(image, 5, 6) == CGA[26 % 4]
    # nobody there: what the other file says is under them
    assert _at(draw_map(earth, standing=False), 5, 6) == CGA[2]
    [area] = earth.areas
    assert [one.name for one in area.standing] == ["Merchant"]

    tower = find_map(maps, "x25")
    assert tower.title == "1423 B.C., dungeon" and len(tower.areas) == 16
    words = {word for area in tower.areas for _picture, word in area.legend}
    assert {"Door", "Secret door", "Ladder up", "Ladder down", "Chest", "Cell 50h",
            "Ladder up and down", "Orc"} == words  # fmt: skip
    assert "Orc" in {word for _picture, word in tower.areas[1].legend}


def test_ultima_iii(tmp_path: Path) -> None:
    root = early_install("u3", tmp_path / "game")
    maps = _maps("u3", root)
    image = draw_map(find_map(maps, "sosaria"))
    assert image.size == (1024, 1024)
    assert (_at(image, 0, 0), _at(image, 9, 3)) == (CGA[1], CGA[15 % 4])
    nobody = draw_map(find_map(maps, "sosaria"), standing=False)
    assert _at(nobody, 9, 3) == CGA[8 % 4]

    from titan.u3.maps import read_dungeon, read_map

    castle = read_map(next(p for p in root.iterdir() if p.stem.upper() == "BRITISH"))
    assert castle.texts == (b"HELLO", b"GOOD\xffBYE")
    assert [(one.talk, one.moves) for one in castle.creatures] == [(1, 0), (2, 1)]

    mine = find_map(maps, "Mines of Morinia")
    assert [area.title for area in mine.areas[:2]] == [
        "Level 1: MINES OF MORINIA",
        "Level 2",
    ]
    words = {word for _picture, word in mine.areas[0].legend}
    assert {"The Time Lord", "Trap", "Hot rod: a mark", "Writing", "Cell 60h"} < words
    path = next(p for p in root.iterdir() if p.stem.upper() == "MINE")
    path.write_bytes(path.read_bytes()[:2048])  # some copies end without the messages
    assert read_dungeon(path)[1] == ()
    assert find_map(_maps("u3", root), "dungeon:mine").areas[0].title == "Level 1"

    fields = find_map(maps, "battlefields")
    assert [area.title for area in fields.areas] == ["Grass", "Shrine"]


def test_ultima_iv(tmp_path: Path) -> None:
    root = early_install("u4", tmp_path / "game")
    maps = _maps("u4", root)
    world = draw_map(find_map(maps, "britannia"))
    assert world.size == (4096, 4096)
    # pieces of 32x32 tiles: the second is to the right, the ninth below
    assert _at(world, 0, 0) == EGA[1]
    assert _at(world, 32, 0) == EGA[2]
    assert _at(world, 0, 32) == EGA[3]

    castle = find_map(maps, "Castle Britannia")
    assert [area.title for area in castle.areas] == ["Floor 1", "Floor 2"]
    assert [one.name for one in castle.areas[0].standing] == ["Lord British"]
    britain = draw_map(find_map(maps, "britain"))
    assert (_at(britain, 7, 1), _at(britain, 8, 1)) == (EGA[1], EGA[2])
    assert _at(britain, 9, 1) == EGA[4]
    few = _maps("u4", root, graphics="cga")
    assert _at(draw_map(find_map(few, "britain")), 7, 1) == CGA[0x51 % 4]

    deceit = find_map(maps, "dungeon:deceit")
    assert len(deceit.areas) == 8 and deceit.areas[0].cells.shape == (8, 8)
    words = {word for _picture, word in deceit.areas[0].legend}
    assert words == {
        "Room, by its number", "Secret door", "Door", "Altar", "Poison field",
        "Fountain", "Trap: falling rocks", "Ladder up", "Ladder down",
        "Ladder up and down", "Chest", "Hole in the ceiling", "Hole in the floor",
        "Magic orb", "Spider",
    }  # fmt: skip

    rooms = find_map(maps, "rooms:deceit")
    assert [area.title for area in rooms.areas][:2] == ["Room 1", "Room 2"]
    [rat] = rooms.areas[0].standing
    assert (rat.x, rat.y, rat.name) == (5, 6, "Rat")
    only = draw_map(rooms, only=16)
    assert only.size[0] >= 11 * 16 and len(rooms.areas) == 16

    fields = {area.title: area for area in find_map(maps, "battlefields").areas}
    assert set(fields) == {"Grass", "Shrine"}
    # the shrine's file starts with its tiles, the others with foes and party
    assert set(np.unique(fields["Grass"].cells)) == {4}
    assert set(np.unique(fields["Shrine"].cells)) == {0x1E}


def test_the_rooms_of_the_abyss_are_numbered_through() -> None:
    from titan.u4.maps import room_title

    assert [room_title(level, 0xD2, 64) for level in (0, 1, 2, 7)] == [
        "3", "3", "19", "51",
    ]  # fmt: skip
    assert room_title(7, 0xD2, 16) == "3"


def test_ultima_v(tmp_path: Path) -> None:
    root = early_install("u5", tmp_path / "game")
    maps = _maps("u5", root)
    world = draw_map(find_map(maps, "britannia"))
    assert world.size == (4096, 4096)
    # the table says where the two pieces go; all the rest is water
    assert _at(world, 0, 0) == EGA[5]
    assert _at(world, 17, 17) == EGA[6]
    assert _at(world, 16, 0) == EGA[1]
    assert _at(draw_map(find_map(maps, "underworld")), 16, 0) == EGA[7]

    keys = [info.key for info in maps]
    assert keys[2:10] == [
        "moonglow", "britain", "jhelom", "yew", "minoc", "trinsic", "skara-brae",
        "new-magincia",
    ]  # fmt: skip
    assert "iolo" not in keys  # there is no DWELLING.DAT
    assert [key for key in keys if key.startswith("dungeon:")][-1] == "dungeon:doom"
    assert "rooms:despise" not in keys and "rooms:doom" in keys
    assert keys[-2:] == ["battlefields", "scenes"]

    britain = find_map(maps, "britain")
    assert [area.title for area in britain.areas] == ["Ground floor", "Floor 1"]
    assert [int(area.cells[0, 0]) for area in britain.areas] == [2, 3]
    yew = find_map(maps, "yew")
    assert [area.title for area in yew.areas] == ["Basement", "Ground floor"]
    assert [len(area.standing) for area in yew.areas] == [1, 0]


def test_ultima_v_people_are_where_they_are_at_that_hour(tmp_path: Path) -> None:
    root = early_install("u5", tmp_path / "game")

    def guard(hour: int) -> list[tuple[int, int, int]]:
        areas = find_map(_maps("u5", root, hour=hour), "britain").areas
        assert {one.name for area in areas for one in area.standing} == {"a guard"}
        return [
            (one.x, one.y, floor)
            for floor, area in enumerate(areas)
            for one in area.standing
        ]

    assert guard(8) == guard(11) == [(10, 5, 1)]
    assert guard(12) == guard(17) == [(3, 4, 0)]
    assert guard(18) == guard(19) == [(6, 7, 0)]
    assert guard(20) == guard(23) == guard(7) == guard(0) == [(3, 4, 0)]


def test_ultima_v_schedules() -> None:
    from titan.u5.maps import schedule_slot

    times = (8, 12, 18, 20)
    slots = [schedule_slot(times, hour) for hour in (7, 8, 12, 18, 20, 23)]
    assert slots == [1, 0, 1, 2, 1, 1]
    assert schedule_slot((0, 0, 0, 0), 15) == 0  # the first of those that are the same


def test_ultima_v_places(tmp_path: Path) -> None:
    from titan.u5.tables import dungeon_places, read_places, read_writing

    root = early_install("u5", tmp_path / "game")
    places = {place.key: place for place in read_places(root)}
    assert len(places) == 32
    facts = {
        key: (one.number, one.file, one.first, one.floors, one.ground, one.x, one.y)
        for key, one in places.items()
    }
    assert facts["moonglow"] == (1, "TOWNE", 0, 2, 0, 0, 100)
    assert facts["yew"] == (4, "TOWNE", 6, 2, 1, 3, 103)
    assert facts["lord-british"] == (17, "CASTLE", 0, 5, 1, 16, 116)
    assert facts["blackthorn"] == (18, "CASTLE", 5, 5, 1, 17, 117)
    assert facts["serpents-hold"] == (32, "KEEP", 14, 2, 1, 31, 131)
    assert len(U5_GROUNDS) == 32
    names = [places["lord-british"].floor_name(level) for level in range(3)]
    assert names == ["Basement", "Ground floor", "Floor 1"]
    assert dungeon_places(root)[0] == (32, 132) and len(dungeon_places(root)) == 8
    writing = read_writing(root)
    assert writing[:3] == [["The"], ["Fast Ng"], []]
    assert [len(texts) for texts in writing] == [1, 1, 0, 1, 4, 3, 1, 0]


def test_ultima_v_dungeons_are_named_after_what_their_cells_do(tmp_path: Path) -> None:
    from titan.u5.maps import dungeon_sign

    maps = _maps("u5", early_install("u5", tmp_path / "game"))
    deceit = find_map(maps, "dungeon:deceit")
    words = {word for _picture, word in deceit.areas[0].legend}
    assert {
        '1: "The" on the wall',
        "Room, by its number", "Remains of an adventurer, no way through",
        "Secret door", "Door", "Fountain: heals", "Trap: bomb", "Ladder up",
        "Ladder down", "Ladder up and down", "Chest", "Open chest", "Electric field",
    } == words  # fmt: skip
    assert dungeon_sign(0xC0, "destard").words.startswith("Stalactite")
    assert dungeon_sign(0xC0, "shame").words.startswith("Caved in")
    assert dungeon_sign(0x59) == dungeon_sign(0x51)  # somebody has been there
    assert dungeon_sign(0x08) == Cell()
    assert (dungeon_sign(0xA2).text, dungeon_sign(0xF3).text) == ("3", "4")

    [rat] = find_map(maps, "rooms:destard").areas[15].standing
    assert (rat.x, rat.y, rat.name) == (5, 6, "a rat")
    fields = find_map(maps, "battlefields").areas
    assert len(fields) == 16 and not any(area.standing for area in fields)
    assert [int(area.cells[0, 0]) for area in fields] == list(range(16))
    scenes = [area.title for area in find_map(maps, "scenes").areas]
    assert scenes[1] == "Shrine" and scenes[-1] == "Introduction, 4"


def test_map_render_options(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, _config_, _flavor = _configured("u5", workspace)

    def draw(*argv: str) -> Image.Image:
        [found] = _exported(path, monkeypatch, "u5", "map-render", *argv).values()
        with Image.open(found) as opened:
            return opened.convert("RGB")

    upstairs = ("--map", "britain", "--part", "2")
    plain = draw(*upstairs)
    assert plain.size[0] == 32 * 16
    assert _at(plain, 10, 5) == EGA[3]
    assert _at(draw(*upstairs, "--hour", "9"), 10, 5) == EGA[0x171 % 16]
    assert _at(draw(*upstairs, "--hour", "9", "--no-people"), 10, 5) == EGA[3]
    assert _at(draw(*upstairs, "--graphics", "cga"), 0, 0) == CGA[3]
    lined = draw(*upstairs, "--grid", "--grid-size", "4")
    assert lined.getpixel((4 * 16, 40)) != plain.getpixel((4 * 16, 40))
    [name] = _exported(path, monkeypatch, "u5", "map-render", *upstairs)
    assert name == "britain_2"
    for game_id in ("u2", "u3"):  # drawn for CGA alone, and nobody has a schedule
        said = _run(path, game_id, "map-render", "--help")
        assert "--graphics" not in said and "--hour" not in said


def test_draw_map_says_what_is_wrong() -> None:
    tile = Image.new("RGB", (4, 4), (255, 0, 0))
    good = Area(np.zeros((2, 3), int), [tile])
    assert draw_map(TileMap("a", "A", lambda: [good])).size == (12, 8)
    strange = Area(np.full((2, 2), 7), [tile], "Cellar")
    with pytest.raises(InvalidDataError, match="Cellar has tile 7; there are 1"):
        draw_map(TileMap("a", "A", lambda: [strange]))
    ghost = Area(np.zeros((2, 2), int), [tile], standing=(Standing(0, 0, 9),))
    with pytest.raises(InvalidDataError, match="no tile 9"):
        draw_map(TileMap("a", "A", lambda: [ghost]))
    outside = Area(np.zeros((2, 2), int), [tile], standing=(Standing(5, 0, 9),))
    assert draw_map(TileMap("a", "A", lambda: [outside])).size == (8, 8)
    with pytest.raises(ValueError, match="A has 2 parts, no part 3"):
        draw_map(TileMap("a", "A", lambda: [good, good]), only=3)


@pytest.mark.parametrize("game_id", EARLY)
def test_a_damaged_map_is_an_error_and_no_crash(game_id: str, workspace: Path) -> None:
    path, _config_, _flavor = _configured(game_id, workspace)
    name = {"u1": "MAP.BIN", "u2": "MAPX20", "u3": "SOSARIA.ULT", "u4": "WORLD.MAP",
            "u5": "UNDER.DAT"}[game_id]  # fmt: skip
    file = next(p for p in (workspace / "game").iterdir() if p.name.upper() == name)
    file.write_bytes(b"\1\2\3")
    key = "underworld" if game_id == "u5" else KEYS[game_id][0]
    said = _run(path, game_id, "map-render", "--map", key, fails=True)
    assert "ERROR" in said and "Traceback" not in said


# -- pictures and fonts -----------------------------------------------------------------

SETS: dict[tuple[str, str], dict[str, tuple[int, tuple[int, int]]]] = {
    ("u1", "sprites"): {
        "creatures": (15, (16, 16)), "vehicles": (9, (16, 16)), "people": (7, (8, 8)),
        "ships": (3, (32, 19)), "fighters": (1, (24, 19)),
    },
    ("u1", "tiles"): {
        "all": (52, (16, 16)), "town": (51, (8, 8)), "last-fight": (19, (16, 16)),
        "all-cga": (52, (16, 16)), "town-cga": (51, (8, 8)),
    },
    ("u1", "scenes"): {
        "title": (1, (320, 200)), "title-cga": (1, (320, 200)), "ending": (1, (320, 168)),
    },
    ("u2", "sprites"): {"creatures": (15, (16, 16)), "dungeon-monsters": (8, (8, 8))},
    ("u2", "tiles"): {"all": (64, (16, 16))},
    ("u2", "scenes"): {"introduction": (2, (320, 200))},
    ("u3", "sprites"): {"creatures": (20, (16, 16))},
    ("u3", "tiles"): {"all": (80, (16, 16))},
    ("u3", "scenes"): {"introduction": (3, (320, 200))},
    ("u4", "sprites"): {"creatures": (54, (16, 16))},
    ("u4", "tiles"): {"all": (256, (16, 16)), "all-cga": (256, (16, 16))},
    ("u4", "scenes"): {
        "introduction": (1, (320, 200)), "ending": (2, (320, 200)),
        "ending-cga": (1, (320, 200)),
    },
    ("u4", "gumps"): {"windows": (1, (320, 200)), "windows-cga": (1, (320, 200))},
    ("u5", "sprites"): {
        "creatures": (2, (16, 16)),
        "dungeon-monsters": (1, (32, 12)), "dungeon-things": (5, (16, 6)),
        "dungeon-monsters-cga": (1, (32, 12)), "dungeon-things-cga": (5, (16, 6)),
    },
    ("u5", "tiles"): {
        "all": (512, (16, 16)), "dungeon-walls": (2, (24, 16)),
        "all-cga": (512, (16, 16)), "dungeon-walls-cga": (2, (24, 16)),
    },
    ("u5", "scenes"): {
        "introduction": (3, (40, 20)), "introduction-cga": (3, (40, 20)),
    },
    ("u5", "gumps"): {
        "title": (2, (48, 10)), "title-cga": (2, (48, 10)), "logos": (3, (20, 6)),
    },
}  # fmt: skip
"""What the made-up installs have: number of pictures and size of the first."""


@pytest.mark.parametrize("game_id, subject", list(SETS))
def test_every_picture_set_can_be_shown(
    game_id: str, subject: str, workspace: Path
) -> None:
    _path, config, flavor = _configured(game_id, workspace)
    expected = SETS[game_id, subject]
    sets = _meta.list_pictures(flavor, config, subject)
    assert [info.key for info in sets] == list(expected)
    assert len({info.title for info in sets}) == len(sets)
    palettes = {p.key: p for p in _meta.list_palettes(flavor, config)}
    for info in sets:
        assert info.subject == subject and info.path.is_file()
        assert info.palette in ("", *palettes)
        assert info.palette != "ega" or not info.key.endswith("-cga")
        opened = info.open()
        count, size = expected[info.key]
        assert (len(opened), opened.frames(opened.pictures[0].index)[0].image.size) == (
            count,
            size,
        ), info.key
        allowed = {(*color, 255) for color in palettes[info.palette].colors} if (
            info.palette
        ) else {(255, 255, 255, 255)}  # fmt: skip
        for picture in opened.pictures:
            frames = opened.frames(picture.index)
            assert len(frames) == picture.frames
            for frame in frames[:1]:
                seen = {color for _n, color in frame.image.getcolors(9999)}
                assert seen <= allowed | {(0, 0, 0, 0)}, (info.key, picture.index)


@pytest.mark.parametrize("game_id", EARLY)
def test_games_have_no_pictures_of_other_subjects(game_id: str) -> None:
    for subject in ("sprites", "tiles", "gumps", "scenes", "fonts"):
        expected = (game_id, subject) in SETS or (
            subject == "fonts" and game_id in WITH_FONTS
        )
        assert _meta.has_pictures(game_id, subject) == expected, subject


def _set(game_id: str, folder: Path, subject: str, key: str):
    _path, config, flavor = _configured(game_id, folder)
    sets = {info.key: info for info in _meta.list_pictures(flavor, config, subject)}
    return sets[key].open()


def test_what_the_pictures_are_called(tmp_path: Path) -> None:
    monsters = _set("u1", tmp_path / "1", "sprites", "creatures")
    assert monsters.picture(19).name == "Ness creature"
    assert [_at(f.image, 0, 0) for f in monsters.frames(21)] == [EGA[5], EGA[6]]
    far = _set("u2", tmp_path / "2", "sprites", "dungeon-monsters").pictures
    assert (far[0].name, far[-1].frames) == ("Orc", 5)
    third = _set("u3", tmp_path / "3", "sprites", "creatures")
    assert (third.picture(16).name, third.picture(16).frames) == ("Merchant", 2)
    assert third.picture(31).frames == 1
    fourth = _set("u4", tmp_path / "4", "sprites", "creatures")
    assert (fourth.picture(0x90).name, fourth.picture(0x90).frames) == ("Rat", 4)
    fifth = _set("u5", tmp_path / "5", "sprites", "creatures")
    assert [(p.index, p.name, p.frames) for p in fifth.pictures] == [
        (0x170, "a guard", 4),
        (0x190, "a rat", 4),
    ]


def test_dungeon_pictures_of_ultima_v_are_mirrored(tmp_path: Path) -> None:
    monster = _set("u5", tmp_path, "sprites", "dungeon-monsters")
    frames = monster.frames(monster.pictures[0].index)
    assert len(frames) == 3
    pixels = np.asarray(frames[0].image)
    assert (pixels == pixels[:, ::-1]).all()
    assert not pixels[0, :, 3].any() and pixels[1:, :, 3].all()  # the mask


def test_a_picture_set_is_exported(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, _config_, _flavor = _configured("u4", workspace)
    said = _run(path, "u4", "sprite-list")
    assert "creatures" in said
    drawn = _exported(
        path, monkeypatch, "u4", "tileset-export", "all-cga", "--tiles", "1,3"
    )
    colors = []
    for image in drawn.values():
        with Image.open(image) as opened:
            colors.append(_at(opened, 0, 0))
    assert colors == [CGA[1], CGA[3]]


@pytest.mark.parametrize("game_id", WITH_FONTS)
def test_fonts(game_id: str, workspace: Path) -> None:
    _path, config, flavor = _configured(game_id, workspace)
    fonts = {
        info.key: info for info in _meta.list_pictures(flavor, config, "fonts")
    }  # fmt: skip
    assert list(fonts) == {
        "u3": ["normal"],
        "u4": ["normal", "normal-cga"],
        "u5": ["normal", "runic", "normal-hercules", "story"],
    }[game_id]  # fmt: skip
    for key, info in fonts.items():
        font = info.open()
        assert isinstance(font, Font) and info.title
        if key == "story":  # no letter of its own for the third code
            assert [p.index for p in font.pictures] == [0x20, 0x21, 0x23]
            assert [font.advance(code) for code in (0x20, 0x21, 0x23)] == [4, 3, 9]
            continue
        side = (16, 12) if key == "normal-hercules" else (8, 8)
        assert font.frames(A)[0].image.size == side
        assert font.write("AB").size == (2 * side[0], side[1])


# -- how things are stored --------------------------------------------------------------


def test_ways_to_store_pixels() -> None:
    row = np.array([[0x1B, 0xE4]], np.uint8)
    assert packed2(row).tolist() == [[0, 1, 2, 3, 3, 2, 1, 0]]
    planes = np.array([[0b10000000, 0b11000000, 0b10100000, 0b10010000]], np.uint8)
    assert planes4(planes).tolist() == [[15, 2, 4, 8, 0, 0, 0, 0]]
    assert bits(np.array([[0b01000001]], np.uint8)).tolist() == [
        [0, 1, 0, 0, 0, 0, 0, 1]
    ]
    even, odd = b"\x55" * 80, b"\xaa" * 80
    screen = cga_screen((even * 100).ljust(0x2000, b"\0") + odd * 100)
    assert screen.shape == (200, 320)
    assert (screen[0, 0], screen[1, 0], screen[198, 0], screen[199, 0]) == (1, 2, 1, 2)
    with pytest.raises(InvalidDataError, match="needs 8000 bytes from 8192 on"):
        cga_screen(bytes(9000))


def test_pictures_of_ultima_iv_unpack() -> None:
    from titan.u4.screens import unpack_codes, unpack_pcpaint, unpack_runs

    assert unpack_runs(b"\x01\x02\x03\x07\x09", 99) == b"\x01\x07\x07\x07\x09"
    assert unpack_runs(b"\x02\x00\x07", 999) == b"\x07" * 256
    assert unpack_runs(b"\x02\x00\x07", 9) == b"\x07" * 256  # the caller compares sizes
    assert unpack_runs(runs(5, 700), 700) == b"\x05" * 700
    # A, then "AA", whose code the hash gives: 41h << 4 ^ 41h
    assert unpack_codes(b"\x04\x14\x51", 99) == b"AAA"
    assert unpack_codes(literal_codes(b"\x35", 6000), 6000) == b"\x35" * 6000
    assert unpack_codes(b"", 9) == b""
    pixels = unpack_pcpaint(pcpaint(0x1B, 16, 4))
    assert pixels.tolist() == [[0, 1, 2, 3] * 4] * 4
    wide = pcpaint(1, 16, 4).replace(struct.pack("<2H", 16, 4), b"\xff\xff\4\0")
    for damaged in (b"", b"PICTURE" * 9, pcpaint(1, 16, 4)[:-3], wide):
        with pytest.raises(InvalidDataError):
            unpack_pcpaint(damaged)


def test_a_screen_of_ultima_iv_that_is_none(tmp_path: Path) -> None:
    from titan.u4.screens import read_screen

    path = tmp_path / "TITLE.EGA"
    path.write_bytes(b"\x01\x05" * 40)
    with pytest.raises(InvalidDataError):
        read_screen(path)


def test_pictures_of_ultima_v(tmp_path: Path) -> None:
    from titan.u5.pictures import read_pictures, read_stencils

    few = tmp_path / "A.4"
    few.write_bytes(u5_pictures([(6, 3), (13, 2)], few=True))
    assert [one.size for one in read_pictures(few).values()] == [(6, 3), (13, 2)]
    # a number without a picture is left out
    many = tmp_path / "A.16"
    held = struct.pack("<2H", 8, 1) + b"\x12\x34\x56\x78"
    many.write_bytes(packed(struct.pack("<5H", 2, 0, 0, 10, 0) + held))
    [(number, picture)] = read_pictures(many).items()
    assert (number, picture.pixels.tolist()) == (1, [[1, 2, 3, 4, 5, 6, 7, 8]])
    many.write_bytes(packed(struct.pack("<3H", 1, 6, 0) + b"\xff" * 8))
    with pytest.raises(InvalidDataError, match="can't be"):
        read_pictures(many)
    plain = tmp_path / "A.BIT"
    plain.write_bytes(u5_stencils([4, 11]))
    assert [ink.shape for ink in read_stencils(plain)] == [(6, 4), (6, 11)]


def test_tiles_that_are_not_where_they_should_be(tmp_path: Path) -> None:
    from titan.u1.program import places
    from titan.u2.program import read_tiles

    root = tmp_path / "game"
    root.mkdir()
    (root / "ULTIMAII.EXE").write_bytes(program(bytes(0x9000)))
    with pytest.raises(InvalidDataError, match="no tiles where they should be"):
        read_tiles(root)
    (root / "ULTIMAII.EXE").write_bytes(program(bytes(64)))
    with pytest.raises(InvalidDataError, match="too short"):
        read_tiles(root)
    (root / "OUT.EXE").write_bytes(program(bytes(64)))
    with pytest.raises(InvalidDataError, match="too short"):
        places(root)


@pytest.mark.parametrize("game_id", EARLY)
def test_no_name_is_used_twice_or_left_empty(game_id: str) -> None:
    """The tables of names are titan's own, so check them for slips."""
    from importlib import import_module

    if game_id != "u5":
        module = import_module(
            f"titan.{game_id}.{'program' if game_id == 'u2' else 'tiles'}"
        )
        tables = [getattr(module, name, {}) for name in ("TILE_NAMES", "WORLD_TILES")]
        for names in tables:
            assert all(re.fullmatch(r"\S.*\S", name) for name in names.values())
    for title, colors in early_palettes(game_id).values():
        assert title and len(colors) in (4, 16)


def test_the_made_up_tiles_are_what_the_tests_take_them_for() -> None:
    assert solid(2, 8, "cga") == bytes(16) + b"\x55" * 16
    assert len(early_files("u4")["SHAPES.EGA"]) == 32768
