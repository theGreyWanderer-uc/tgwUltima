"""Akalabeth for DOS: its program, the world and dungeons it makes, and what titan lists of
them."""

from __future__ import annotations

import csv
import json
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest
import typer.main
from PIL import Image
from typer.testing import CliRunner

from tests.akalabeth_fixtures import (
    LISTS,
    MONSTERS,
    OBJECTS,
    TEXTS,
    akalabeth_files,
    akalabeth_install,
    datafile,
    image,
    player,
    squeezed,
    wrapped,
)
from tests.early_fixtures import EARLY, early_install
from tests.test_palette_list import _colors
from tests.test_palette_list import workspace as workspace
from titan import _meta, _results
from titan._dos_pixels import EGA, VGA
from titan.akalabeth import land
from titan.akalabeth.datafile import Datafile, count_objects, unpacked
from titan.akalabeth.drawings import (
    Drawings,
    Line,
    box_of,
    canvas,
    fitted,
    read_drawings,
)
from titan.akalabeth.land import Land, Square, make_level, make_world
from titan.akalabeth.machine import Machine
from titan.akalabeth.program import read_program, unpack_program
from titan.akalabeth.program import unpacked as unpacked_piece
from titan.akalabeth.saves import lucky_number, read_player
from titan.archives import content_label, identify, open_archive
from titan.cli import app
from titan.errors import InvalidDataError, UnsupportedError

GAME = "akalabeth"
CYAN, YELLOW = VGA[11], VGA[14]
SQUARE = (58, 52)


@pytest.fixture
def game(tmp_path: Path) -> Path:
    return akalabeth_install(tmp_path / "game")


def _configured(root: Path) -> tuple[Path, dict, _meta.Flavor]:
    """The ``titan.toml`` that names the install, and its flavor."""
    config = {GAME: {"game": {"base": root.as_posix()}}}
    path = root.parent / "titan.toml"
    path.write_text(f'[{GAME}.game]\nbase = "{root.as_posix()}"\n', "utf-8")
    [flavor] = _meta.list_flavors(GAME, config)
    return path, config, flavor


_commands = lru_cache(maxsize=1)(typer.main.get_command)


@pytest.fixture(autouse=True)
def commands_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("typer.testing._get_command", _commands, raising=False)


def _run(config: Path, *argv: str, fails: bool = False) -> str:
    result = CliRunner().invoke(app, ["--config", str(config), GAME, *argv])
    assert (result.exit_code != 0) == fails, result.output
    return " ".join(result.output.split())


def _drawn(
    config: Path, monkeypatch: pytest.MonkeyPatch, *argv: str
) -> dict[str, Image.Image]:
    """The images that a command says it wrote, by name; each time in a new folder."""
    results = config.with_name("results.json")
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    folder = config.with_name(f"out{len(list(config.parent.glob('out*')))}")
    _run(config, *argv, "-o", str(folder))
    outputs = json.loads(results.read_text(encoding="utf-8"))["outputs"]
    return {
        Path(output).stem: Image.open(output).convert("RGB")
        for output in outputs
        if output.endswith(".png")
    }


def _save(root: Path, data: bytes, folder: str = "") -> Path:
    path = root / folder / "PLAYER.U0"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return path


# -- installs ---------------------------------------------------------------------------


def test_an_install_is_known_by_its_files(game: Path, tmp_path: Path) -> None:
    install = _meta.inspect_install(GAME, game)
    assert install is not None and install.root == game and not install.problems
    assert all(path.is_file() for path in install.resources.values())
    assert _meta.install_config(install) == {GAME: {"game": {"base": game.as_posix()}}}
    for other in EARLY:
        assert _meta.inspect_install(other, game) is None
        root = early_install(other, tmp_path / other)
        assert _meta.inspect_install(GAME, root) is None
    (game / "shop.mid").unlink()
    install = _meta.inspect_install(GAME, game)
    assert install is not None and list(install.problems) == ["music_shop"]
    (game / "ak.dat").unlink()
    assert _meta.inspect_install(GAME, game) is None


