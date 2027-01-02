"""What moves in the games, the same way for every game: ``titan.animations``, the sets a game
has (``titan._meta.list_animations``), and the commands they share."""

from __future__ import annotations

import json
import struct
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import typer.main
from PIL import Image
from typer.testing import CliRunner

from tests.engine_fixtures import ENGINE_GAMES, engine_folder, look_file, packed_file
from tests.moving_fixtures import (
    asp_with_bones,
    film,
    film_record,
    flic,
    flic_change,
    flic_colors,
    flic_pixels,
    prs,
    u7_scenes,
    u8_moves,
    u9_clip,
    u9_model,
    uo_packed_sides,
    uo_side,
    uw1_page,
    uw2_frames,
    uw2_lists,
    uw_effects,
    uw_frame,
    video,
    write,
)
from tests.test_archives import _flex
from tests.test_dungeon_siege import make_raw, make_sno, make_tank
from tests.test_palette_list import _vga
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import (
    GAMES,
    _gr,
    _mul,
    _tiledata,
    _tr,
    _u7_file,
    _u7_shape,
    _u8_shape,
)
from tests.test_pictures import _configured as _pictures_install
from tests.test_u5_lazarus import make_game, make_lazarus
from tests.test_u6_animdata import _make_animdata_bytes
from tests.test_u9_class_moves import npc_record
from tests.test_u9_model import _indexed_model
from tests.test_u9_typename import _entry as _type_name
from tests.test_uo_map import _uop
from titan import _meta, _results
from titan._draw3d import Surface, View
from titan.animations import (
    Animation,
    AnimationSet,
    Figure,
    Move,
    export_animations,
    mirrored,
    save_gif,
)
from titan.cli import app
from titan.errors import EXIT_CODES, InvalidDataError
from titan.pictures import Frame
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.u9.flx_writer import write_flx
from titan.uw2.strings import GameStrings

SOLID = {"u5laz", "u9"}
"""The games whose figures are 3D models."""
RED, GREEN, BLUE = (255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255)


# -- animations --------------------------------------------------------------------------


def _picture(color: tuple[int, ...], size: tuple[int, int] = (2, 2)) -> Image.Image:
    return Image.new("RGBA", size, color)


def _triangle(height: float) -> tuple[Surface, ...]:
    return (Surface(np.array([[[0, 0, 0], [1, 0, 0], [0, height, 0]]], float)),)


def _made_up() -> AnimationSet:
    """A dog that is seen from two sides or, lying, from any; and a bell."""

    def read(index: int, move: int, side: str) -> Animation:
        if index == 40:
            return Animation([50] * 3, pose=lambda step: _triangle(1.0 + step))
        if move == 3:
            raise struct.error("too short")
        if move == 4:
            return Animation(())
        color = {"south": RED, "north": GREEN, "": BLUE}[side]
        frames = [
            Frame(_picture(color, (2, 2)), (0, 1)),
            Frame(_picture(color, (4, 1)), (3, 0)),
        ]
        return Animation.of_frames(frames, [100, 200], {"side": side})

    walk = Move(0, "walk", ("south", "north"))
    moves = (walk, Move(1, "lie"), Move(3, "cut off"), Move(4, "nothing"))
    return AnimationSet([Figure(7, "dog", moves), Figure(40, "bell", (Move(0),))], read)


def test_a_set_knows_who_does_what() -> None:
    animations = _made_up()
    assert len(animations) == 2 and 7 in animations and 8 not in animations
    dog = animations.figure(7)
    assert dog.move(1).name == "lie"
    assert animations.read(7, 0).details == {"side": "south"}  # the best one first
    assert animations.read(7, 0, "north").details == {"side": "north"}
    assert animations.read(7, 1).details == {"side": ""}
    for number, move, facing in ((8, 0, ""), (7, 2, ""), (7, 0, "east"), (7, 1, "up")):
        with pytest.raises(IndexError):
            animations.read(number, move, facing)
    with pytest.raises(InvalidDataError, match="move 3 of figure 7 is damaged"):
        animations.read(7, 3)
    with pytest.raises(InvalidDataError, match="is empty"):
        animations.read(7, 4)


def test_frames_stay_on_their_spot() -> None:
    animation = _made_up().read(7, 0)
    assert (len(animation), animation.times) == (2, (100, 200))
    assert not animation.solid and animation.surfaces(0) == ()
    shown = [np.asarray(animation.picture(n))[:, :, 3] > 0 for n in range(2)]
    # Three pixels left of the anchor and two right of it; one row above it, one below.
    assert [picture.shape for picture in shown] == [(2, 5), (2, 5)]
    assert shown[0].tolist() == [[False] * 3 + [True] * 2] * 2
    assert shown[1].tolist() == [[False] * 5, [True] * 4 + [False]]


def test_a_solid_figure_keeps_its_size() -> None:
    bell = _made_up().read(40, 0)
    assert bell.solid and len(bell.surfaces(2)) == 1
    front = View(turn=0, tilt=0)
    heights = []
    for step in range(3):
        picture = bell.picture(step, (64, 48), front)
        assert (picture.size, picture.mode) == ((64, 48), "RGBA")
        box = picture.getbbox()
        assert box is not None
        heights.append(box[3] - box[1])
    # It grows from one unit to three, before the same camera.
    assert heights[0] * 3 == pytest.approx(heights[2], abs=3)
    assert heights[2] < 48


def test_a_mirrored_frame_turns_around_its_anchor() -> None:
    image = _picture(RED, (3, 1))
    image.putpixel((0, 0), GREEN)
    turned = mirrored(Frame(image, (1, 0)))
    assert turned.image.getpixel((2, 0)) == GREEN and turned.anchor == (2, 0)
    assert mirrored(Frame(image)).anchor is None


def _shown(path: Path) -> tuple[list[int], list[tuple[int, ...]]]:
    """How long a GIF shows each picture, and the colour in its top left corner."""
    times, colors = [], []
    with Image.open(path) as gif:
        for number in range(gif.n_frames):  # type: ignore[attr-defined]
            gif.seek(number)
            times.append(gif.info["duration"])
            colors.append(gif.convert("RGBA").getpixel((0, 0)))
    return times, colors


