"""Numbered pictures the same way for every game: ``titan.pictures``, the sets of sprites,
of tiles, of gumps and of story pictures a game has (``titan._meta.list_pictures``), and the
commands they share."""

from __future__ import annotations

import csv
import json
import shutil
import struct
from pathlib import Path
from typing import Optional

import numpy as np
import pytest
import typer.main
from PIL import Image
from typer.testing import CliRunner

from tests.early_fixtures import EARLY, WITH_WINDOWS
from tests.engine_fixtures import engine_folder, look_file, packed_file
from tests.md_fixtures import martian_library
from tests.moving_fixtures import film, film_record, flic, flic_colors, u7_scenes
from tests.test_archives import _library, _uw2_ark
from tests.test_dungeon_siege import make_raw, make_tank
from tests.test_palette_list import _configured as _palette_install
from tests.test_palette_list import _vga
from tests.test_palette_list import workspace as workspace
from tests.test_u5_lazarus import make_game, make_lazarus
from tests.test_u6_animdata import _make_animdata_bytes
from tests.test_u6_lib import CLEAR_CODE, END_CODE, _pack_codes
from tests.test_u9_icon import _model_bytes
from tests.test_u9_text import _string
from tests.test_u9_texture import _build_entry
from tests.test_u9_typename import _entry as _type_name
from tests.test_uo_map import _uop
from tests.test_uo_render import _static_art
from titan import _config, _meta, _results, _stores
from titan.cli import app
from titan.errors import InvalidDataError
from titan.flex import FlexArchive
from titan.pictures import (
    ColorTable,
    Frame,
    Picture,
    PictureSet,
    export_pictures,
    frame_sheet,
)
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.u7.container_gump import U7ContainerGumps
from titan.u7.flex import U7FlexArchive
from titan.u7.shape import U7Shape
from titan.u8.shape import U8Shape
from titan.u9.flx_archive import U9FlxFile
from titan.u9.flx_writer import write_flx
from titan.uw2.strings import GameStrings

# Ultima I to V for DOS have their own tests, in test_early_ultimas.py.
GAMES = ["u5laz", "u6", "se", "md", "uw1", "u7bg", "u7si", "uw2", "u8", "uo", "u9"]
WITHOUT_TILES = ["u8"]  # its ground is made of shapes like everything else
WITH_SCENES = ["u5laz", "u6", "se", "md", "u7bg", "u7si", "uw2"]


# -- pictures ---------------------------------------------------------------------------


def _solid(width: int, height: int, color: tuple[int, ...] = (255, 0, 0, 255)):
    return Image.new("RGBA", (width, height), color)


def _made_up() -> PictureSet:
    """A sword of two frames, a nameless thing, and one that can't be drawn."""

    def draw(index: int, palette: Optional[ColorTable]) -> list[Frame]:
        if index == 12:
            raise struct.error("too short")
        red = (*palette.colors[1], 255) if palette else (255, 0, 0, 255)
        if index == 3:
            return [Frame(_solid(4, 2, red), (0, 1)), Frame(_solid(2, 6, red), (1, 5))]
        return [Frame(_solid(1, 1, red), name="a named frame")]

    pictures = [Picture(3, "sword", 2), Picture(7), Picture(12, "broken")]
    return PictureSet(pictures, draw)


def test_a_set_knows_its_pictures() -> None:
    pictures = _made_up()
    assert len(pictures) == 3 and 7 in pictures and 4 not in pictures
    assert pictures.picture(3).name == "sword"
    assert [frame.anchor for frame in pictures.frames(3)] == [(0, 1), (1, 5)]
    green = ColorTable([(0, 0, 0), (0, 255, 0)])
    assert pictures.frames(7, green)[0].image.getpixel((0, 0)) == (0, 255, 0, 255)
    for call in (pictures.picture, pictures.frames):
        with pytest.raises(IndexError, match="no picture 4"):
            call(4)
    with pytest.raises(InvalidDataError, match="picture 12 is damaged"):
        pictures.frames(12)


def test_a_sheet_lines_frames_up_at_their_anchors() -> None:
    sheet = frame_sheet(_made_up().frames(3))
    # Cells of 5x6: one pixel left and five above the anchor, four right, one below.
    assert sheet.size == (5 * 2 + 1, 6)
    opaque = np.asarray(sheet)[:, :, 3] > 0
    assert opaque[4:6, 1:5].all() and opaque[:, 6:8].all()
    assert opaque.sum() == 4 * 2 + 2 * 6
    assert frame_sheet([Frame(_solid(3, 2))]).size == (3, 2)


def test_export_writes_frames_and_a_table_of_them(tmp_path: Path) -> None:
    damaged = []
    files = export_pictures(
        _made_up(), tmp_path / "out", report=lambda p, error: damaged.append(p.index)
    )
    assert [file.name for file in files] == [
        "0003_00.png", "0003_01.png", "0007_00.png", "pictures.csv",
    ]  # fmt: skip
    assert damaged == [12]
    with files[-1].open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [tuple(row.values()) for row in rows] == [
        ("0003_00.png", "3", "0", "sword", "4", "2", "0", "1"),
        ("0003_01.png", "3", "1", "sword", "2", "6", "1", "5"),
        ("0007_00.png", "7", "0", "a named frame", "1", "1", "", ""),
    ]


def test_files_of_many_frames_sort_by_number(tmp_path: Path) -> None:
    frames = [Frame(_solid(1, 1))] * 101
    pictures = PictureSet([Picture(1, "", 101)], lambda index, palette: frames)
    names = [file.name for file in export_pictures(pictures, tmp_path)]
    assert names == sorted(names)
    assert names[0] == "0001_000.png" and names[100] == "0001_100.png"


def test_export_of_some_pictures_as_enlarged_sheets(tmp_path: Path) -> None:
    files = export_pictures(_made_up(), tmp_path, [3], sheet=True, scale=3)
    assert [file.name for file in files] == ["0003.png", "pictures.csv"]
    with Image.open(files[0]) as image:
        assert image.size == (33, 18)
    with pytest.raises(IndexError):
        export_pictures(_made_up(), tmp_path, [4])
    with pytest.raises(InvalidDataError):
        export_pictures(_made_up(), tmp_path, [12])


# -- made-up installs -------------------------------------------------------------------


def _u7_shape(*colors: int, size: tuple[int, int] = (3, 2)) -> bytes:
    """A shape with a one-coloured frame for each of *colors*, its anchor at (1, 1)."""
    shape = U7Shape()
    for color in colors:
        frame = U7Shape.Frame()
        frame.width, frame.height = size
        frame.set_hotspot_from_top_left(1, 1)
        frame.pixels = np.full((size[1], size[0]), color, np.uint8)
        shape.frames.append(frame)
    return shape.to_bytes()


def _u7_file(path: Path, shapes: dict[int, bytes]) -> None:
    archive = U7FlexArchive()
    archive.records = [shapes.get(index, b"") for index in range(max(shapes) + 1)]
    archive.save(str(path))


def _u8_shape(*colors: int) -> bytes:
    shape = U8Shape()
    for color in colors:
        frame = U8Shape.Frame()
        frame.width, frame.height, frame.xoff, frame.yoff = 3, 2, 1, 1
        frame.pixels = np.full((2, 3), color, np.uint8)
        shape.frames.append(frame)
    return shape.to_bytes()


def _frame(color: int, size: tuple[int, int] = (3, 2)) -> bytes:
    """A frame alone, as Ultima VI stores one: :func:`_u7_shape` without its table."""
    return _u7_shape(color, size=size)[8:]


def _gr(*colors: Optional[int]) -> bytes:
    """An Underworld picture file with 2x2 pictures; ``None`` is an empty slot."""
    records = [
        b"" if color is None
        else bytes((4, 2, 2)) + struct.pack("<H", 4) + bytes([color]) * 4
        for color in colors
    ]  # fmt: skip
    offsets, at = [], 3 + 4 * len(records)
    for record in records:
        offsets.append(at)
        at += len(record)
    return struct.pack(f"<BH{len(records)}I", 1, len(records), *offsets) + b"".join(
        records
    )


def _tr(size: int, *colors: int) -> bytes:
    """An Underworld texture file with a one-coloured square for each of *colors*."""
    start, each = 4 + 4 * len(colors), size * size
    offsets = [start + each * number for number in range(len(colors))]
    head = struct.pack(f"<BBH{len(colors)}I", 2, size, len(colors), *offsets)
    return head + b"".join(bytes([color]) * each for color in colors)