def test_folders_named_after_the_game_are_looked_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("Akalabeth - World of Doom", "my akalabeth", "Ultima 0", "Ultima I"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr("titan._early_install.guess_roots", lambda *folders: [tmp_path])
    there = {p.name for p in _meta.install_candidates(GAME, {}) if p.is_dir()}
    assert there == {"Akalabeth - World of Doom", "my akalabeth"}


# -- the program ------------------------------------------------------------------------


def test_the_program_is_unpacked_piece_by_piece() -> None:
    raw, _ = image()
    assert unpack_program(wrapped(raw)) == raw
    # A piece that packing makes no smaller is there as it is.
    noise = np.random.default_rng(1).integers(0, 256, 5000, np.uint8).tobytes()
    assert noise[:4096] in wrapped(noise)
    assert unpack_program(wrapped(noise)) == noise
    for data in (b"ab" * 2048, bytes(4096), b"x", noise[:900] * 4):
        packed = squeezed(data)
        assert unpacked_piece(packed, len(data)) == (data, len(packed))


def test_another_program_is_refused(game: Path) -> None:
    whole = akalabeth_files()["AK.EXE"]
    with pytest.raises(InvalidDataError, match="not a program for DOS"):
        unpack_program(b"PK" + whole)
    with pytest.raises(UnsupportedError, match="WDOSX"):
        unpack_program(b"MZ" + bytes(5000))
    with pytest.raises(InvalidDataError, match="damaged"):
        unpack_program(whole[:-100])
    with pytest.raises(InvalidDataError, match="damaged"):
        unpacked_piece(b"\0\xff\xff\xff", 50)  # a repeat of what isn't there
    (game / "AK.EXE").write_bytes(wrapped(b"something else" * 9))
    with pytest.raises(InvalidDataError, match="DJGPP"):
        read_program(game)


def test_texts_are_found_by_the_function_that_writes_them(game: Path) -> None:
    program = read_program(game)
    for function, texts in TEXTS.items():
        assert list(program.texts_used(function)) == list(texts), function
        assert program.lists_used(function) == []
    for function, lines in LISTS.items():
        assert program.lists_used(function) == [list(lines)]
        said = list(dict.fromkeys(line for line in lines if line.strip()))
        assert list(program.texts_used(function)) == said
    with pytest.raises(UnsupportedError, match="no function fly"):
        program.find("fly")
    assert program.find("drawworld") == program.find("drawworld__7akworld")


# -- running parts of it ----------------------------------------------------------------


def _answer(code: str, *arguments: int, data: bytes = b"") -> int:
    """What a function of these bytes answers; *data* is at address 0."""
    memory = data.ljust(64, b"\0") + bytes.fromhex(code)
    return Machine(memory, {}).call(64, *arguments)


@pytest.mark.parametrize(
    "code, arguments, answer",
    [
        ("8b442404 03442408 c3", (5, -7), -2),
        ("8b442404 2b442408 c3", (5, 7), -2),
        ("8b442404 0faf442408 c3", (-6, 7), -42),
        ("8b442404 99 f77c2408 c3", (-7, 2), -3),  # towards 0
        ("8b442404 99 f77c2408 89d0 c3", (-7, 2), -1),
        ("8b442404 c1f802 c3", (-8,), -2),
        ("8b442404 d1e0 f7d8 c3", (21,), -42),
        ("8b442404 3b442408 7c03 31c0 c3 b801000000 c3", (-1, 1), 1),
        ("8b442404 3b442408 7c03 31c0 c3 b801000000 c3", (1, -1), 0),
        ("8b442404 8d448003 c3", (4,), 23),  # lea eax, [eax + 4 * eax + 3]
        ("31c0 837c240400 0f94c0 c3", (0,), 1),
        ("db442404 de0df8ffffff c3", (1,), None),
    ],
)
def test_what_the_processor_does(
    code: str, arguments: tuple[int, ...], answer: int | None
) -> None:
    if answer is None:
        with pytest.raises(UnsupportedError, match="isn't the version"):
            _answer(code, *arguments)
    else:
        assert _answer(code, *arguments) == answer


def test_fractions_are_cut_or_rounded_as_it_is_told() -> None:
    # fild [esp+4]; fdiv qword [0]; fistp [esp+4]; mov eax, [esp+4]
    halves = struct.pack("<d", 2.0)
    code = "db442404 dc3500000000 db5c2404 8b442404 c3"
    assert _answer(code, 7, data=halves) == 4
    down = halves + struct.pack("<I", 0xF7F)
    assert _answer("d92d08000000" + code, 7, data=down) == 3


def test_a_function_that_never_ends_is_stopped() -> None:
    with pytest.raises(InvalidDataError, match="doesn't end"):
        _answer("ebfe")
    with pytest.raises(InvalidDataError, match="damaged"):
        _answer("a100000070 c3")  # an address far outside


# -- lines ------------------------------------------------------------------------------


def _pixels(line: Line) -> list[tuple[int, int]]:
    rows, columns = np.nonzero(canvas([line], (12, 12)))
    return sorted(zip(columns.tolist(), rows.tolist()))


@pytest.mark.parametrize(
    "line, pixels",
    [
        # Where a pixel is exactly between two, the library takes the one before.
        ((0, 0, 7, 3), [(0, 0), (1, 0), (2, 1), (3, 1), (4, 2), (5, 2), (6, 3), (7, 3)]),
        ((0, 0, 3, 7), [(0, 0), (0, 1), (1, 2), (1, 3), (2, 4), (2, 5), (3, 6), (3, 7)]),
        ((2, 9, 2, 5), [(2, y) for y in range(5, 10)]),
        ((4, 4, 4, 4), [(4, 4)]),
        ((-3, 1, 2, 1), [(0, 1), (1, 1), (2, 1)]),
    ],
)  # fmt: skip
def test_lines_have_the_pixels_of_the_games_library(
    line: tuple[int, int, int, int], pixels: list[tuple[int, int]]
) -> None:
    assert _pixels(Line(*line, 1)) == pixels
    there = Line(*line[2:], *line[:2], 1)
    assert _pixels(there) == pixels


def test_what_the_program_draws(game: Path) -> None:
    drawings = read_drawings(game)
    assert drawings.square(Land.PLAINS) == ()
    assert box_of(drawings.square(Land.TOWN)) == (0, 0, 16, 16)
    assert len(drawings.here()) == 1
    assert drawings.monster(3, 2, 33) == (Line(150, 80, 153, 88, 33),)
    for square in (Square.TRAP, Square.HIDDEN_DOOR):
        assert drawings.thing(square, 1, 1) == ()
    near, far = (drawings.thing(Square.CHEST, steps, 4) for steps in (1, 5))
    assert {line.color for line in near} == {34}
    assert box_of(near)[2] - box_of(near)[0] > box_of(far)[2] - box_of(far)[0]
    small = fitted(drawings.square(Land.CASTLE), 16)
    assert small.shape == (16, 16) and small[0].all() and small[:, -1].all()
    assert not small[1:-1, 1:-1].any()


# -- the world and the dungeons -----------------------------------------------------------


def test_the_world_of_a_number() -> None:
    world = make_world(1234)
    inner = np.bincount(world.squares[1:-1, 1:-1].ravel()).tolist()
    assert inner == [269, 34, 19, 26, 12, 1]
    assert (world.start, world.castle) == ((1, 19), (15, 6))
    assert world.squares[19, 1] == Land.TOWN and world.squares[6, 15] == Land.CASTLE
    edge = [*world.squares[0], *world.squares[-1], *world.squares[:, 0]]
    assert set(edge) == {Land.MOUNTAINS}
    # The same number is the same world, whatever it is.
    for number in (0, -5, 2**31 - 1):
        assert (make_world(number).squares == make_world(number).squares).all()
    assert (make_world(-1).squares == make_world(2**32 - 1).squares).all()
    # Here the first town took the castle's place.
    assert make_world(860).castle is None and make_world(860).start == (18, 10)


LEVEL = """
###########
#...h.#.+.#
###h###+#h#
#.$.+.+>+.#
#+#+###+#+#
#.+.+.h.+.#
#+#+#+#h#+#
#.+<+.#.+.#
###+#h#+###
#.+.+.$.+.#
###########
"""
SIGNS = {".": 0, "#": 1, "h": 3, "+": 4, "$": 5, ">": 7, "<": 8}


def test_a_level_of_its_dungeon() -> None:
    level = make_level(1234, 2)
    assert level.squares.tolist() == [[SIGNS[c] for c in r] for r in LEVEL.split()]
    assert dict(level.monsters) == {1: (9, 7), 2: (9, 1), 3: (5, 3)}
    first = make_level(1234, 1)
    assert first.squares[1, 1] == Square.LADDER_UP
    assert (first.squares == Square.LADDER_UP).sum() == 1
    for number in range(1, 12):
        level = make_level(99, number)
        assert len(level.monsters) == min(number + 1, 10)
        assert all(not level.squares[y, x] for x, y in level.monsters.values())
    with pytest.raises(ValueError):
        make_level(1, 0)


# -- saved games ------------------------------------------------------------------------


def test_a_saved_game(game: Path) -> None:
    found = read_player(_save(game, player()))
    assert (found.name, found.mage, found.lucky) == ("Ada", True, 1234)
    assert (found.place, found.level_of_play) == ((3, 4), 5)
    assert (found.quest, found.quest_done) == (3, True)
    assert found.character["wisdom"] == 10 and found.owned["shield"] == 2
    # Before the first visit to Lord British there is anything in the name and no quest.
    found = read_player(_save(game, player(quest=7, visited=0, kind=b"F")))
    assert (found.name, found.mage, found.quest) == ("", False, 0)
    for data in (b"", player() + b"\0", player(kind=b"X")):
        with pytest.raises(InvalidDataError, match="isn't a saved game"):
            read_player(_save(game, data))


def test_which_number_is_shown(game: Path) -> None:
    assert lucky_number(game) == (land.LUCKY_NUMBER, "as there is no saved game")
    _, config, flavor = _configured(game)
    assert _meta.flavor_saves(flavor, config) == []
    own = _save(game, player(11))
    assert lucky_number(game) == (11, "from the saved game")
    # What the version from GOG writes is beside the game's files, and goes before them.
    cloud = _save(game, player(22, name=b"Bo\0"), "cloud_saves")
    assert lucky_number(game) == (22, "from the saved game")
    assert lucky_number(game, own) == (11, "from the save")
    saves = _meta.flavor_saves(flavor, config)
    assert [(s.path, s.name) for s in saves] == [(cloud, "Bo"), (own, "Ada")]
    assert all(_meta.resolve_save(GAME, s.slot, config) == s.path for s in saves)
    assert _meta.resolve_save(GAME, str(game), config) == own
    assert _meta.resolve_save(GAME, None, config) is None
    cloud.write_bytes(b"short")
    assert lucky_number(game)[0] == land.LUCKY_NUMBER
    assert [s.name for s in _meta.flavor_saves(flavor, config)] == ["", "Ada"]


def test_what_a_save_says(game: Path) -> None:
    path, config, flavor = _configured(game)
    save = _save(game, player())
    [info] = _meta.list_placed(flavor, config, "saves")
    assert (info.title, info.path) == ("Ada", save)
    lines = info.open()
    [whole], [someone] = (lines.read(entry.index) for entry in lines.entries)
    assert whole.details["lucky_number"] == 1234
    assert whole.details["quest"] == "kill the Giant Rat, done"
    assert (someone.name, someone.place, someone.map) == ("Ada", (3, 4, 0), "world")
    assert someone.details["strength"] == 18 and someone.note == "mage"
    assert [(t.name, t.note) for t in someone.contents] == [
        ("Food", "40"), ("Rapier", "1"), ("Shield", "2"), ("Magic Amulet", "1"),
    ]  # fmt: skip
    assert _meta.list_placed(flavor, config, "flags") == []
    assert "Ada" in _run(path, "saveset-list")
    save.write_bytes(player(quest=0, visited=0))
    [info] = _meta.list_placed(flavor, config, "saves")
    assert info.title == "PLAYER.U0"
    assert info.open().entries[1].name == "The player"


# -- maps -------------------------------------------------------------------------------


def _center(picture: Image.Image, x: int, y: int) -> tuple[int, ...]:
    """The pixel the cross goes through, on the square *x*, *y* of the world."""
    at = (8 + x * SQUARE[0] + 30, 8 + 14 + y * SQUARE[1] + 27)
    return picture.getpixel(at)


def test_the_maps_are_listed_and_drawn(
    game: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, config, flavor = _configured(game)
    maps = _meta.list_maps(flavor, config)
    assert [(info.key, dict(info.args)) for info in maps] == [
        ("world", {"map_name": "world"}), ("dungeon", {"map_name": "dungeon"}),
    ]  # fmt: skip
    assert maps[0].notes == ("Lucky number 7, as there is no saved game",)
    assert "Lucky number 7" in _run(path, "map-list")
    [(name, world)] = _drawn(path, monkeypatch, "map-render").items()
    assert name == "world"
    squares = make_world(7)
    assert _center(world, *squares.start) == YELLOW
    # A land's rectangle starts at the corner of its square.
    for (y, x), number in np.ndenumerate(squares.squares):
        corner = world.getpixel((8 + x * SQUARE[0], 22 + y * SQUARE[1]))
        assert corner == (CYAN if number else (0, 0, 0))
    alone = _drawn(path, monkeypatch, "map-render", "--no-people")["world"]
    assert _center(alone, *squares.start) == (0, 0, 0)
    every = _drawn(
        path, monkeypatch, "map-render", "--map", "all", "--resolution", "25"
    )
    assert set(every) == {"world_25pct", "dungeon_25pct"}


def test_the_number_of_a_map(game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, config, flavor = _configured(game)
    other = _save(game.parent, player(860, place=(5, 6)))
    _save(game, player(1234, place=(2, 9)))

    def world(*argv: str) -> Image.Image:
        return _drawn(path, monkeypatch, "map-render", *argv)["world"]

    assert _meta.list_maps(flavor, config)[0].notes == (
        "Lucky number 1234, from the saved game",
    )
    assert _center(world(), 2, 9) == YELLOW
    assert _center(world("--save", str(other)), 5, 6) == YELLOW
    assert _center(world("--lucky-number", "1234"), 1, 19) == YELLOW
    assert _center(world("--lucky-number", "-5"), *make_world(-5).start) == YELLOW
    said = _run(
        path, "map-render", "--save", str(other), "--lucky-number", "1", fails=True
    )
    assert "a number of its own" in said or "lucky number of its own" in said
    other.write_bytes(b"short")
    said = _run(path, "map-render", "--save", str(other), fails=True)
    assert "isn't a saved game" in said
    _save(game, b"short")  # not asked for: there is a world all the same
    assert "can't be read" in _meta.list_maps(flavor, config)[0].notes[0]
    assert _center(world(), *make_world(7).start) == YELLOW
    _save(game, player(1234, place=(77, -1)))  # nowhere
    assert _center(world(), 1, 19) == YELLOW


def test_a_level_as_a_plan(game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, _, _ = _configured(game)
    argv = ("map-render", "--map", "dungeon", "--lucky-number", "1234", "--part", "2")
    plan = _drawn(path, monkeypatch, *argv)["dungeon_2"]
    empty = _drawn(path, monkeypatch, *argv, "--no-people")["dungeon_2"]
    differs = np.any(np.asarray(plan) != np.asarray(empty), -1)
    rows, columns = np.nonzero(differs[: 22 + 352])
    found = {(x, y) for x, y in zip((columns - 8) // 32, (rows - 22) // 32)}
    assert found == set(make_level(1234, 2).monsters.values())
    assert differs[22 + 352 :].any()  # the legend has the monsters too
    assert "no part 11" in _run(path, *argv[:-1], "11", fails=True)


def test_without_the_program_there_is_nothing_to_draw(game: Path) -> None:
    path, config, flavor = _configured(game)
    (game / "AK.EXE").write_bytes(b"MZ" + bytes(200))
    assert "WDOSX" in _run(path, "map-render", fails=True)
    assert [info.key for info in _meta.list_maps(flavor, config)] == [
        "world",
        "dungeon",
    ]
    (game / "AK.EXE").unlink()
    assert _meta.list_maps(flavor, config) == []
    assert "maps weren't found" in _run(path, "map-list", fails=True)
    for subject in ("sprites", "tiles"):
        assert _meta.list_pictures(flavor, config, subject=subject) == []
    assert _meta.list_placed(flavor, config) == []


# -- pictures, colours and fonts ---------------------------------------------------------


def test_the_colours_of_a_vga(game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert len(VGA) == 256 and VGA[:16] == EGA
    assert VGA[16] == (0, 0, 0) and VGA[31] == (255, 255, 255)
    assert [VGA[32 + 8 * n] for n in range(3)] == [
        (0, 0, 255), (255, 0, 0), (0, 255, 0),
    ]  # fmt: skip
    assert VGA[44] == (255, 255, 0) and VGA[33] == (65, 0, 255)
    assert VGA[104] == (0, 0, 113) and VGA[176] == (0, 0, 65)
    assert set(VGA[248:]) == {(0, 0, 0)}
    path, config, flavor = _configured(game)
    [palette] = _meta.list_palettes(flavor, config)
    assert palette.colors == VGA and palette.args == {"palette_name": "vga"}
    assert _meta.all_palettes_args(flavor, config) == {"palette_name": ""}
    folder = game.parent / "colours"
    _run(path, "palette-export", "-o", str(folder))
    assert _colors(folder / "vga.png", 256) == list(VGA)


def test_monsters_and_things_get_smaller_with_each_step(
    game: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game)
    creatures, things = _meta.list_pictures(flavor, config, subject="sprites")
    monsters = creatures.open()
    assert [(p.index, p.name) for p in monsters.pictures] == list(
        enumerate(MONSTERS, 1)
    )
    orc = monsters.frames(4)
    assert len(orc) == 5
    for steps, frame in enumerate(orc, 1):
        assert frame.image.size == (5, 11 - steps)
        assert frame.anchor == (159 - 150, 83 - 80)
        assert frame.image.getpixel((0, 0)) == (*VGA[33], 255)  # from level 3 on
        assert frame.image.getpixel((4, 0))[3] == 0
    seen = things.open()
    assert [p.name for p in seen.pictures] == [
        "Door", "Chest", "Ladder down", "Ladder up", "Hole in the floor",
    ]  # fmt: skip
    widths = [frame.image.width for frame in seen.frames(int(Square.CHEST))]
    assert widths == sorted(widths, reverse=True) and len(set(widths)) == 5
    [tiles] = _meta.list_pictures(flavor, config, subject="tiles")
    castle = tiles.open().frames(int(Land.CASTLE))[0].image
    assert castle.size == SQUARE and castle.getpixel((25, 25)) == (*CYAN, 255)
    assert [p.name for p in tiles.open().pictures][:2] == ["Plains", "Mountains"]
    # One that is larger than its place is whole all the same.
    monkeypatch.setattr(Drawings, "square", lambda *_: (Line(0, 9, 58, 53, 11),))
    large = tiles.open().frames(int(Land.CASTLE))[0].image
    assert large.size == (59, 54) and large.getpixel((58, 53)) == (*CYAN, 255)


def test_the_fonts(game: Path) -> None:
    _, config, flavor = _configured(game)
    normal, arial, neat = (
        info.open() for info in _meta.list_pictures(flavor, config, subject="fonts")
    )
    assert len(normal) == 224 and normal.height == 8 and normal.advance(65) == 8
    row = np.asarray(normal.frames(ord("A"))[0].image)[3, :, 3] > 0
    assert row.tolist() == [False, True, False, False, False, False, False, True]
    assert normal.code("\N{LATIN SMALL LETTER E WITH ACUTE}") == 0x82
    assert [arial.advance(code) for code in (32, 33, 34)] == [3, 4, 2]
    shades = [arial.frames(code)[0].image.getpixel((0, 0))[3] for code in (32, 33, 34)]
    assert shades == [0, 255, 3]
    assert neat.write(" !").size == (13, 9)
    (game / "ak.dat").write_bytes(datafile(OBJECTS[:4]))
    with pytest.raises(InvalidDataError, match="no font NEAT_FONT"):
        _meta.list_pictures(flavor, config, subject="fonts")[2].open()


# -- the datafile -----------------------------------------------------------------------


def test_a_packed_datafile() -> None:
    # "abc" as it is, then nine bytes from 3 back: a piece that goes on into itself.
    start = 4096 - 18
    pair = bytes([start & 0xFF, start >> 4 & 0xF0 | 9 - 3])
    assert unpacked(b"\x07abc" + pair) == b"abc" * 4
    assert unpacked(b"\x07abc" + pair, 5) == b"abcab"
    assert unpacked(b"\0\0\0") == bytes(3)
    data = datafile()
    assert count_objects(data) == len(OBJECTS) == count_objects(data[:20])
    objects = Datafile(data).objects
    assert [(one.kind.encode(), one.name, one.data) for one in objects] == [*OBJECTS]
    assert objects[0].properties["DATE"] == "11-15-1997"
    assert count_objects(b"RIFF" + bytes(60)) is None
    with pytest.raises(InvalidDataError, match="not a datafile"):
        Datafile(b"")
    for short in (data[:60], data[:-40]):
        with pytest.raises(InvalidDataError, match="ends"):
            Datafile(short)


def test_the_archive(game: Path) -> None:
    path, config, flavor = _configured(game)
    [info] = _meta.list_archives(flavor, config)
    assert (info.format, info.slots, info.error) == ("allegro", 7, "")
    assert identify(game / "ak.dat") == ("allegro", 7)
    with open_archive(game / "ak.dat") as archive:
        labels = [
            content_label(archive, entry, archive.read(entry.index))
            for entry in archive.entries
        ]
    assert labels == ["Text"] * 4 + ["Font"] * 2 + ["Text"]
    folder = game.parent / "parts"
    _run(path, "archive-extract", str(game / "ak.dat"), "-o", str(folder))
    assert sorted(p.name for p in folder.iterdir()) == [
        "0000_akins.txt", "0001_aklb1.txt", "0002_aklb2.txt", "0003_aklb3.txt",
        "0004_ARIAL_BLACK.bin", "0005_NEAT_FONT.bin", "0006_GrabberInfo.txt",
    ]  # fmt: skip


# -- music and texts --------------------------------------------------------------------


def test_the_music(game: Path) -> None:
    _, config, flavor = _configured(game)
    [info] = _meta.list_sounds(flavor, config, subject="music")
    assert not info.mt32 and "And 4 more files" in info.notes
    songs = info.open()
    assert [(s.name, s.note, s.seconds) for s in songs.sounds] == [
        ("Menu", "INTRO.MID", 0.5), ("The world", "OVER.MID", 1.0),
        ("Adventure Shop", "SHOP.MID", 1.5), ("Lord British", "LORDBRIT.MID", 2.0),
        ("Dungeons", "DUNGEON.MID", 2.5),
    ]  # fmt: skip
    assert songs.read(0).data == akalabeth_files()["INTRO.MID"]
    for path in list(game.iterdir()):
        if path.suffix.lower() == ".mid":
            path.unlink()
    assert _meta.list_sounds(flavor, config, subject="music") == []


def test_what_is_written(game: Path) -> None:
    _, config, flavor = _configured(game)
    [info] = _meta.list_texts(flavor, config, subject="books")
    books = info.open()
    assert [entry.name for entry in books.entries] == [
        "Introduction", "Acknowledgements", "Quotes",
    ]  # fmt: skip
    assert books.read(0).plain == ("  Once upon\na time.\n\n* * *\n\nKeys:\n  Z  Stats")
    assert books.read(1).plain == "Written by\n\nSomebody"
    [info] = _meta.list_texts(flavor, config, subject="text")
    messages = {entry.name: entry.note for entry in info.open().entries}
    assert messages["Journey Onward"] == "menu"
    assert messages["Food"] == "Adventure Shop"
    assert messages["Missed!"] == "attacking"  # there once, as it is first found
    assert messages["H.P.="] == "after each turn"
    assert not {"intro.mid", "wb", "player.u0", "N/A", "?????", "AACCWWWDD"} & {
        *messages
    }


def test_what_lord_british_says(game: Path) -> None:
    _, config, flavor = _configured(game)
    [info] = _meta.list_texts(flavor, config, subject="conversations")
    talks = info.open()
    assert [entry.name for entry in talks.entries] == ["Lord British"]
    said = talks.read(1)
    lines = [(line.text, line.role, line.depth) for line in said.lines]
    first, before, after = (
        [(line.text, line.role) for line in page] for page in said.pages
    )
    assert first[:4] == [
        ("the first visit", "when"), ("Welcome here.", "said"), ("Who?", "said"),
        ("Will you?", "said"),
    ]  # fmt: skip
    assert ("First kill a(n) ...", "said", 2) in lines
    assert ("Good luck.", "said", 2) in lines and ("Go away!", "said", 2) in lines
    assert before[1:] == [("You again? First kill a(n) ... Go on!", "said")]
    assert ("Ah... You did it!", "said") in after
    assert ("This is not enough. Now kill a(n) ...", "said", 2) in lines
    assert ("Now try level ...", "said", 3) in lines
    assert ("...Tell of it here!", "said", 3) in lines
    (game / "ak.dat").write_bytes(datafile(OBJECTS[:2]))
    with pytest.raises(InvalidDataError, match="no aklb2 and no aklb3"):
        info.open().read(1)


# -- what is in the world ---------------------------------------------------------------


def test_the_monsters(game: Path) -> None:
    _, config, flavor = _configured(game)
    save = _save(game.parent, player(1234))
    [info] = _meta.list_placed(flavor, config, "monsters", str(save))
    assert info.notes == ("AK.EXE", "Lucky number 1234, from the save")
    monsters = info.open()
    assert [entry.index for entry in monsters.entries] == list(range(1, 11))
    [rat] = monsters.read(3)
    assert rat.note == "from level 2 on" and rat.picture == (3, 0)
    assert str(rat.details["waits"]).startswith("level 2 at 5, 3; level 3 at ")
    assert rat.details["damage"] == "0 to 2 + level"
    [skeleton], [mimic] = monsters.read(1), monsters.read(8)
    assert skeleton.details["damage"] == "level" and "special" not in skeleton.details
    assert mimic.details["hit_points"] == "16 + 2 x level + level of play"
    assert mimic.details["first_level"] == 7


def test_what_is_in_the_dungeon(game: Path) -> None:
    path, config, flavor = _configured(game)
    save = _save(game.parent, player(1234))
    [info] = _meta.list_placed(flavor, config, "objects", str(save))
    assert info.key == "dungeon" and info.args["save"] == str(save)
    things = info.open()
    level = [
        (t.kind, *t.place[:2])
        for entry in things.entries
        for t in things.read(entry.index)
        if t.place and t.place[2] == 2
    ]
    squares = make_level(1234, 2).squares
    assert sorted(level) == sorted(
        (int(squares[y, x]), x, y) for y, x in np.argwhere(squares > 1).tolist()
    )
    chest = next(t for t in things.read(5) if t.place == (2, 3, 2))
    assert chest.details["gold"] == "2 to 11" and chest.picture == (5, 0)
    out = things.read(int(Square.LADDER_UP))[0]
    assert (out.place, out.note) == ((1, 1, 1), "the way out")
    assert all(t.picture is None for t in things.read(int(Square.HIDDEN_DOOR)))
    table = game.parent / "table.csv"
    _run(path, "objectset-export", "dungeon", "--save", str(save), "-o", str(table))
    with table.open(encoding="utf-8-sig", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == sum(e.count for e in things.entries)


def test_the_places_of_the_world(game: Path) -> None:
    _, config, flavor = _configured(game)
    save = _save(game, player(1234))
    [info] = _meta.list_placed(flavor, config, "places")
    places = [p for entry in info.open().entries for p in info.open().read(entry.index)]
    assert len(places) == 1 + 26 + 12
    castle = places[0]
    assert castle.name == "Castle of Lord British" and castle.place == (15, 6, 0)
    assert castle.map == "world" and castle.picture == (Land.CASTLE, 0)
    assert [p.place for p in places if "starts" in p.note] == [(1, 19, 0)]
    assert places[1].name == "Town 1" and places[-1].name == "Dungeon 12"
    save.unlink()


def test_goods_and_spells(game: Path) -> None:
    _, config, flavor = _configured(game)
    goods, spells = _meta.list_placed(flavor, config, "types")
    things = [
        t for entry in goods.open().entries for t in goods.open().read(entry.index)
    ]
    assert [(t.kind, t.name) for t in things] == [
        (0, "Food"), (1, "Rapier"), (2, "Axe"), (3, "Shield"), (4, "Bow and Arrow"),
        (5, "Magic Amulet"),
    ]  # fmt: skip
    assert all(t.details["price"] for t in things)
    assert spells.noun == "spell" and len(spells.open()) == 4