def test_a_gif_has_the_colours_the_holes_and_the_time(tmp_path: Path) -> None:
    path = tmp_path / "a.gif"
    pictures = [_picture(RED), _picture((0, 0, 0, 0)), _picture(GREEN), _picture(BLUE)]
    save_gif(pictures, [33, 33, 34, 100], path)
    times, colors = _shown(path)
    # Hundredths of a second only: what one picture loses the next one gets.
    assert times == [30, 40, 30, 100] and sum(times) == 200
    assert [color[3] for color in colors] == [255, 0, 255, 255]
    assert (colors[0], colors[2], colors[3]) == (RED, GREEN, BLUE)
    save_gif(iter(pictures[:2]), [5, 5], path)
    assert _shown(path)[0] == [20, 20]  # nothing shows a GIF any faster


def test_export_writes_a_folder_for_each_figure(tmp_path: Path) -> None:
    damaged = []
    files = export_animations(
        _made_up(),
        tmp_path,
        report=lambda f, m, error: damaged.append((f.index, m.index)),
    )
    assert [file.relative_to(tmp_path).as_posix() for file in files] == [
        "0007_dog/00_walk_south.gif",
        "0007_dog/00_walk_north.gif",
        "0007_dog/01_lie.gif",
        "0040_bell/00.gif",
    ]
    assert damaged == [(7, 3), (7, 4)]
    with Image.open(files[-1]) as gif:
        assert gif.size == (320, 320)
    with pytest.raises(InvalidDataError):
        export_animations(_made_up(), tmp_path)
    with pytest.raises(IndexError):
        export_animations(_made_up(), tmp_path, [8])


def test_export_of_some_moves_as_pictures(tmp_path: Path) -> None:
    files = export_animations(
        _made_up(), tmp_path, [7], moves=[0, 1], facing="north", kind="png", scale=3
    )
    # What looks the same from everywhere is seen from the north, too.
    assert [file.name for file in files] == [
        "00_walk_north_00.png", "00_walk_north_01.png", "01_lie_00.png", "01_lie_01.png",
    ]  # fmt: skip
    with Image.open(files[0]) as image:
        assert image.size == (15, 6)
    [first, *_] = export_animations(
        _made_up(), tmp_path / "b", [40], kind="png", size=48, scale=3
    )
    with Image.open(first) as image:
        assert image.size == (48, 48)


# -- made-up installs --------------------------------------------------------------------


def _basetile(starts: dict[int, int]) -> bytes:
    """``BASETILE``; an object that isn't in *starts* repeats the start before it."""
    table, start = [], 0
    for number in range(1024):
        start = starts.get(number, start)
        table.append(start)
    return struct.pack("<1024H", *table)


_WALKERS = {"u6": (342, 376), "md": (342, 359), "se": (283, 310)}


def _tiles_that_move(folder: Path, game_id: str) -> None:
    """Two creatures have 16 tiles each. Tile 519 stands for 700 to 703 in turn, and 520 has a
    colour that moves; both are object 4's."""
    first, second = _WALKERS[game_id]
    starts = {0: 0, 1: 512, 2: 514, 4: 518, first: 600, second: 616, 500: 632}
    (folder / "BASETILE").write_bytes(_basetile(starts))
    (folder / "ANIMDATA").write_bytes(
        _make_animdata_bytes([(5, 16, 6, 1), (519, 700, 3, 0)])
    )
    tiles = bytearray((folder / "OBJTILES.VGA").read_bytes())
    tiles[(520 - 256) * 256 : (521 - 256) * 256] = bytes([224]) * 256
    (folder / "OBJTILES.VGA").write_bytes(tiles)
    names = {511: "nothing", 599: "lamp", 615: "rat", 631: "guard", 2047: "junk"}
    look = b"".join(
        struct.pack("<H", tile) + name.encode() + b"\0" for tile, name in names.items()
    )
    (folder / look_file(game_id)).write_bytes(packed_file(game_id, look))