def _mul(records: dict[int, tuple[bytes, int]], count: int) -> tuple[bytes, bytes]:
    """An Ultima Online index of *count* places, and the file with the *records*: number
    -> its data and the extra number the index has for it."""
    index, body = bytearray(b"\xff\xff\xff\xff" + bytes(8)) * count, b""
    for number, (data, extra) in records.items():
        struct.pack_into("<3I", index, number * 12, len(body), len(data), extra)
        body += data
    return bytes(index), body


def _gump(width: int, *colors: int) -> tuple[bytes, int]:
    """A gump with a row of each of *colors*, and what its index has beside it."""
    height = len(colors)
    rows = struct.pack(f"<{height}I", *range(height, 2 * height))
    runs = b"".join(struct.pack("<2H", color, width) for color in colors)
    return rows + runs, width << 16 | height


def _tiledata(
    land: dict[int, tuple[str, int]], items: dict[int, str], worn: dict[int, int] = {}
) -> bytes:
    """``tiledata.mul`` in the older format. *land*: number -> name and texture; *worn*:
    item -> its look on a figure."""
    data = bytearray(512 * (4 + 32 * 26) + 4 + 32 * 37)
    for number, (name, texture) in land.items():
        at = 4 + number * 26
        struct.pack_into("<H20s", data, at + 4, texture, name.encode())
    for number, name in items.items():
        struct.pack_into(
            "20s", data, 512 * (4 + 32 * 26) + 4 + number * 37 + 17, name.encode()
        )
    for number, look in worn.items():
        at = 512 * (4 + 32 * 26) + 4 + number * 37
        struct.pack_into("<I6xH", data, at, 0x00400000, look)
    return bytes(data)


def _psd(*rows: tuple[int, int, int]) -> bytes:
    """A Photoshop file two pixels wide, each row of one colour, as the makers of Lazarus
    saved their portraits."""
    head = b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, len(rows), 2, 8, 3)
    planes = b"".join(bytes([row[part]]) * 2 for part in range(3) for row in rows)
    return head + struct.pack(">3IH", 0, 0, 0, 0) + planes


def _two_rows(bottom: tuple[int, int, int], top: tuple[int, int, int]) -> bytes:
    """A see-through 2x2 texture of Dungeon Siege's; the bottom row comes first."""
    rows = b"".join(bytes((*color[::-1], 0)) * 2 for color in (bottom, top))
    return b"ipaR8888" + struct.pack("<4H", 0, 1, 2, 2) + rows


STILLS = "gui/cfe/stills/introduction"


def _tanks(workspace: Path) -> dict:
    """Dungeon Siege and Lazarus with textures in them, and their config section."""
    game = make_game(workspace / "game")
    folder = make_lazarus(workspace / "lazarus") / "resources"
    art = "art/bitmaps/"
    gas = "[t:tsd,n:b_t_%s] { hasalpha = %s; }"
    make_tank(
        game / GAME_FILES["terrain"][0],
        {
            art + "terrain/grass/b_t_grass.raw": _two_rows((9, 0, 0), (0, 9, 0)),
            art + "terrain/grass/b_t_fence.raw": _two_rows((9, 0, 0), (0, 9, 0)),
            art + "terrain/grass/b_t_fence.gas": (gas % ("fence", "true")).encode(),
            art + "terrain/grass/b_t_wall.raw": make_raw((1, 2, 3, 0)),
            art + "terrain/grass/b_t_wall.gas": (gas % ("wall", "false")).encode(),
        },
    )
    make_tank(
        game / GAME_FILES["objects"][0],
        {
            art + "items/b_i_lamp.raw": make_raw((1, 1, 1, 255)),
            art + "gui/in_game/inventory/swords/b_gui_sword.raw": make_raw(),
            art + "gui/in_game/menus/b_gui_button.raw": make_raw(),
            art + "gui/fonts/b_gui_letters.raw": make_raw(),
            art + "gui/cursors/b_gui_hand.raw": make_raw(),
            art + "characters/b_c_man.raw": make_raw(),
        },
    )
    make_tank(
        folder / LAZARUS_FILES["lazarus_art"],
        {
            art + "items/b_i_lamp.raw": make_raw((2, 2, 2, 255)),
            art + "uvl/gui/inventory/b_gui_ankh.raw": make_raw(),
            art + "uvl/gui/inventory/b_gui_ankh.psd": _psd(
                (0, 0, 9)
            ),  # what it's made from
            art + "uvl/gui/portraits/b_uvl_gui_por_ann.psd": _psd((9, 0, 0), (0, 9, 0)),
            art + "uvl/gui/b_gui_archery.raw": make_raw(),
            art + "gui/cfe/main_menu/buttons/b_gui_quit.raw": make_raw(),
            art + "gui/cfe/stills/gypsy/b_gui_gypsy.raw": make_raw(),
            # A picture in twelve pieces of 2x2, each a little redder, stored upside down.
            **{
                f"{art}{STILLS}/01_the_oak/b_gui_intro_01_{n:02d}.raw": _two_rows(
                    (n, 0, 0), (n, 9, 0)
                )
                for n in range(1, 13)
            },
            f"{art}gui/cfe/stills/endgame_good/b_gui_end_01.psd": _psd((0, 0, 9)),
            f"{art}gui/cfe/stills/endgame_evil/b_gui_end_02.psd": _psd((0, 0, 9)),
            f"{art}gui/nis/b_gui_nis_ch01.raw": make_raw(),
            f"{art}gui/spyglass/b_gui_lens.raw": make_raw(),
            art + "sfx_text/b_pb_word.raw": make_raw(),
        },
        priority=2,
    )
    make_tank(
        folder / LAZARUS_FILES["britannia_art"],
        {art + "items/b_i_lamp.raw": make_raw((3, 3, 3, 255))},
        priority=1,
    )
    return {"game": {"base": str(game)}, "paths": {"lazarus": str(folder.parent)}}


def _lzw(data: bytes) -> bytes:
    """*data* as Ultima VI packs it, starting over before the codes grow longer."""
    codes = []
    for start in range(0, len(data), 200):
        codes += [CLEAR_CODE, *data[start : start + 200]]
    return struct.pack("<I", len(data)) + _pack_codes([*codes, END_CODE])


def _tile_objects(folder: Path, game_id: str) -> None:
    """2,048 one-coloured tiles. Object 1 is tiles 512-513, object 2 the big one 514-517,
    object 3 unused, and 4 has the rest."""
    tiles = b"".join(bytes([1 + number % 200]) * 256 for number in range(2048))
    (folder / "MASKTYPE.VGA").write_bytes(packed_file(game_id, bytes(2048)))
    ground = 256 * 256
    (folder / "MAPTILES.VGA").write_bytes(packed_file(game_id, tiles[:ground]))
    (folder / "OBJTILES.VGA").write_bytes(tiles[ground:])
    # Tile 5 stands for the four from 16 on, one after the other.
    (folder / "ANIMDATA").write_bytes(_make_animdata_bytes([(5, 16, 6, 1)]))
    flags = bytearray(7168)
    flags[2048 + 517] = 0xC0  # twice as wide and as high
    (folder / "TILEFLAG").write_bytes(flags)
    starts = [0, 512, 514, 514] + [518] * 1020
    (folder / "BASETILE").write_bytes(struct.pack("<1024H", *starts))
    names = {99: "grass", 511: "nothing", 513: "sword\\s", 517: "dragon", 2047: "junk"}
    look = b"".join(
        struct.pack("<H", tile) + name.encode() + b"\0" for tile, name in names.items()
    )
    (folder / look_file(game_id)).write_bytes(packed_file(game_id, look))


_NOTHING = b"*END*\0"
EVENT = [
    b"bogus!",
    b"You push with\r\nall your strength...\0",
    _NOTHING,
    _NOTHING,
    _u7_shape(5),
    None,  # the Avatar isn't shown
    b"The hatch flies off.\0",
    b"~Air!&\0".replace(b"~", b'"'),  # & ends what is said
    _NOTHING,
    _u7_shape(6),
    _u7_shape(7, 8),
]
"""A ``MIDGAME`` file: two steps, each three lines, a picture and the Avatar twice."""
SAVAGE_EVENT = [
    b"The door^opens.\0",
    _NOTHING,
    _NOTHING,
    _u7_shape(5),
    b"~Free!&\0".replace(b"~", b'"'),
    _NOTHING,
    _NOTHING,
    None,  # as the step before
]
"""In Savage Empire a step has one picture, or none, and the first is at the start."""