def _uw_moves(base: Path, game_id: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Creature 64 has a name of its own, 65 looks the same in other colours."""
    palettes = [bytes((0, 1, 2, 3)), bytes((0, 11, 12, 13))]
    frames = [uw_frame(n) for n in (1, 2, 3)]
    kinds = bytes((0, 0, 0, 1)).ljust(128, b"\xff")
    if game_id == "uw1":
        write(
            base / "CRIT",
            {
                "ASSOC.ANM": b"goblin\0\0".ljust(256, b"\0") + kinds,
                "CR00PAGE.N00": uw1_page(0, {2: (0, 1), 12: (2,)}, palettes, frames),
                "CR00PAGE.N01": uw1_page(
                    0x20,
                    {
                        **{0x20 + side: (0, 1) for side in range(8)},
                        **{0x80 + side: (side % 3, 2) for side in range(8)},
                    },
                    palettes,
                    frames,
                ),
            },
        )
        (base / "DATA" / "W64.TR").write_bytes(_tr(64, 16, 100))
    else:
        same, turning = [(0, 1)] * 8, [(side % 3, 2) for side in range(8)]
        write(
            base / "CRIT",
            {
                "AS.AN": kinds,
                "CR.AN": uw2_lists({0: same, 1: turning, 7: [(2,)] * 8}),
                "CR00.00": uw2_frames(palettes, {0: frames[0], 2: frames[2]}),
                "CR00.01": uw2_frames(palettes, {1: frames[1]}),
            },
        )
        (base / "DATA" / "T64.TR").write_bytes(_tr(64, 224, 100))
    data = base / "DATA"
    (data / "OBJECTS.DAT").write_bytes(uw_effects(1, 2))
    (data / "ANIMO.GR").write_bytes(_gr(1, 2, 3))
    second = struct.pack("<2h", 9, 5) + (
        struct.pack("<h", 0) if game_id == "uw1" else b""
    )
    write(
        base / "CUTS",
        {
            "CS002.N00": struct.pack("<4h", 0, 0, 7, 0)
            + second
            + struct.pack("<4h", 3, 0, 7, 1),  # fmt: skip
            "CS002.N01": film(film_record(bytes((0, 8, 1)))),
            "CS002.N02": film(
                film_record(bytes((2, 1, 0)), bytes((0, 6, 1))),
                film_record(bytes((0x81, 1, 1))),
                film_record(),
                speed=10,
                back_to_start=True,
            ),
            "CS400.N01": film(film_record(), film_record()),
        },
    )
    strings = GameStrings(
        {
            1: [""] * 370 + ["a_giant rat"],
            4: [""] * 64 + ["a_goblin&goblins"] + [""] * 383 + ["a_flash"],
            10: ["a_waterfall", "a_door"] + [""] * 508,
            0x0C02: ["\\3Tyball dies.", "Go!"],
        }
    )
    (data / "STRINGS.PAK").write_bytes(b"")
    monkeypatch.setattr(GameStrings, "from_file", lambda path: strings)


def _siege(workspace: Path) -> dict:
    """A man of two bones who walks and shoots, an altar made from the man's template, and a
    door whose bone has another name in its animation."""
    game = make_game(workspace / "game")
    folder = make_lazarus(workspace / "lazarus") / "resources"
    head = {0: 0.0, 1: 1.0}
    man = asp_with_bones(
        [("Bip01", 0, (0, 1, 0)), ("Bip01 Head", 0, (0, 1, 0))],
        [((0, 0, 0), {0: 1.0}), ((1, 0, 0), {0: 1.0}), ((0, 3, 0), head)],
    )
    still = [(0.0, 0, 0, 0, 1), (1.0, 0, 0, 0, 1)]
    walk = prs(
        {
            "bip01": (still, [(0.0, 0, 1, 0), (1.0, 0, 1, 4)]),
            "bip01 head": (still[:1], [(0.0, 0, 1, 0)]),
        },
        marks=[(0.5, b"FOOT")],
    )
    door = asp_with_bones(
        [("skinmesh", 0, (0, 0, 0))],
        [((0, 0, 0), {0: 1.0}), ((1, 0, 0), {0: 1.0}), ((0, 1, 0), {0: 1.0})],
    )
    half = 0.5**0.5
    swing = prs(
        {"hinge": ([(0.0, 0, 0, 0, 1), (1.0, 0, half, 0, half)], [(0.0, 0, 0, 0)] * 2)},
        version=2,
    )
    art = "art/meshes/"
    make_tank(
        game / GAME_FILES["objects"][0],
        {
            art + "characters/m_c_man.asp": man,
            art + "characters/m_c_statue.asp": man,
            art + "items/m_i_door.asp": door,
            art + "items/m_i_altar.asp": door,
            art + "items/m_i_box.asp": door,
            art + "weapons/m_w_axe.asp": door,
            "art/animations/a_man_fs1_walk.prs": walk,
            "art/animations/a_man_fs6_walk.prs": walk,
            "art/animations/a_man_fs6_at.prs": walk,
            "art/animations/a_door_open.prs": swing,
            "art/bitmaps/items/b_box.raw": make_raw(),
        },
    )
    moves = """[chore_dictionary] {
        chore_prefix = "a_man_fs";
        [chore_walk] { chore_stances = "1,6"; [anim_files] { 00 = walk; } }
        [chore_attack] { chore_stances = "6"; [anim_files] { 00 = "at"; 01 = none; } }
    }"""
    door_moves = """[chore_dictionary] {
        chore_prefix = a_door;
        [chore_open] { chore_stances = "ignore"; [anim_files] { 00 = open; } }
    }"""
    templates = f"""
    [t:template,n:man] {{ [aspect] {{ model = m_c_man; }}
        [common] {{ screen_name = "Guard"; }} [body] {{ {moves} }} }}
    [t:template,n:altar] {{ specializes = man; aspect:model = m_i_altar; }}
    [t:template,n:door] {{ [aspect] {{ model = m_i_door; }} [body] {{ {door_moves} }} }}
    """
    logic = {"world/contentdb/templates/a.gas": templates.encode()}
    for key, name in LAZARUS_FILES.items():
        make_tank(folder / name, logic if key == "lazarus_logic" else {"a.gas": b""})
    make_tank(game / GAME_FILES["logic"][0], {"a.gas": b""})
    ground = "art/bitmaps/terrain/b_t_%s_floor.raw"
    make_tank(
        game / GAME_FILES["terrain"][0],
        {
            "art/terrain/t_floor.sno": make_sno(),
            ground % "grs": make_raw((0, 200, 0, 0)),
            ground % "swp": make_raw((200, 0, 0, 0)),
        },
    )
    return {"game": {"base": str(game)}, "paths": {"lazarus": str(folder.parent)}}


def _u9_moves(static: Path) -> None:
    """Models 1 (a person) and 3 have people's skeleton, model 2 is a book, model 4 one the
    game can't read. Nothing goes with clip 6."""
    person = u9_model([(1, 1, (0, 0, 0)), (15, 1, (0, 0, 2))])
    book = u9_model([(3, 3, (0, 0, 0))])
    write_flx(static / "sappear.flx", [b"", person, book, person, _indexed_model()])
    source, still = "u:\\art\\motions\\", (1, 0, 0, 0)
    clips = {
        3: u9_clip(
            3,
            source + "humanoid\\idle\\lws\\breathe_avatar",
            {1: [still] * 3, 15: [still, (0, 1, 0, 0), still], 99: [still]},
        ),
        5: u9_clip(5, source + "book\\open\\book_open", {3: [still, still]}),
        6: u9_clip(6, source + "whale\\swim\\whale_swim", {70: [still]}),
    }
    write_flx(static / "anim.flx", clips, count=8)
    names = [_type_name("Avatar"), _type_name("Book"), _type_name("Statue")]
    write_flx(static / "TYPENAME.FLX", names)
    models = [1, 2, 3, *[0] * 8189]
    records = b"".join(
        struct.pack("<IHHHBBBBH", 0, 0, m, 0, 0, 0, 0, 0, 0) for m in models
    )
    (static / "TYPES.DAT").write_bytes(struct.pack("<2I", 3, 1) + records)


def _u8_things(static: Path) -> None:
    shapes = {1: _u8_shape(*range(1, 17)), 2: _u8_shape(1, 2, 3, 4)}
    _flex(static / "U8SHAPES.FLX", {**shapes, 3: _u8_shape(1, 2, 3, 4, 5, 6)}, u8=True)
    moves = {0: (0, 8), 3: (4,), 4: (30,)}  # there is no frame 30
    (static / "ANIM.DAT").write_bytes(u8_moves({1: moves}, repeat=2))
    kinds = {2: 0x02, 3: 0x36}
    (static / "TYPEFLAG.DAT").write_bytes(
        b"".join(bytes((0, 0, 0, 0, kinds.get(n, 0), 0, 0, 0)) for n in range(4))
    )


def _u8_movie() -> dict[int, bytes]:
    """A dark start, two pictures of 3x2 pixels, the second 100 pixels to the right."""

    def picture(color: int, left: int) -> bytes:
        frame = bytearray(_u8_shape(color)[12 + 8 :])
        struct.pack_into("<2h", frame, 6, -left, 0)
        return struct.pack("<H", 2) + frame

    events = [(0, 8, 0), (0, 12, 15), (0, 9, 0), (1, 7, 24), (2, 15, 0), (2, 12, 30)]
    table = b"".join(struct.pack("<3H", *event) for event in events)
    return {
        0: table + b"\xff\xff" + bytes(4),
        1: struct.pack("<H", 1) + _vga(),
        2: struct.pack("<3H", 17, 0, 0) + b"Hear me!\0",
        3: picture(1, 0),
        4: picture(2, 100),
    }


def _uo_bodies(base: Path) -> None:
    """Bodies 1 and 5 are in ``anim.mul``, 10 in the newer archive, and 401 is worn. Each
    side has a colour of its own; only the first has two frames."""

    def sides(first: int, blue: int) -> dict[int, tuple[bytes, int]]:
        found = {
            first + side: (uo_side(*[side << 10 | blue] * (1 + (side == 0))), 0)
            for side in range(5)
        }
        return found

    low, people = 22000 + 5 * 65, 35000 + 175
    records = {
        **sides(110, 1),
        **sides(110 + 5, 2),
        **sides(low, 3),
        **sides(people, 4),
    }
    index, body = _mul(records, people + 175)
    kinds = "1 MONSTER 0\n205 ANIMAL 0\n10 MONSTER 10000\n401 EQUIPMENT 0\n"
    packed = uo_packed_sides(*([side << 10 | 5] * 2 for side in range(5)))
    offsets = bytes((0, 4)).ljust(64, b"\0")
    entries = {1: offsets + bytes((0, 2, 3, 0))}
    table = b"".join(entries.get(n, bytes(68)) for n in range(8))
    write(
        base,
        {
            "anim.idx": index,
            "anim.mul": body,
            "mobtypes.txt": kinds.encode(),
            "AnimationFrame1.uop": _uop(
                [("build/animationlegacyframe/000010/00.bin", packed)]
            ),
            "animdata.mul": bytes(4) + table,
        },
    )
    tiledata = bytearray(_tiledata({}, {1: "brazier", 2: "robe", 5: "lamp"}, {2: 401}))
    struct.pack_into("<I", tiledata, 512 * (4 + 32 * 26) + 4 + 37, 0x01000000)
    (base / "tiledata.mul").write_bytes(tiledata)


def _u7_scenes(game_id: str) -> dict[str, bytes]:
    colors = flic_colors(0, (63, 0, 0), (0, 63, 0))
    start = [colors, flic_pixels(*[bytes(3)] * 3)]
    moving = flic(start, [flic_change(1, 1, b"\1")], [])
    sound = b"VOCF", b"voc", b"odd"
    if game_id == "u7bg":
        return {"ENDGAME.DAT": u7_scenes((b"FLIC", b"flic1", moving), sound)}
    logo = b"FLIC", b"lblogo", flic(start)
    return {"INTRO.DAT": u7_scenes(logo, sound, (b"FLIC", b"snake1", moving))}


def _install(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with something in it that moves."""
    if game_id == "u5laz":
        monkeypatch.setattr("tests.test_pictures._tanks", _siege)
    config_path, config, flavor = _pictures_install(game_id, workspace, monkeypatch)
    base = workspace / "game"
    if game_id in ENGINE_GAMES:
        _tiles_that_move(engine_folder(base, game_id), game_id)
    elif game_id in ("uw1", "uw2"):
        _uw_moves(base, game_id, monkeypatch)
    elif game_id in ("u7bg", "u7si"):
        static = base / "STATIC"
        man = _u7_shape(*range(1, 33))
        shapes = {149: bytes([6]) * 64, 150: _u7_shape(1, 2), 200: _u7_shape(3, 224)}
        _u7_file(static / "SHAPES.VGA", {**shapes, 401: man})
        names = {150: b"flag\0", 200: b"anvil\0", 401: b"guard\0"}
        _u7_file(static / "TEXT.FLX", names)
        _u7_file(static / "SPRITES.VGA", {1: _u7_shape(1), 3: _u7_shape(5, 6)})
        kinds = bytearray(3072 + 512)
        kinds[3 * 150] = 0x04
        kinds[3 * 401 + 1] = 13
        (static / "TFA.DAT").write_bytes(kinds)
        write(static, _u7_scenes(game_id))
    elif game_id == "u8":
        static = base / "ENGLISH" / "STATIC"
        _u8_things(static)
        _flex(static / "EINTRO.SKF", _u8_movie(), u8=True)
    elif game_id == "uo":
        _uo_bodies(base)
        (base / "Music").mkdir()
        video(base / "Music" / "Intro.bik", [60, 120, 180])
    elif game_id == "u9":
        _u9_moves(base / "static")
        (base / "Movies").mkdir()
        for name in ("Ambush", "intro", "outtakes"):
            video(base / "Movies" / f"{name}.dat", [60, 120, 180])
    return config_path, config, _meta.list_flavors(game_id, config)[0]


SIDES = ("southeast", "south", "southwest", "west", "northwest", "north", "northeast", "east")  # fmt: skip
FROM_SOUTH = ("south", "west", "north", "east")
FROM_FRONT = ("front", "front right", "right", "back right", "back", "back left", "left", "front left")  # fmt: skip
ANY = ()
_PERSON = {
    0: ("walk", FROM_SOUTH, [200] * 4),
    1: ("sit", FROM_SOUTH, [1000]),
}
_WALKER = {0: ("walk", FROM_SOUTH, [200] * 2)}
_ENGINE = {
    "things": {
        (4, "lamp"): {1: ("frame 1", ANY, [50] * 4), 2: ("frame 2", ANY, [50] * 8)}
    },
    "ground": {(5, "nothing"): {0: ("", ANY, [100] * 4)}},
}
_POSES = ("stand", "be ready to fight", "sit", "bow", "kneel", "lie", "reach up", "reach out")  # fmt: skip
_BODY = {0: ("walk", SIDES, [100] * 2)}
_EFFECT = {(448, "flash"): {0: ("", ANY, [200] * 2)}}
_CREATURE = {
    32: ("stand", ANY, [200] * 2),
    128: ("walk", FROM_FRONT, [200] * 2),
    2: ("slash", ANY, [200] * 2),
    12: ("die", ANY, [1000]),
}
_CREATURE_2 = {
    0: ("stand", ANY, [200] * 2),
    1: ("walk", FROM_FRONT, [200] * 2),
    7: ("die", ANY, [1000]),
}
_FILMS = {1: ("film 1", ANY, [200]), 2: ("film 2", ANY, [100] * 2)}
_VIDEO = {0: ("", ANY, [33, 34, 33])}
_WALK_AND_TWO = [
    ("walk, one-handed weapon", ANY, [50] * 4),
    ("walk, bow", ANY, [50] * 4),
    ("attack, bow", ANY, [50] * 4),
]
SETS: dict[str, dict] = {
    "u5laz": {
        "creatures": {(0, "Guard (m_c_man)"): dict(enumerate(_WALK_AND_TWO))},
        "things": {(2, "m_i_door"): {0: ("open", ANY, [50] * 4)}},
    },
    "u6": {"creatures": {(342, "rat"): _WALKER, (376, "guard"): _PERSON}, **_ENGINE},
    "md": {"creatures": {(342, "rat"): _PERSON, (359, "guard"): _WALKER}, **_ENGINE},
    "se": {"creatures": {(283, "rat"): _WALKER, (310, "guard"): _PERSON}, **_ENGINE},
    "uw1": {
        "creatures": {(64, "goblin"): _CREATURE, (65, "giant rat"): _CREATURE},
        "effects": _EFFECT,
        "walls": {(0, "waterfall"): {0: ("", ANY, [100] * 5)}},
        "floors": {},
        "cutscenes": {
            (2, "Tyball dies"): _FILMS,
            (256, "Window to the volcano"): {1: ("", ANY, [200] * 2)},
        },
    },
    "u7bg": {
        "creatures": {
            (401, "guard"): {
                0: ("walk", FROM_SOUTH, [200] * 4),
                1: ("attack one-handed", FROM_SOUTH, [200] * 4),
                2: ("attack two-handed", FROM_SOUTH, [200] * 4),
                **{n: (pose, FROM_SOUTH, [1000]) for n, pose in enumerate(_POSES, 3)},
            }
        },
        "things": {
            (150, "flag"): {0: ("", ANY, [100] * 2)},
            (200, "anvil"): {1: ("frame 1", ANY, [100] * 8)},
        },
        "effects": {(3, ""): {0: ("", ANY, [200] * 2)}},
        "cutscenes": {
            (1, "Ending"): {0: ("the Guardian at the Black Gate", ANY, [100] * 3)}
        },
    },
    "uw2": {
        "creatures": {(64, "goblin"): _CREATURE_2, (65, "giant rat"): _CREATURE_2},
        "effects": _EFFECT,
        "walls": {(0, "waterfall"): {0: ("", ANY, [100] * 4)}},
        "cutscenes": {(2, "Ending"): _FILMS, (256, ""): {1: ("", ANY, [200] * 2)}},
    },
    "u8": {
        "creatures": {
            (1, "Avatar"): {0: ("walk", SIDES, [100] * 2), 3: ("jump up", SIDES, [100])}
        },
        "things": {
            (2, ""): {0: ("", ANY, [200] * 4)},
            (3, ""): {
                0: ("frames 1 to 2", ANY, [200] * 2),
                1: ("frames 4 to 5", ANY, [200] * 2),
            },
        },
        "cutscenes": {(0, "Introduction"): {0: ("", ANY, [1000, 138, 276, 2000])}},
    },
    "uo": {
        "creatures": {
            (1, "ogre, Wanderer"): {**_BODY, 1: ("stand", SIDES, [100] * 2)},
            (10, "daemon boss"): _BODY,
            (205, "Enraged Rabbit, Jack Rabbit, rabbit and 1 more"): _BODY,
        },
        "worn": {(401, "robe"): {0: ("walk unarmed", SIDES, [100] * 2)}},
        "things": {(1, "brazier"): {0: ("", ANY, [150] * 2)}},
        "cutscenes": {(0, "Introduction"): _VIDEO},
    },
    "u9": {
        "creatures": {
            (1, "Avatar"): {3: ("breathe avatar", ANY, [33] * 3)},
            (3, "Statue"): {3: ("breathe avatar", ANY, [33] * 3)},
        },
        "things": {(2, "Book"): {5: ("open", ANY, [33] * 2)}},
        "cutscenes": {
            (2, "Introduction"): _VIDEO,
            (3, "Blackthorn's ambush"): _VIDEO,
            (13, "outtakes"): _VIDEO,
        },
    },
}
SETS["u7si"] = {
    **SETS["u7bg"],
    "cutscenes": {
        (0, "Introduction"): {0: ("Lord British presents", ANY, [1000])},
        (1, "Ending"): {2: ("the serpents wind around the staff", ANY, [100] * 3)},
    },
}


@pytest.mark.parametrize("game_id", GAMES)
def test_a_games_animations_are_listed_and_play(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    sets = _meta.list_animations(flavor, config)
    assert [info.key for info in sets] == list(SETS[game_id])
    assert len({info.title for info in sets}) == len(sets)
    for info in sets:
        assert info.path.is_file() and info.notes[0] == info.path.name
        turned = game_id in SOLID
        assert info.noun and info.solid == (turned and info.key != "cutscenes")
        empty = {"numbers": "", "moves": "", **({} if turned else {"facing": ""})}
        assert info.args == {"animation_set": info.key, **empty}
        animations = info.open()
        found: dict[tuple[int, str], dict] = {}
        for figure in animations.figures:
            moves = found[figure.index, figure.name] = {}
            for move in figure.moves:
                animation = animations.read(figure.index, move.index)
                moves[move.index] = move.name, move.facings, list(animation.times)
                assert animation.solid == info.solid
                for side in move.facings or ("",):
                    animation = animations.read(figure.index, move.index, side)
                    sizes = set()
                    for number in range(len(animation)):
                        picture = animation.picture(number, (24, 24), samples=1)
                        assert picture.mode == "RGBA" and picture.getbbox()
                        sizes.add(picture.size)
                    assert len(sizes) == 1  # so that it stays where it is
        assert found == SETS[game_id][info.key]


def _open(
    game_id: str, key: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> AnimationSet:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    [info] = [i for i in _meta.list_animations(flavor, config) if i.key == key]
    return info.open()


def _corner_colors(animation: Animation, at: tuple[int, int] = (0, 0)) -> list:
    return [animation.picture(n).getpixel(at) for n in range(len(animation))]


def test_uo_sides_come_from_the_five_that_are_stored(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bodies = _open("uo", "creatures", workspace, monkeypatch)
    # Each stored side has its number as its red; the newer archive has another blue.
    for body, blue in ((1, 8), (10, 41)):
        looks = {
            side: _corner_colors(bodies.read(body, 0, side))[0][::2] for side in SIDES
        }
        reds = {side: red // 8 for side, (red, _) in looks.items()}
        assert reds == {
            "southeast": 0, "south": 1, "southwest": 2, "west": 3, "northwest": 4,
            "north": 3, "northeast": 2, "east": 1,
        }  # fmt: skip
        assert {side_blue for _, side_blue in looks.values()} == {blue}


def test_u8_moves_look_to_all_sides(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    walk = [
        _open("u8", "creatures", _made(workspace, side), monkeypatch).read(1, 0, side)
        for side in ("north", "east")
    ]
    colors = [_corner_colors(animation) for animation in walk]
    # ``_vga``: the colour numbered n has n as its red, 6 bits of it. Frame n has colour
    # n + 1, and the sides go from the north on clockwise.
    reds = [[round(color[0] * 63 / 255) for color in side] for side in colors]
    assert reds == [[1, 9], [3, 11]]


def _made(workspace: Path, name: str) -> Path:
    folder = workspace / name
    folder.mkdir()
    return folder


def test_u8_movies_paint_one_picture_over_the_other(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = _open("u8", "cutscenes", workspace, monkeypatch).read(0, 0)
    assert movie.details == {"pictures": 2, "says": "Hear me!"}
    dark, first, second, white = (movie.picture(n) for n in range(4))
    assert dark.getcolors() == [(64000, (0, 0, 0, 255))]
    assert white.getcolors() == [(64000, (255, 255, 255, 255))]
    assert first.getpixel((0, 0)) == second.getpixel((0, 0)) != (0, 0, 0, 255)
    assert first.getpixel((100, 0)) == (0, 0, 0, 255) != second.getpixel((100, 0))


def test_u7_turns_two_sides_over_for_the_others(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    people = _open("u7bg", "creatures", workspace, monkeypatch)
    looks = {side: people.read(401, 0, side) for side in FROM_SOUTH}
    assert {side: look.picture(0).size for side, look in looks.items()} == {
        "south": (3, 2), "west": (2, 3), "north": (3, 2), "east": (2, 3),
    }  # fmt: skip
    colors = {side: _corner_colors(look) for side, look in looks.items()}
    assert colors["south"] == colors["east"] != colors["north"] == colors["west"]


def test_u7_leaves_out_moves_without_pictures(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _install("u7bg", workspace, monkeypatch)
    # Only what looks north, and of that no picture for the last two poses.
    colors = [*range(1, 15), 255, 255, *[255] * 16]
    static = workspace / "game" / "STATIC"
    _u7_file(static / "SHAPES.VGA", {401: _u7_shape(*colors)})
    [info, *_] = _meta.list_animations(flavor, config)
    [guard] = info.open().figures
    assert len(guard.moves) == 9
    assert {move.facings for move in guard.moves} == {("west", "north")}


def test_a_u7_mods_animations_lie_over_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, base = _install("u7bg", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "keys" / "patch"
    patch.mkdir(parents=True)
    _u7_file(patch / "SHAPES.VGA", {150: _u7_shape(9, 10, 11)})
    mod = _meta.ModInfo("keys", "Keys", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    modded = _meta.Flavor(
        "u7bg", "mod:keys", "Keys", "mod", base.install, "exult",
        args={"game": "bg", "mod": "keys"},
    )  # fmt: skip
    sets = {info.key: info for info in _meta.list_animations(modded, config)}
    assert sets["things"].notes[1:] == ("With changes from Keys",)
    things = sets["things"].open()
    assert {figure.index: figure.note for figure in things.figures} == {
        150: "From Keys", 200: "",
    }  # fmt: skip
    assert len(things.read(150, 0)) == 3
    assert sets["effects"].notes[1:] == ()


def test_a_u7_mods_films_replace_the_games_one_by_one(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, base = _install("u7si", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "isle" / "patch"
    blue = [flic_colors(0, (0, 0, 63), (0, 0, 0)), flic_pixels(*[bytes(3)] * 3)]
    own = b"FLIC", b"mine", flic(blue)
    write(patch, {"intro.dat": u7_scenes(own)})
    mod = _meta.ModInfo("isle", "Isle", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    modded = _meta.Flavor(
        "u7si", "mod:isle", "Isle", "mod", base.install, "exult",
        args={"game": "si", "mod": "isle"},
    )  # fmt: skip
    [info] = [i for i in _meta.list_animations(modded, config) if i.key == "cutscenes"]
    assert info.notes[1:] == ("With changes from Isle",)
    scenes = info.open()
    moves = {f.name: {m.index: m.name for m in f.moves} for f in scenes.figures}
    assert moves == {
        "Introduction": {0: "mine"},
        "Ending": {2: "the serpents wind around the staff"},
    }
    assert scenes.read(0, 0).picture(0).getcolors() == [(9, BLUE)]


def test_underworld_creatures_share_pictures_in_other_colours(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, move in (("uw1", 32), ("uw2", 0)):
        animations = _open(game_id, "creatures", _made(workspace, game_id), monkeypatch)
        goblin, rat = (_corner_colors(animations.read(n, move)) for n in (64, 65))
        # Colours 1 and 2, or 11 and 12, whose number is their red.
        reds = [[round(color[0] * 63 / 255) for color in row] for row in (goblin, rat)]
        assert reds == [[1, 2], [11, 12]]


def test_a_film_goes_on_from_the_picture_before(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id in ("uw1", "uw2"):
        scenes = _open(game_id, "cutscenes", _made(workspace, game_id), monkeypatch)
        first = scenes.read(2, 1)
        assert first.details == {
            "file": "CS002.N01", "pictures_per_second": 5, "says": "\\3Tyball dies.",
        }  # fmt: skip
        assert first.picture(0).getcolors() == [(8, RED)]
        second = scenes.read(2, 2)
        assert second.details["says"] == "Go!"
        looks = [
            (np.asarray(second.picture(n))[:, :, 0] == 255).astype(int).tolist()
            for n in range(2)
        ]
        assert looks == [[[1, 0, 1, 1], [1, 1, 1, 1]], [[1, 1, 1, 1], [1, 1, 1, 1]]]


def test_a_solid_creature_moves_its_parts(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    people = _open("u9", "creatures", workspace, monkeypatch)
    breathing = people.read(1, 3)
    highest = [
        max(float(s.positions[..., 1].max()) for s in breathing.surfaces(n))
        for n in range(3)
    ]
    assert highest == pytest.approx([2.5, 2.0, 2.5])  # Y is up; the head turns over


def test_u9_creatures_have_the_moves_of_their_class(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _install("u9", workspace, monkeypatch)
    source, moved = "u:\\art\\motions\\", {1: [(1, 0, 0, 0)], 15: [(1, 0, 0, 0)]}
    clips = {
        172: u9_clip(172, source + "humanoid\\idle\\breathe_avatar", moved),
        300: u9_clip(300, source + "humanoid\\combat\\attack_avatar_fist", moved),
        # Of the class, but it moves something else.
        301: u9_clip(301, source + "humanoid\\ui\\wave", {3: [(1, 0, 0, 0)]}),
        774: u9_clip(774, source + "wolf\\wolf_breathe", moved),
    }
    game = workspace / "game"
    write_flx(game / "static" / "anim.flx", clips, count=800)
    people = game / "runtime" / "NPC.FLX"
    people.parent.mkdir(exist_ok=True)

    def figures(moves: str) -> dict[int, tuple[dict[int, str], str]]:
        write_flx(people, {0: npc_record(moves)})
        [info] = [
            i for i in _meta.list_animations(flavor, config) if i.key == "creatures"
        ]
        return {
            f.index: ({m.index: m.note for m in f.moves}, f.note)
            for f in info.open().figures
        }

    # The first type is the only one of somebody, and looks like model 1.
    found = figures("npc")
    assert found[1] == ({172: "idle, stands", 300: "combat"}, "")
    guessed, note = found[3]
    assert guessed[172] == "idle" and "guess" in note
    assert figures("wolf")[1] == ({774: "stands"}, "")
    assert 1 not in figures("dragon")  # none of its moves are there
    assert 1 not in figures("ship")  # its class has none
    moves, note = figures("")[1]
    assert 774 in moves and "guess" in note

    people.write_bytes(b"short")
    [info, *_] = _meta.list_animations(flavor, config)
    with pytest.raises(InvalidDataError):
        info.open()


def test_lazarus_bones_carry_the_model(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folders = {key: _made(workspace, key) for key in ("creatures", "things")}
    man, door = (
        _open("u5laz", key, folder, monkeypatch) for key, folder in folders.items()
    )
    walk = man.read(0, 0)
    assert walk.details["marks"] == "FOOT at 0.10 s"
    [start] = walk.surfaces(0)
    [later] = walk.surfaces(2)
    assert later.positions - start.positions == pytest.approx(
        np.broadcast_to([0, 0, 2], (1, 3, 3))
    )
    swing = door.read(2, 0)
    [middle] = swing.surfaces(2)  # half of a quarter turn
    corners = sorted(map(tuple, middle.positions.reshape(-1, 3).round(3).tolist()))
    assert corners == [(0, 0, 0), (0, 1, 0), (0.707, 0, -0.707)]


# -- the commands ------------------------------------------------------------------------


def _run(config: Path, *argv: str):
    return CliRunner().invoke(app, ["--config", str(config), *argv])


def _options(game_id: str) -> list[str]:
    option = _meta.get_game(game_id).game_option  # type: ignore[union-attr]
    return ["--game", option] if option else []


def test_every_game_with_animations_has_the_commands() -> None:
    assert {game.id for game in _meta.GAMES if game.animations} == set(GAMES)
    root = typer.main.get_command(app)
    for game in _meta.GAMES:
        commands = root.commands[game.cli_group].commands  # type: ignore[attr-defined]
        path = _meta.animation_command(game.id)
        assert (path is None) != ("animset-export" in commands), game.id
        assert (path is None) != _meta.has_animations(game.id)
        if path is None:
            continue
        assert path == (game.cli_group, "animset-export")
        more = {"game", "mod"} if game.game_option else set()
        solid = {"size", "turn", "tilt"} if game.id in SOLID else {"facing", "scale"}
        for name, own in (
            ("list", set()),
            ("export", {"moves", "output", *solid}),
        ):
            params = {p.name: p for p in commands[f"animset-{name}"].params}
            assert set(params) - {"help"} == {
                "animation_set", "numbers", "output_format", *own, *more,
            }, game.id  # fmt: skip
            assert params["numbers"].opts == ["--figures"]
            info = _meta.command_meta(game.cli_group, f"animset-{name}")
            assert info is not None and info.subject == "animations"
            assert info.action == ("view" if name == "list" else name)
            assert info.params.get("mod") == ("mod" if more else None)


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_it(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: a figure's number in ``numbers``, a move's in ``moves``."""
    config_path, config, flavor = _install(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    monkeypatch.setattr("titan._cli_animations.flavor_for", lambda game, mod: flavor)
    path = _meta.animation_command(game_id)
    assert path is not None
    small = ["--size", "24"] if game_id in SOLID else ["--scale", "2"]
    for info in _meta.list_animations(flavor, config):
        animations = info.open()
        if not animations.figures:
            continue
        figure = animations.figures[-1]
        move = figure.moves[-1]
        command = [*path, info.args["animation_set"], *_options(game_id), *small]
        command += ["--figures", f"{figure.index}", "--moves", f"{move.index}"]
        side = move.facings[-1] if move.facings else ""
        if side:
            command += ["--facing", side]
        result = _run(config_path, *command)
        assert result.exit_code == 0, result.output
        [_, file] = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        assert Path(file).parent.parent.name == info.key
        if animations.read(figure.index, move.index, side).video:
            assert file.endswith(".mpg") and Path(file).stat().st_size > 1000
            result = _run(config_path, *command, "--format", "gif")
            assert result.exit_code == 0, result.output
            file = str(Path(file).with_suffix(".gif"))
        assert file.endswith(".gif")
        with Image.open(file) as gif:
            shown = animations.read(figure.index, move.index, side)
            width, height = shown.picture(0, (12, 12)).size
            times = (
                1 if game_id in SOLID and not info.solid else 2
            )  # 24 pixels are 2 x 12
            assert gif.size == (times * width, times * height)
        if info.key != "creatures":
            continue
        result = _run(config_path, *command, "--format", "png", "-o", "out")
        assert result.exit_code == 0, result.output
        files = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        assert len([file for file in files if file.endswith(".png")]) == len(shown)


def test_the_lists_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _install("u6", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_animations.flavor_for", lambda game, mod: flavor)

    def listed(*argv: str) -> str:
        result = _run(config, "u6", "animset-list", *argv)
        assert result.exit_code == 0, result.output
        return result.output

    assert "creatures  People & creatures; OBJTILES.VGA; The files" in listed()
    assert [row["key"] for row in json.loads(listed("--format", "json"))] == [
        "creatures", "things", "ground",
    ]  # fmt: skip
    whole = listed("creatures")
    assert "People & creatures \N{EM DASH} 2 objects" in whole
    assert "  376  guard  [2 moves]" in whole and "  342  rat  [1 move]" in whole
    one = listed("CREATURES", "--figures", "376")
    assert "rat" not in one and "1  sit  (from south, west, north, east)" in one
    rows = json.loads(listed("creatures", "--format", "json"))["figures"]
    assert rows[1] == {"number": 376, "name": "guard", "note": "", "moves": 2}
    [row] = json.loads(listed("creatures", "--figures", "342", "--format", "json"))[
        "figures"
    ]
    assert row["moves"] == [
        {"number": 0, "name": "walk", "note": "", "facings": list(FROM_SOUTH)}
    ]


def test_what_isnt_there(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _, flavor = _install("u6", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_animations.flavor_for", lambda game, mod: flavor)
    for argv, said in (
        (["animset-list", "monsters"], "no set called 'monsters'"),
        (["animset-list", "--figures", "3"], "say which set"),
        (["animset-list", "creatures", "--figures", "3"], "there is no object 3"),
        (["animset-list", "creatures", "--figures", "x"], "x"),
        (["animset-export", "creatures", "--moves", "9"], "has such a move"),
        (["animset-export", "creatures", "--facing", "up"], "there is south, west"),
    ):
        result = _run(config, "u6", *argv)
        text = " ".join(
            result.output.replace("\N{BOX DRAWINGS LIGHT VERTICAL}", " ").split()
        )
        assert result.exit_code == 2 and said in text, result.output


def test_a_damaged_move_doesnt_stop_the_others(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _install("uw1", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_animations.flavor_for", lambda game, mod: flavor)
    film_2 = workspace / "game" / "CUTS" / "CS002.N02"
    film_2.write_bytes(film_2.read_bytes()[:1000])
    result = _run(config, "uw1", "animset-export", "cutscenes", "-o", "out")
    assert result.exit_code == EXIT_CODES["invalid-data"], result.output
    assert "ERROR: cutscene 2, move 2" in result.output
    names = sorted(path.name for path in (workspace / "out").rglob("*.gif"))
    assert names == ["01.gif", "01_film_1.gif"]


def test_a_mods_animations_go_into_a_folder_of_their_own(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _install("u7bg", workspace, monkeypatch)
    modded = replace(flavor, args={**flavor.args, "mod": "keys"})
    monkeypatch.setattr("titan._cli_animations.flavor_for", lambda game, mod: modded)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    result = _run(config, "u7", "animset-export", "effects", "--mod", "keys")
    assert result.exit_code == 0, result.output
    file = json.loads(results.read_text(encoding="utf-8"))["outputs"][-1]
    inside = Path(file).parent.parent.as_posix()
    assert inside.endswith("animset-export/bg/keys/effects")


# -- files that are missing or damaged -----------------------------------------------------


@pytest.mark.parametrize(
    ("game_id", "file", "left"),
    [
        ("u5laz", "Resources/Objects.dsres", []),
        ("u6", "BASETILE", []),
        ("u6", "ANIMDATA", ["creatures", "things", "ground"]),
        ("md", "MARTIAN/MDPAL", []),
        ("se", "SAVAGE/SEPAL", []),
        ("uw1", "CRIT/ASSOC.ANM", ["effects", "walls", "floors", "cutscenes"]),
        ("uw1", "DATA/PALS.DAT", []),
        ("uw2", "DATA/ANIMO.GR", ["creatures", "walls", "cutscenes"]),
        ("u7bg", "STATIC/SPRITES.VGA", ["creatures", "things", "cutscenes"]),
        ("u7bg", "STATIC/ENDGAME.DAT", ["creatures", "things", "effects"]),
        ("u7si", "STATIC/INTRO.DAT", ["creatures", "things", "effects"]),
        ("u8", "ENGLISH/STATIC/ANIM.DAT", ["things", "cutscenes"]),
        (
            "uo",
            "anim.mul",
            ["creatures", "worn", "things", "cutscenes"],
        ),  # there is the newer archive
        ("uo", "mobtypes.txt", ["creatures", "worn", "things", "cutscenes"]),
        ("uo", "animdata.mul", ["creatures", "worn", "cutscenes"]),
        ("uo", "Music/Intro.bik", ["creatures", "worn", "things"]),
        ("u9", "static/anim.flx", ["cutscenes"]),
        ("u9", "static/TYPES.DAT", ["creatures", "things", "cutscenes"]),
        ("u9", "static/bitmap16.flx", ["creatures", "things", "cutscenes"]),
    ],
)
def test_what_is_listed_without_a_file(
    game_id: str,
    file: str,
    left: list[str],
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    (workspace / "game" / file).unlink()
    sets = _meta.list_animations(flavor, config)
    assert [info.key for info in sets] == left
    for info in sets:
        info.open()


@pytest.mark.parametrize(
    ("game_id", "file", "key"),
    [
        ("u5laz", "Resources/Objects.dsres", "creatures"),
        ("u6", "OBJTILES.VGA", "things"),
        ("u7bg", "STATIC/SHAPES.VGA", "things"),
        ("u7si", "STATIC/INTRO.DAT", "cutscenes"),
        ("uw1", "CRIT/CR00PAGE.N01", "creatures"),
        ("uw2", "CRIT/CR.AN", "creatures"),
        ("uw2", "DATA/ANIMO.GR", "effects"),
        ("u8", "ENGLISH/STATIC/ANIM.DAT", "creatures"),
        ("u8", "ENGLISH/STATIC/EINTRO.SKF", "cutscenes"),
        ("u9", "static/anim.flx", "creatures"),
    ],
)
def test_a_damaged_file_is_said_to_be_damaged(
    game_id: str,
    file: str,
    key: str,
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    path = workspace / "game" / file
    path.write_bytes(path.read_bytes()[:10])
    sets = {info.key: info for info in _meta.list_animations(flavor, config)}
    with pytest.raises(InvalidDataError):
        animations = sets[key].open()
        for figure in animations.figures:
            animations.read(figure.index, figure.moves[0].index)