def _noise() -> bytes:
    """The game's own mistakes: a frame that starts at 0xC1000008, and a size too small."""
    shape = bytearray(_u7_shape(5) + bytes(40))
    shape[7] = 0xC1
    return bytes(shape)


def _backgrounds(folder: Path) -> None:
    """A cutscene that opens a film and then shows a background of two pieces, side by side,
    the second a row lower, in the colours of the next film."""
    folder.mkdir()
    commands = (
        (0, 8, 1, 2),  # opens film 2, which
        (0, 5),  # starts here
        (0, 20, 400, 201, 0),
        (0, 22, 0, 200, 0),
        (0, 22, 80, 199, 1),
        (0, 20, 320, 200, 0),  # as large as the screen again
        (0, 22, 0, 199, 1),
    )
    words = [word for command in commands for word in command]
    (folder / "CS002.N00").write_bytes(struct.pack(f"<{len(words)}h", *words))
    record = film_record(bytes((0, 8, 1)))
    (folder / "CS002.N01").write_bytes(film(record).replace(b"\0\0\xff\0", bytes(4)))
    (folder / "CS002.N02").write_bytes(film(record))  # where colour 1 is red
    (folder / "LBACK000.BYT").write_bytes(b"\1" * 64000)
    (folder / "lback001.byt").write_bytes(b"\0" * 64000)


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with pictures in it, as the config file names it."""
    if game_id == "u5laz":
        import tomli_w

        monkeypatch.setattr(_stores, "drives", lambda: [])
        monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
        config_path = workspace / "titan.toml"
        text = tomli_w.dumps({game_id: _tanks(workspace)})
        config_path.write_text(text, encoding="utf-8")
        config = _config.load_config(str(config_path))
        return config_path, config, _meta.list_flavors(game_id, config)[0]
    config_path, config, _ = _palette_install(game_id, workspace)
    base = workspace / "game"
    if game_id == "u6":
        _tile_objects(base, game_id)
        faces = {0: b"\5" * 3584, 1: b"\6" * 3584}
        (base / "PORTRAIT.A").write_bytes(_library(faces, sized=False))
        (base / "PORTRAIT.B").write_bytes(_library({0: b"\7" * 3584}, sized=False))
        (base / "PORTRAIT.Z").write_bytes(_library({0: b"\x08" * 3584}, sized=False))
        people = {
            0: b"\xff\1Iolo\xf1\xf2", 1: b"\xff\3Lord_British\xf1\xf2",
            2: b"\xff\x82Pushme_Pullyu\xf1\xf2",
        }  # fmt: skip
        (base / "CONVERSE.A").write_bytes(_library(people, sized=False))
        for name, frames in (
            ("VELLUM1.SHP", [_frame(1), _frame(2)]),
            ("MAINMENU.SHP", [_frame(3)]),
            ("U6MCGA.PTR", [_frame(4), _frame(5)]),
            ("GYPSY.SHP", [_frame(5)]),
            ("INTRO.SHP", [_frame(5)]),
            ("END.SHP", [_frame(5)]),
        ):
            data = _library(dict(enumerate(frames)))
            (base / name).write_bytes(_lzw(data))
        logo = _library({0: _frame(5), 69: _frame(5)})
        (base / "INTRO_1.SHP").write_bytes(_lzw(logo))
        (base / "PAPER.BMP").write_bytes(_lzw(struct.pack("<2H", 3, 2) + b"\6" * 6))
    elif game_id == "md":
        folder = engine_folder(base, game_id)
        _tile_objects(folder, game_id)
        (folder / "MDFACES.LZC").write_bytes(
            martian_library([None, _u7_shape(5), _u7_shape(6)])
        )
        (folder / "MDINV.LZC").write_bytes(martian_library([_u7_shape(7, 8)]))
        for name, shapes in (
            ("MDSCREEN.LZC", [_u7_shape(1), _u7_shape(2, 3)]),
            ("MDMENU.LZC", [_u7_shape(4)]),
            ("MDCURSOR.PTR", [_u7_shape(5, 6)]),
            ("TITLE.LZC", [_u7_shape(5)]),
            ("CREDITS.LZC", [_u7_shape(5)]),
            ("SCENE1.LZC", [_u7_shape(5, 6)]),
            ("CREATE.LZC", [_u7_shape(5)]),
            ("MDREAM.LZC", [_u7_shape(5)]),
            ("ENDGAME.LZC", [_u7_shape(5)]),
            ("MIDGAME1.LZC", EVENT),
        ):
            (folder / name).write_bytes(martian_library([*shapes]))
        (folder / "TALK.LZC").write_bytes(
            martian_library([b"\xff\2Nellie_Bly\xf1\xf2"])
        )
    elif game_id == "se":
        folder = engine_folder(base, game_id)
        _tile_objects(folder, game_id)
        for name, shapes in (
            ("FACES.LZC", [_u7_shape(5), _u7_shape(6), None]),
            ("SCREEN.LZC", [_u7_shape(1)]),
            ("BKGRND.LZC", [_u7_shape(2, 3), _u7_shape(4)]),
            ("SECURSOR.PTR", [_u7_shape(5, 6)]),
            ("TITLE.LZC", [_u7_shape(5)]),
            ("INTRO.LZC", [_u7_shape(5, 6)]),
            ("CREATE.LZC", [_u7_shape(5), _u7_shape(5)]),
            ("MIDGAME1.LZC", SAVAGE_EVENT),
            ("MIDGAME3.LZC", [*SAVAGE_EVENT[:3], _u7_shape(7, 8)]),
            ("ENDGAME.LZC", [_u7_shape(5)]),
        ):
            (folder / name).write_bytes(martian_library([*shapes]))
        # Whose the first two portraits are: person 1 has no conversation.
        talk = [b"\xff\2Yolaru\xf1\xf2"]
        (folder / "TALK.LZC").write_bytes(martian_library([*talk]))
    elif game_id in ("uw1", "uw2"):
        data = base / "DATA"
        (data / "OBJECTS.GR").write_bytes(_gr(1, None, 3))
        (data / "charhead.gr").write_bytes(_gr(4, 5))
        if game_id == "uw1":
            for name, size in (("W64", 64), ("F32", 32), ("W16", 16), ("F16", 16)):
                (data / f"{name}.TR").write_bytes(_tr(size, 6, 7))
        else:
            (data / "T64.TR").write_bytes(_tr(64, 6, 7))
        for name in ("DOORS", "TMOBJ", "TMFLAT"):
            (data / f"{name}.GR").write_bytes(_gr(8))
        panel, strip = (83 * 114, 360) if game_id == "uw1" else (79 * 112, 336)
        (data / "PANELS.GR").write_bytes(
            struct.pack("<BH2I", 1, 2, 11, 11 + panel) + b"\3" * (panel + strip)
        )
        for name in ("CONVERSE", "LFTI", "OPBTN", "COMPASS", "SPELLS", "CURSORS"):
            (data / f"{name}.GR").write_bytes(_gr(9, 10))
        blank = b"\5" * 64000
        if game_id == "uw1":
            (data / "MAIN.BYT").write_bytes(blank)
            (data / "OPSCR.BYT").write_bytes(blank)
        else:
            (data / "BYT.ARK").write_bytes(_uw2_ark({0: blank, 4: blank}))
            _backgrounds(base / "CUTS")
        (data / "STRINGS.PAK").write_bytes(b"")
        characters = [""] * 17 + ["Bragit", "Vernix"]
        textures = ["a_stone wall", "a_door"] + [""] * 507 + ["water", "a_dirt floor"]
        strings = GameStrings(
            {
                4: ["a_hand axe&hand axes", "", "a_torch"],
                7: characters,
                10: textures,
            }
        )
        monkeypatch.setattr(
            "titan._uw_pictures.GameStrings.from_file", lambda path: strings
        )
    elif game_id in ("u7bg", "u7si"):
        static = base / "STATIC"
        tiles = bytes([6]) * 64 + bytes([7]) * 64
        shapes = {149: tiles, 150: _u7_shape(1, 2), 200: _u7_shape(3)}
        _u7_file(static / "SHAPES.VGA", shapes)
        _u7_file(static / "FACES.VGA", {1: _u7_shape(4)})
        names = {149: b"grass\0", 150: b"sword\0", 200: b"anvil\0"}
        _u7_file(static / "TEXT.FLX", names)
        # Without Exult's list of which container opens which window.
        monkeypatch.setattr("titan.u7.install.find_exult_flx", lambda name: None)
        _u7_file(static / "GUMPS.VGA", {1: _u7_shape(5), 2: _u7_shape(6, 7)})
        (static / "POINTERS.SHP").write_bytes(_u7_shape(8, 9))
        menu = {0: _u7_shape(1), 2: _u7_shape(2, 3), 3: b"Avatar\r\nKnock"}
        if game_id == "u7bg":
            double = bytes(part for value in _vga(9) for part in (value, 0))
            colors = {n: _vga(30 + n) for n in range(6)} | {6: double}
            _u7_file(static / "INTROPAL.DAT", colors)
            shown = {13: _u7_shape(5), 14: _u7_shape(5, 6), 19: _noise()}
            _u7_file(static / "ENDSHAPE.FLX", shown)
        else:
            menu |= {1: _vga(11), 26: _vga(9)}
            films = [
                (b"FLIC", b"film", flic([flic_colors(5, (n, 0, 63))])) for n in range(5)
            ]
            face = (b"SHAP", b"guardian", _u7_shape(5, 5))
            (static / "INTRO.DAT").write_bytes(u7_scenes(*films, face))
        _u7_file(static / "MAINSHP.FLX", menu)
    elif game_id == "u8":
        archive = FlexArchive()
        archive.records = [_u8_shape(1, 2), b"", _u8_shape(3)]
        static = base / "ENGLISH" / "STATIC"
        archive.save(str(static / "U8SHAPES.FLX"))
        archive.records = [b"", b"", b"", _u8_shape(4), _u8_shape(5, 6)]
        archive.save(str(static / "U8GUMPS.FLX"))
        (static / "U8MOUSE.SHP").write_bytes(_u8_shape(7, 8))
    elif game_id == "uo":
        art = {
            1: struct.pack("<1012H", *[31] * 1012),
            0x4000 + 1: _static_art(3, 2, 0x7C00),
            0x4000 + 5: _static_art(4, 4, 31),
        }
        textures = {
            2: struct.pack("<4096H", *[31] * 4096),
            4: struct.pack("<16384H", *[31] * 16384),
        }
        lights = {3: (bytes((1, 31, 255, 224, 0, 32)), 2 << 16 | 3)}
        gumps = {2: _gump(3, 31, 0), 50001: _gump(4, 31), 60001: _gump(5, 31)}
        gumps[7] = (bytes(8), 0)  # one that was taken out
        for index, body, records, count in (
            ("artidx", "art", {n: (data, 0) for n, data in art.items()}, 0x4000 + 8),
            ("texidx", "texmaps", {n: (data, 0) for n, data in textures.items()}, 9),
            ("lightidx", "light", lights, 9),
            ("gumpidx", "gumpart", gumps, 60002),
        ):
            data = _mul(records, count)
            (base / f"{index}.mul").write_bytes(data[0])
            (base / f"{body}.mul").write_bytes(data[1])
        land = {1: ("grass", 2), 2: ("grass", 2), 3: ("jungle", 2)}
        items = {1: "chair", 2: "robe", 3: "fancy robe"}
        (base / "tiledata.mul").write_bytes(_tiledata(land, items, {2: 1, 3: 1}))
    else:
        static = base / "static"
        write_flx(static / "sappear.flx", [b"", _model_bytes((1025, 1028))])
        picture = _build_entry(
            1, 2, 0, 0, struct.pack("<2H", 0xF800, 0x07E0), anchor_x=1
        )
        used = (0, 3, 512, 600, 654, 1024, 1025, 1026, 1028, 1030, 7010)
        write_flx(static / "bitmap16.flx", dict.fromkeys(used, picture), count=7100)
        write_flx(static / "misctext.flx", {102: _string("E - Stone")}, count=400)
        write_flx(static / "bitmapsh.flx", [b"", b""])
        write_flx(static / "texture16.9", {1: picture, 2: picture}, count=4)
        write_flx(
            static / "TYPENAME.FLX",
            [
                _type_name("Lamp"),
                _type_name("Red potion", object_icon_id=1030),
                _type_name("Blue potion", object_icon_id=1030),
            ],
        )
        models = [1, *[0] * 8191]
        types = b"".join(
            struct.pack("<IHHHBBBBH", 0, 0, m, 0, 0, 0, 0, 0, 0) for m in models
        )
        (static / "TYPES.DAT").write_bytes(struct.pack("<II", 1, 0) + types)
    return config_path, config, _meta.list_flavors(game_id, config)[0]


OBJECTS = [(1, "sword", 2), (2, "dragon", 1), (4, "junk", 1530)]
_LOOK = (
    (99, "grass"),
    (511, "nothing"),
    (513, "sword"),
    (517, "dragon"),
    (2047, "junk"),
)
TILES = {
    "ground": [
        (n, "grass" if n < 100 else "nothing", 4 if n == 5 else 1) for n in range(256)
    ],
    "all": [
        (n, next(name for last, name in _LOOK if n <= last), 1) for n in range(2048)
    ],
}
UW_GUMPS = {
    "windows": [(0, "PANELS.GR, 0", 1), (1, "PANELS.GR, 1", 1)]
    + [(2, "CONVERSE.GR, 0", 1), (3, "CONVERSE.GR, 1", 1)],
    "buttons": [(0, "LFTI.GR, 0", 1), (1, "LFTI.GR, 1", 1)]
    + [(2, "OPBTN.GR, 0", 1), (3, "OPBTN.GR, 1", 1)],
    **{
        key: [(0, f"{name}.GR, 0", 1), (1, f"{name}.GR, 1", 1)]
        for key, name in (
            ("gauges", "COMPASS"),
            ("icons", "SPELLS"),
            ("pointers", "CURSORS"),
        )
    },
}
FITTINGS = {key: [(0, "", 1)] for key in ("doors", "furniture", "switches")}
WALLS = [(0, "stone wall", 1), (1, "door", 1)]
FLOORS = [(0, "dirt floor", 1), (1, "water", 1)]
SETS = {
    "u5laz": {
        "sprites": {
            "items": [(0, "b_gui_ankh", 1), (1, "b_gui_sword", 1)],
            "portraits": [(0, "b_uvl_gui_por_ann", 1)],
        },
        "tiles": {
            "ground": [(0, "b_t_fence", 1), (1, "b_t_grass", 1), (2, "b_t_wall", 1)],
            "objects": [(0, "b_i_lamp", 1)],
            "people": [(0, "b_c_man", 1)],
            "effects": [(0, "b_pb_word", 1)],
        },
        "gumps": {
            "windows": [(0, "b_gui_archery", 1), (1, "b_gui_button", 1)]
            + [(2, "b_gui_lens", 1)],
            "menu": [(0, "b_gui_quit", 1)],
            "pointers": [(0, "b_gui_hand", 1)],
        },
        "scenes": {
            "introduction": [(0, "b_gui_gypsy", 1), (1, "b_gui_intro_01", 1)],
            "ending-good": [(0, "b_gui_end_01", 1)],
            "ending-evil": [(0, "b_gui_end_02", 1)],
            "chapters": [(0, "b_gui_nis_ch01", 1)],
        },
    },
    "u6": {
        "sprites": {
            "objects": OBJECTS,
            # The first is somebody else's than the Avatar, who has those after them.
            "portraits": [(0, "Pushme Pullyu", 1), (1, "", 1), (2, "Lord British", 1)]
            + [(3, "Avatar", 1)],
        },
        "tiles": TILES,
        "gumps": {
            "windows": [(0, "VELLUM1.SHP, 0", 1), (1, "VELLUM1.SHP, 1", 1)]
            + [(2, "PAPER.BMP", 1)],
            "menu": [(0, "MAINMENU.SHP", 1)],
            "pointers": [(0, "U6MCGA.PTR, 0", 1), (1, "U6MCGA.PTR, 1", 1)],
        },
        "scenes": {
            "introduction": [(0, "INTRO_1.SHP, 0", 1), (1, "INTRO_1.SHP, 69", 1)],
            "creation": [(0, "GYPSY.SHP", 1)],
            "rescue": [(0, "INTRO.SHP", 1)],
            "ending": [(0, "END.SHP", 1)],
        },
    },
    "md": {
        "sprites": {
            "objects": OBJECTS,
            "portraits": [(1, "Avatar", 1), (2, "Nellie Bly", 1)],
            "figures": [(0, "", 2)],
        },
        "tiles": TILES,
        "gumps": {
            "windows": [(0, "MDSCREEN.LZC, 0", 1), (1, "MDSCREEN.LZC, 1", 2)],
            "menu": [(0, "MDMENU.LZC", 1)],
            "pointers": [(0, "", 1), (1, "", 1)],
        },
        "scenes": {
            "title": [(0, "TITLE.LZC", 1), (1, "CREDITS.LZC", 1)],
            "introduction": [(0, "SCENE1.LZC", 2)],
            "creation": [(0, "CREATE.LZC", 1)],
            "events": [(0, "MIDGAME1.LZC, 4", 1), (1, "MIDGAME1.LZC, 9", 1)]
            + [(2, "MIDGAME1.LZC, 10", 2)],
            "obelisks": [(0, "MDREAM.LZC", 1)],
            "ending": [(0, "ENDGAME.LZC", 1)],
        },
    },
    "se": {
        "sprites": {
            "objects": OBJECTS,
            "portraits": [(0, "", 1), (1, "Yolaru", 1)],
        },
        "tiles": TILES,
        "gumps": {
            "windows": [(0, "SCREEN.LZC", 1), (1, "BKGRND.LZC, 0", 2)]
            + [(2, "BKGRND.LZC, 1", 1)],
            "pointers": [(0, "", 1), (1, "", 1)],
        },
        "scenes": {
            "title": [(0, "TITLE.LZC", 1)],
            "introduction": [(0, "INTRO.LZC", 2)],
            "creation": [(0, "CREATE.LZC, 0", 1), (1, "CREATE.LZC, 1", 1)],
            "events": [(0, "MIDGAME1.LZC, 3", 1), (1, "MIDGAME3.LZC, 3", 2)],
            "ending": [(0, "ENDGAME.LZC", 1)],
        },
    },
    "uw1": {
        "sprites": {
            "objects": [(0, "hand axe", 1), (2, "torch", 1)],
            "portraits": [(0, "Bragit", 1), (1, "Vernix", 1)],
        },
        "tiles": {
            "walls": WALLS,
            "floors": FLOORS,
            "walls-small": WALLS,
            "floors-small": FLOORS,
            **FITTINGS,
        },
        "gumps": {
            **UW_GUMPS,
            "screens": [(0, "The game's screen", 1), (1, "Title", 1)],
        },
    },
    "u7bg": {
        "sprites": {
            "objects": [(150, "sword", 2), (200, "anvil", 1)],
            "portraits": [(1, "", 1)],
        },
        "tiles": {"ground": [(149, "grass", 2)]},
        "gumps": {
            "windows": [(1, "", 1), (2, "", 2)],
            "pointers": [(0, "", 1), (1, "", 1)],
            "menu": [(0, "", 1), (2, "", 2)],
        },
        "scenes": {
            "introduction": [(13, "Ultima VII", 1), (14, "Butterfly", 2)]
            + [(19, "Noise on the screen", 1)],
        },
    },
    "u8": {
        "sprites": {"objects": [(0, "", 2), (2, "", 1)]},
        "tiles": {},
        "gumps": {
            "windows": [(3, "BAG", 1), (4, "BARREL", 2)],
            "pointers": [(0, "", 1), (1, "", 1)],
        },
    },
    "uo": {
        "sprites": {"objects": [(1, "chair", 1), (5, "", 1)]},
        "tiles": {
            "ground": [(1, "grass", 1)],
            "slopes": [(2, "grass, jungle", 1), (4, "", 1)],
            "lights": [(3, "", 1)],
        },
        "gumps": {
            "windows": [(2, "", 1)],
            "clothes-male": [(50001, "robe, fancy robe", 1)],
            "clothes-female": [(60001, "robe, fancy robe", 1)],
        },
    },
    "u9": {
        "sprites": {"items": [(1030, "Red potion, Blue potion", 1)]},
        "tiles": {
            "ground": [(0, "", 1), (3, "", 1)],
            "objects": [(1024, "", 1), (1025, "Lamp", 1), (1026, "", 1)]
            + [(1028, "Lamp", 1)],
            "map-9": [(1, "1, 0", 1), (2, "0, 1", 1)],
        },
        "gumps": {
            "windows": [(512, "", 1), (600, "", 1), (654, "Stone", 1), (7010, "", 1)],
        },
    },
}
SETS["uw2"] = {
    "sprites": SETS["uw1"]["sprites"],
    "tiles": {
        "walls": [(0, "stone wall, dirt floor", 1), (1, "door, water", 1)],
        **FITTINGS,
    },
    "gumps": {**UW_GUMPS, "screens": [(0, "Map", 1), (1, "The game's screen", 1)]},
    "scenes": {"cutscenes": [(0, "Ending", 1)]},
}
SETS["u7si"] = SETS["u7bg"] | {"scenes": {"introduction": [(0, "The Guardian", 2)]}}


@pytest.mark.parametrize("subject", ["sprites", "tiles", "gumps", "scenes"])
@pytest.mark.parametrize("game_id", GAMES)
def test_a_games_pictures_are_listed_and_drawn(
    game_id: str, subject: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    sets = _meta.list_pictures(flavor, config, subject)
    expected = SETS[game_id].get(subject, {})
    assert [info.key for info in sets] == list(expected)
    assert bool(sets) == _meta.has_pictures(game_id, subject)
    palettes = {palette.key: palette for palette in _meta.list_palettes(flavor, config)}
    for info in sets:
        assert info.subject == subject and info.title and info.noun
        assert (
            info.path.is_file()
            and info.notes[0].casefold() == info.path.name.casefold()
        )
        assert info.args == {"picture_set": info.key, "numbers": "", "palette_name": ""}
        pictures = info.open()
        found = [(p.index, p.name, p.frames) for p in pictures.pictures]
        assert found == expected[info.key]
        for index, _name, count in found:
            frames = pictures.frames(index)
            assert len(frames) == count
            for frame in frames[:20]:
                assert frame.image.mode == "RGBA" and frame.image.width > 0
                assert frame.image.getbbox() or game_id == "u5laz"
            if info.palette in palettes:  # the one it's drawn with
                same = ColorTable(palettes[info.palette].colors)
                [again, *_] = pictures.frames(index, same)
                assert again.image.tobytes() == frames[0].image.tobytes()
        if info.palette:
            assert info.palette in (*palettes, _meta.OWN_PALETTE)
            white = pictures.frames(found[0][0], ColorTable([(255, 255, 255)] * 256))
            assert white[0].image.getpixel((0, 0)) == (255, 255, 255, 255)


def _picture_sets(flavor: _meta.Flavor, config: dict) -> list[_meta.PictureSetInfo]:
    """All the game's sets but its fonts, which ``tests/test_fonts.py`` has."""
    sets = _meta.list_pictures(flavor, config)
    return [info for info in sets if info.subject != "fonts"]


def test_a_games_sets_all_have_keys_and_titles_of_their_own(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id in GAMES:
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        sets = _picture_sets(flavor, config)
        assert len({info.key for info in sets}) == len(sets), game_id
        assert len({info.title for info in sets}) == len(sets), game_id
        order = [[*_meta.PICTURE_COMMANDS].index(info.subject) for info in sets]
        assert order == sorted(order)


def _frames(
    game_id: str, key: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> PictureSet:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    [info] = [i for i in _meta.list_pictures(flavor, config) if i.key == key]
    return info.open()


def test_moving_ground_shows_the_tiles_it_goes_through(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ground = _frames("u6", "ground", workspace, monkeypatch)
    moving = [frame.image.tobytes() for frame in ground.frames(5)]
    assert moving == [ground.frames(n)[0].image.tobytes() for n in range(16, 20)]


def test_ground_in_tanks_is_the_right_way_up_and_solid(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The bottom row is stored first, and alpha counts only where a file says so."""
    ground = _frames("u5laz", "ground", workspace, monkeypatch)
    corners = [(0, 0), (0, 1)]
    looks = {
        picture.name: [ground.frames(n)[0].image.getpixel(at) for at in corners]
        for n, picture in enumerate(ground.pictures)
    }
    assert looks == {
        "b_t_fence": [(0, 9, 0, 0), (9, 0, 0, 0)],
        "b_t_grass": [(0, 9, 0, 255), (9, 0, 0, 255)],
        "b_t_wall": [(1, 2, 3, 255), (1, 2, 3, 255)],
    }


def test_lazarus_goes_over_dungeon_siege(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u5laz", workspace, monkeypatch)
    sets = {info.key: info.open() for info in _meta.list_pictures(flavor, config)}
    [lamp] = sets["objects"].frames(0)
    assert lamp.image.getpixel((0, 0)) == (2, 2, 2, 255)
    # A Photoshop file has its top row first, and stands back for a RAW of its name.
    [ann] = sets["portraits"].frames(0)
    assert [ann.image.getpixel((0, y)) for y in (0, 1)] == [
        (9, 0, 0, 255),
        (0, 9, 0, 255),
    ]
    assert sets["items"].frames(0)[0].image.getpixel((0, 0)) == (200, 100, 50, 255)
    notes = {p.name: p.note for pictures in sets.values() for p in pictures.pictures}
    assert notes["b_i_lamp"] == notes["b_gui_ankh"] == "From Lazarus"
    assert notes["b_pb_word"] == "From Lazarus, Stored mirrored"
    assert notes["b_gui_sword"] == notes["b_t_grass"] == ""


def test_a_regions_ground_is_the_right_way_up(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    red, green = (255, 0, 0, 255), (0, 255, 0, 255)
    for key, colors in (("ground", (red, green)), ("map-9", (green, red))):
        folder = workspace / key
        folder.mkdir()
        pictures = _frames("u9", key, folder, monkeypatch)
        [frame] = pictures.frames(pictures.pictures[0].index)
        assert (frame.image.getpixel((0, 0)), frame.image.getpixel((0, 1))) == colors


def test_textures_no_model_uses_say_so(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    objects = _frames("u9", "objects", workspace, monkeypatch)
    unused = [p.index for p in objects.pictures if p.note == "No model uses it"]
    assert unused == [1024, 1026]


def test_the_spellbooks_pictures_are_with_the_windows(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u9", workspace, monkeypatch)
    texts = workspace / "game" / "static" / "misctext.flx"

    def names() -> dict[int, str]:
        [windows] = _meta.list_pictures(flavor, config, "gumps")
        return {p.index: p.name for p in windows.open().pictures if p.index > 600}

    assert names() == {654: "Stone", 7010: ""}
    # Two spells have the same one, and a file of other texts names none.
    write_flx(
        texts, {126: _string("E - Death"), 134: _string("E - Earthquake")}, count=400
    )
    archive = texts.with_name("bitmap16.flx")
    picture = U9FlxFile(archive).read_entry(600)
    write_flx(archive, {625: picture, 654: picture}, count=700)
    assert names() == {625: "Death, Earthquake", 654: ""}
    write_flx(texts, {2: _string("The gate is locked.")}, count=4)
    assert names() == {625: "", 654: ""}


def test_lights_get_brighter_and_count_down_above_31(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    [light] = _frames("uo", "lights", workspace, monkeypatch).frames(3)
    assert light.image.size == (2, 3)
    pixels = np.asarray(light.image)
    assert pixels[:, :, 0].tolist() == [[8, 248], [0, 248], [0, 248]]
    assert pixels[:, :, 3].tolist() == [[255, 255], [0, 255], [0, 255]]


def test_pictures_without_the_file_that_names_them(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, names in (
        ("uo", ["tiledata.mul"]),
        ("u9", ["TYPES.DAT", "TYPENAME.FLX", "misctext.flx"]),
        ("uw2", ["STRINGS.PAK"]),
    ):
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        for path in list((folder / "game").rglob("*")):
            if path.name in names:
                path.unlink()
        sets = _picture_sets(flavor, config)
        assert "ground" in [i.key for i in sets] or game_id == "uw2"
        for info in sets:
            pictures = info.open().pictures
            assert pictures, info.key
            if info.key != "map-9" and (game_id, info.subject) not in (
                ("uw2", "gumps"),
                ("uw2", "scenes"),
            ):
                assert not any(p.name for p in pictures), info.key


@pytest.mark.parametrize(
    ("game_id", "key", "palettes"),
    [
        ("u7bg", "menu", {0: _vga(9), 2: _vga(9)}),  # the first of a double palette
        ("u7si", "menu", {0: _vga(11), 2: _vga(9)}),  # the backdrop has another
        ("uw1", "buttons", {0: _vga(), 2: _vga(20)}),  # the title screen's
        ("uw1", "screens", {0: _vga(), 1: _vga(20)}),
        ("uw2", "screens", {0: _vga(7), 1: _vga()}),
        ("u6", "menu", {0: _vga(30)}),
        ("u6", "introduction", {0: _vga(31), 1: _vga(30)}),  # Origin's logo
        ("u6", "creation", {0: _vga(35)}),
        ("u6", "rescue", {0: _vga(37)}),
        ("md", "events", {0: _vga()}),
        ("se", "events", {0: _vga()}),
        ("u7bg", "introduction", {13: _vga(34), 14: _vga(34), 19: _vga(32)}),
    ],
)
def test_a_picture_is_drawn_in_the_palette_of_its_screen(
    game_id: str,
    key: str,
    palettes: dict[int, bytes],
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pictures = _frames(game_id, key, workspace, monkeypatch)
    places = {"menu": {0: 1, 2: 2}, "buttons": {0: 9, 2: 9}}
    if game_id == "u6":
        places["menu"] = {0: 3}
    for number, vga in palettes.items():
        color = places.get(key, {}).get(number, 5)
        wanted = tuple(v * 255 // 63 for v in vga[color * 3 : color * 3 + 3])
        [frame, *_] = pictures.frames(number)
        assert frame.image.getpixel((0, 0)) == (*wanted, 255), number


def test_scenes_with_the_palette_of_a_picture_or_a_film(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, key, number, wanted in (
        ("u6", "ending", 0, tuple(v * 4 for v in _vga(40)[15:18])),
        ("md", "title", 0, tuple(v * 4 for v in _vga(41)[15:18])),
        ("md", "title", 1, tuple(v * 4 for v in _vga(42)[15:18])),
        ("md", "ending", 0, tuple(v * 4 for v in _vga(42)[15:18])),
        ("se", "introduction", 0, tuple(v * 4 for v in _vga(43)[15:18])),
        ("se", "creation", 0, tuple(v * 4 for v in _vga(43)[15:18])),  # the menu
        ("se", "creation", 1, tuple(v * 4 for v in _vga(44)[15:18])),
        ("se", "title", 0, tuple(v * 4 for v in _vga(45)[15:18])),
        ("se", "ending", 0, tuple(v * 4 for v in _vga(44)[15:18])),
        ("u7si", "introduction", 0, (4 * 255 // 63, 0, 255)),  # of film 4
    ):
        folder = workspace / f"{game_id}-{key}-{number}"
        folder.mkdir()
        pictures = _frames(game_id, key, folder, monkeypatch)
        found = pictures.frames(number)[0].image.getpixel((0, 0))
        assert max(abs(a - b) for a, b in zip(found, (*wanted, 255))) <= 1, key


def test_what_is_said_at_an_event_goes_with_its_picture(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pictures = _frames("md", "events", workspace, monkeypatch).pictures
    assert [picture.note for picture in pictures] == [
        "You push with all your strength...",
        'The hatch flies off. "Air!"',
        "The Avatar, as a man and as a woman",
    ]
    pictures = _frames("se", "events", _again(workspace), monkeypatch).pictures
    assert [picture.note for picture in pictures] == ["The door opens."] * 2


def test_a_picture_in_pieces_is_put_together(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pictures = _frames("u5laz", "introduction", workspace, monkeypatch)
    alone, whole = pictures.pictures
    assert (alone.note, whole.note) == (
        "From Lazarus",
        "From Lazarus, 01_the_oak, 12 pieces",
    )
    [frame] = pictures.frames(whole.index)
    pixels = np.asarray(frame.image)
    # Four pieces across and three down, each the right way up.
    assert pixels[::2, ::2, 0].tolist() == [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]]
    assert (pixels[::2, :, 1] == 9).all() and not pixels[1::2, :, 1].any()

    # What goes past the edge of the screen isn't part of it.
    monkeypatch.setattr("titan.u5laz.picture_list._LAYOUTS", {12: (4, (7, 5))})
    [frame] = _frames("u5laz", "introduction", _again(workspace), monkeypatch).frames(1)
    assert frame.image.size == (7, 5)

    # One piece short: each is a picture of its own.
    monkeypatch.setattr("titan.u5laz.picture_list._LAYOUTS", {})
    left = _frames("u5laz", "introduction", _again(workspace), monkeypatch).pictures
    assert len(left) == 13 and left[1].name == "b_gui_intro_01_01"


def _again(workspace: Path) -> Path:
    """An empty folder for another install."""
    folder = workspace / f"again{len(list(workspace.iterdir()))}"
    folder.mkdir()
    return folder


def test_a_cutscenes_background_is_what_its_script_puts_together(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pictures = _frames("uw2", "cutscenes", workspace, monkeypatch)
    [picture] = pictures.pictures
    assert picture.note == "LBACK000.BYT, LBACK001.BYT"
    [frame] = pictures.frames(0)
    assert frame.image.size == (400, 201)
    red, black = (255, 0, 0, 255), (0, 0, 0, 255)
    places = {
        (0, 0): red,
        (79, 199): red,
        (80, 0): red,
        (80, 1): black,
        (399, 200): black,
    }
    for place, color in places.items():
        assert frame.image.getpixel(place) == color, place

    cuts = workspace / "game" / "CUTS"
    (cuts / "CS002.N00").write_bytes(
        struct.pack("<9h", 0, 20, 999, 999, 0, 0, 22, 0, 0)
    )
    config = _config.load_config(str(workspace / "titan.toml"))
    [flavor] = _meta.list_flavors("uw2", config)
    [info] = _meta.list_pictures(flavor, config, "scenes")
    assert not info.open().pictures  # the script breaks off before its first piece


def test_a_window_is_called_after_what_opens_it(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u7bg", workspace, monkeypatch)
    opens = {150: (1, "x"), 200: (1, "x"), 149: (2, "x"), 201: (2, "x")}
    found = U7ContainerGumps(mappings=opens)
    monkeypatch.setattr(
        "titan.u7.picture_list.load_u7_container_gumps", lambda *a, **k: found
    )
    [windows] = [i for i in _meta.list_pictures(flavor, config) if i.key == "windows"]
    assert [p.name for p in windows.open().pictures] == ["sword, anvil", "grass"]


def test_gumps_are_the_same_from_either_kind_of_client(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The newer one packs them, each with its size, and has an entry even for none."""
    _, config, flavor = _configured("uo", workspace, monkeypatch)

    def shown() -> dict:
        return {
            (info.key, picture.index): pictures.frames(picture.index)[0].image.tobytes()
            for info in _meta.list_pictures(flavor, config, "gumps")
            for pictures in [info.open()]
            for picture in pictures.pictures
        }

    before = shown()
    records = {2: _gump(3, 31, 0), 50001: _gump(4, 31), 60001: _gump(5, 31)}
    entries = [
        (number, struct.pack("<2I", extra >> 16, extra & 0xFFFF) + data)
        for number, (data, extra) in records.items()
    ]
    names = "build/gumpartlegacymul/{:08d}.tga"
    base = workspace / "game"
    (base / "gumpartLegacyMUL.uop").write_bytes(
        _uop([(names.format(n), data) for n, data in [*entries, (7, bytes(8))]])
    )
    (base / "gumpart.mul").unlink()
    assert shown() == before and len(before) == 3
    [first, *_] = before.values()
    assert first[:4] == bytes((0, 0, 255, 255)) and first[-4:] == bytes(4)


def test_a_part_of_the_screen_that_is_cut_off(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = workspace / "game"
    for game_id, key, name, data in (
        ("u6", "windows", "PAPER.BMP", _lzw(struct.pack("<2H", 300, 200) + bytes(9))),
        ("u6", "menu", "MAINMENU.SHP", _lzw(_library({0: _frame(3)[:-5]}))),
        ("uw1", "screens", "DATA/OPSCR.BYT", bytes(63999)),
        ("uw1", "windows", "DATA/PANELS.GR", struct.pack("<BHI", 1, 1, 7) + bytes(99)),
    ):
        if base.exists():
            shutil.rmtree(base)
        _, config, flavor = _configured(game_id, workspace, monkeypatch)
        (base / name).write_bytes(data)
        [info] = [i for i in _meta.list_pictures(flavor, config) if i.key == key]
        with pytest.raises(InvalidDataError):
            info.open()


def test_big_things_are_one_frame_placed_at_their_last_tile(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u6", workspace, monkeypatch)
    objects = _meta.list_pictures(flavor, config)[0].open()
    [dragon] = objects.frames(2)
    assert dragon.image.size == (32, 32) and dragon.anchor == (16, 16)
    corners = [
        dragon.image.getpixel(place) for place in ((16, 16), (0, 16), (16, 0), (0, 0))
    ]
    colors = _meta.list_palettes(flavor, config)[0].colors
    assert corners == [(*colors[1 + n % 200], 255) for n in (517, 516, 515, 514)]
    assert [frame.anchor for frame in objects.frames(1)] == [(0, 0), (0, 0)]


def test_anchors_are_where_the_game_puts_them(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, anchor in (
        ("u7bg", (1, 1)),
        ("u8", (1, 1)),
        ("uo", (1, 1)),
        ("u9", (1, 0)),
    ):
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        pictures = _meta.list_pictures(flavor, config)[0].open()
        [frame, *_] = pictures.frames(pictures.pictures[0].index)
        assert frame.anchor == anchor, game_id


def test_a_frame_alone_has_no_table_of_frames() -> None:
    [frame] = U7Shape.from_frame(_frame(5, size=(4, 3))).frames
    assert frame.pixels is not None and frame.pixels.tolist() == [[5] * 4] * 3
    assert (frame.hotspot_x_from_left, frame.hotspot_y_from_top) == (1, 1)
    for damaged in (b"", bytes(7), _frame(5)[:-3], _u7_shape(5)):
        with pytest.raises(InvalidDataError):
            U7Shape.from_frame(damaged)


@pytest.mark.parametrize("game_id", GAMES)
def test_a_damaged_or_missing_file(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One set after the other loses its file; the others are still listed."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    for info in _picture_sets(flavor, config):
        # As a front end meets it: listed when the game was opened, damaged since.
        path, data = info.path, info.path.read_bytes()
        path.write_bytes(b"\xff" * 5)
        if game_id == "uo":  # its indexes still list the pictures
            assert info.open().pictures == (), info.key
        else:
            with pytest.raises((InvalidDataError, OSError)):
                info.open()
        path.unlink()
        left = [
            (other.key, other.path) for other in _meta.list_pictures(flavor, config)
        ]
        assert (info.key, path) not in left
        path.write_bytes(data)
        assert info.open().pictures


def test_games_and_installs_without_pictures(workspace: Path) -> None:
    for subject, games in (
        ("sprites", ["akalabeth", *EARLY, *GAMES]),
        ("tiles", ["akalabeth", *EARLY, *(g for g in GAMES if g not in WITHOUT_TILES)]),
        ("gumps", [*WITH_WINDOWS, *GAMES]),
        ("scenes", [*EARLY, *WITH_SCENES]),
    ):
        listed = [g.id for g in _meta.GAMES if _meta.has_pictures(g.id, subject)]
        assert listed == games
        assert _meta.picture_command("u3nes", subject) is None
    assert _meta.picture_command("u8", "tiles") is None
    assert not _meta.has_pictures("u6", "maps")
    for game in _meta.GAMES:
        missing = _meta.Flavor(game.id, "x", "x", "install")
        assert _meta.list_pictures(missing, {}) == []


def test_a_mods_sprites_lie_over_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, base = _configured("u7si", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    patch.mkdir(parents=True)
    _u7_file(patch / "shapes.vga", {200: _u7_shape(9, 9, 9), 1100: _u7_shape(8)})
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7si", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "si", "mod": "mymod"},
    )  # fmt: skip
    _u7_file(patch / "mainshp.flx", {2: _u7_shape(4)})
    (patch / "pointers.shp").write_bytes(_u7_shape(8))
    own = u7_scenes(*[(b"VOCF", b"", b"")] * 5, (b"SHAP", b"guardian", _u7_shape(6)))
    (patch / "intro.dat").write_bytes(own)
    sets = {info.key: info for info in _meta.list_pictures(flavor, config)}
    objects, portraits, ground = (
        sets[key] for key in ("objects", "portraits", "ground")
    )
    assert objects.notes == ("shapes.vga", "With changes from My Mod")
    assert portraits.notes == ("FACES.VGA",)
    found = [(p.index, p.name, p.frames, p.note) for p in objects.open().pictures]
    assert found == [
        (150, "sword", 2, ""),
        (200, "anvil", 3, "From My Mod"),
        (1100, "", 1, "From My Mod"),
    ]
    [grass] = ground.open().pictures
    assert (grass.index, grass.frames, grass.note) == (149, 2, "")
    assert sets["pointers"].notes == ("pointers.shp", "From My Mod")
    assert len(sets["pointers"].open()) == 1
    assert sets["menu"].notes == ("mainshp.flx", "With changes from My Mod")
    found = [(p.index, p.frames, p.note) for p in sets["menu"].open().pictures]
    assert found == [(0, 1, ""), (2, 1, "From My Mod")]
    assert sets["windows"].notes == ("GUMPS.VGA",)
    face = sets["introduction"]
    assert face.notes == ("intro.dat", "With changes from My Mod")
    assert [p.frames for p in face.open().pictures] == [1]  # over the game's own film


# -- the commands --------------------------------------------------------------------------


def _run(config: Path, *argv: str):
    return CliRunner().invoke(app, ["--config", str(config), *argv])


def _options(game_id: str) -> list[str]:
    option = _meta.get_game(game_id).game_option  # type: ignore[union-attr]
    return ["--game", option] if option else []


COMMANDS = {"sprites": "sprite", "tiles": "tileset"}
COMMANDS |= {"gumps": "gumpset", "scenes": "sceneset", "fonts": "fontset"}


def test_every_game_with_pictures_has_the_commands() -> None:
    root = typer.main.get_command(app)
    for subject, start in COMMANDS.items():
        for game in _meta.GAMES:
            if game.config_section is None:  # shares its group with Ultima III for DOS
                continue
            commands = root.commands[game.cli_group].commands
            path = _meta.picture_command(game.id, subject)
            assert (path is None) != (f"{start}-export" in commands), game.id
            if path is None:
                continue
            assert path == (game.cli_group, f"{start}-export")
            assert f"{start}-list" in commands
            params = {param.name for param in commands[path[1]].params}
            assert {
                "picture_set", "numbers", "palette_name", "sheet", "scale",
            } <= params  # fmt: skip
            info = _meta.command_meta(*path)
            assert info is not None
            assert (info.subject, info.action) == (subject, "export")
        for name in (
            f"{start}-list",
            f"{start}-export",
        ):  # a front end fills in the mod
            assert _meta.command_meta("u7", name).params["mod"] == "mod"  # type: ignore[union-attr]


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_the_pictures(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, pictures' numbers in ``numbers``."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    for info in _picture_sets(flavor, config):
        pictures = info.open()
        index = [p.index for p in pictures.pictures if p.frames < 20][-1]
        path = _meta.picture_command(game_id, info.subject)
        command = [*path, info.args["picture_set"], *_options(game_id)]  # type: ignore[misc]
        option = "pictures" if info.subject == "scenes" else info.subject
        result = _run(config_path, *command, f"--{option}", f"{index}")
        assert result.exit_code == 0, result.output
        assert f"Exported 1 {info.noun} from {info.title}" in result.output
        folder, *files = map(
            Path, json.loads(results.read_text(encoding="utf-8"))["outputs"]
        )
        own = "/".join([command[1], *_options(game_id)[1:], info.key])
        assert folder.as_posix().endswith(f"/{command[0]}/exports/{own}")
        images = sorted(file for file in files if file.suffix == ".png")
        expected = pictures.frames(index)
        assert len(images) == len(expected)
        for file, frame in zip(images, expected):
            with Image.open(file) as image:
                assert image.tobytes() == frame.image.tobytes()


def test_sprite_list_shows_sets_and_sprites(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u7si", workspace, monkeypatch)
    command = ["u7", "sprite-list", "--game", "si"]
    result = _run(config, *command)
    assert result.exit_code == 0 and "Objects and people; SHAPES.VGA" in result.output
    rows = json.loads(_run(config, *command, "--format", "json").output)
    assert [(row["key"], row["palette"]) for row in rows] == [
        ("objects", "slot:0"),
        ("portraits", "slot:0"),
    ]
    result = _run(config, *command, "objects")  # by key, or by title below
    assert "2 sprites" in result.output and "sword" in result.output
    document = json.loads(
        _run(config, *command, "objects AND people", "--format", "json").output
    )
    assert document["pictures"][0] == {
        "index": 150, "name": "sword", "frames": 2, "note": "",
    }  # fmt: skip
    # The ground's tiles are the other subject's.
    assert "ground" not in _run(config, *command).output
    tiles = ["u7", "tileset-list", "--game", "si"]
    result = _run(config, *tiles)
    assert "Ground; SHAPES.VGA" in result.output and "portraits" not in result.output
    result = _run(config, *tiles, "ground")
    assert "1 tiles" in result.output and "grass" in result.output
    rows = json.loads(
        _run(config, "u7", "gumpset-list", "--game", "si", "--format", "json").output
    )
    assert [(row["key"], row["palette"]) for row in rows] == [
        ("windows", "slot:0"),
        ("pointers", "slot:0"),
        ("menu", _meta.OWN_PALETTE),
    ]


def test_sprite_export_options(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _configured("u7bg", workspace, monkeypatch)
    command = ["u7", "sprite-export", "objects", "-o"]
    result = _run(config, *command, "all", "--sheet", "--scale", "2")
    assert result.exit_code == 0 and "Exported 2 sprites" in result.output
    names = sorted(file.name for file in (workspace / "all").iterdir())
    assert names == ["0150.png", "0200.png", "pictures.csv"]
    with Image.open(workspace / "all" / "0150.png") as sheet:
        assert sheet.size == ((3 + 1 + 3) * 2, 2 * 2)

    result = _run(config, *command, "some", "--sprites", "100-150,200")
    assert "50 of these numbers have no sprite" in result.output
    assert "Exported 2 sprites" in result.output

    [first, second, last] = _meta.list_palettes(flavor)
    for name in (last.key, last.key.partition(":")[2], last.title.upper()):
        result = _run(config, *command, "colors", "--sprites", "200", "--palette", name)
        assert result.exit_code == 0, result.output
        with Image.open(workspace / "colors" / "0200_00.png") as image:
            assert image.getpixel((0, 0)) == (*last.colors[3], 255)
    assert last.colors[3] != first.colors[3]


def test_sprite_export_says_what_went_wrong(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u7bg", workspace, monkeypatch)
    export = ["u7", "sprite-export", "objects", "-o", "out"]
    for wrong in (
        ["--sprites", "149"],  # one of the ground's tiles
        ["--sprites", "x"],
        ["--palette", "nope"],
        ["--scale", "0"],
        ["--mod", "nope"],
    ):
        assert _run(config, *export, *wrong).exit_code == 2, wrong
    result = _run(config, "u7", "sprite-export", "swords")
    assert result.exit_code == 2 and "portraits" in result.output
    assert _run(config, "u7", "sprite-list", "--game", "si").exit_code == 78
    assert not (workspace / "out").exists()

    # One damaged sprite doesn't stop the others.
    path = workspace / "game" / "STATIC" / "SHAPES.VGA"
    data = path.read_bytes()
    path.write_bytes(data[:-6])
    result = _run(config, *export)
    assert result.exit_code == 65 and "ERROR" in result.output, result.output


def test_pictures_with_colours_of_their_own_take_no_palette(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("uo", workspace, monkeypatch)
    for command in (
        ("sprite-export", "objects"),
        ("tileset-export", "ground"),
        ("gumpset-export", "windows"),
    ):
        result = _run(config, "uo", *command, "--palette", "hue:2")
        assert result.exit_code == 2 and "colours of their own" in result.output
