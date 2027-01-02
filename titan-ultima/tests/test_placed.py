"""What is placed on a game's maps (titan.placed), each game's lists of it
(titan._meta.list_placed) and the commands every game has for them."""

from __future__ import annotations

import csv
import io
import json
import struct
import zipfile
from pathlib import Path

import pytest
import typer.main
from typer.testing import CliRunner

from tests.engine_fixtures import EGGS, ENGINE_GAMES, engine_folder, packed_file
from tests.md_fixtures import pack_position
from tests.test_archives import _uw1_ark, _uw2_ark
from tests.test_dungeon_siege import make_sno, make_tank, placed, region_files
from tests.test_palette_list import _configured as _palette_install
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import _tile_objects, _tiledata, _u7_file
from tests.test_u5_lazarus import make_game, make_lazarus
from tests.test_u8_cached_state import item_blocks, save_bytes, state_flex
from tests.test_u8_map_items import item_bytes, map_flex
from tests.test_u9_fixed import _build as _u9_fixed
from tests.test_u9_fixed import _object as _u9_object
from tests.test_u9_fixed import _page as _u9_page
from tests.test_u9_nonfixed import _allocator_payload, _entity, _extra, _header
from tests.test_u9_savegame import _archive as _u9_save
from tests.test_u9_types_dat import _build as _u9_types
from tests.test_u9_types_dat import _record as _u9_type
from tests.test_uo_map import HEIGHT, WIDTH, _cell, _land, _statics
from titan import _config, _meta, _results, _stores
from titan.cli import app
from titan.errors import InvalidDataError, UnsupportedError
from titan.placed import (
    COLUMNS,
    PlacedEntry,
    PlacedSet,
    Thing,
    by_kind,
    containers,
    contents_text,
    eggs,
    export_placed,
    place_text,
    thing_rows,
    walk,
)
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.u9.flx_writer import write_flx
from titan.uo.tiledata import UOStaticTile
from titan.uw2.strings import GameStrings

GAMES = ["u5laz", "u6", "se", "md", "uw1", "u7bg", "u7si", "uw2", "u8", "uo", "u9"]
VIEWS = {"objects": by_kind, "containers": containers, "eggs": eggs}


# -- titan.placed ----------------------------------------------------------------------------


def _made_up() -> list[Thing]:
    """A chest with a bag in it, a lever, two kinds of egg and a nameless thing."""
    torch = Thing(9, "torch", details={"amount": 3})
    bag = Thing(4, "bag", role="container", contents=(torch, Thing(9, "candle")))
    return [
        Thing(7, "chest", (10, 20, 1), 2, role="container", contents=(bag, torch)),
        Thing(5, "egg", (1, 2, 0), role="egg", note="wolf", contents=(Thing(30, "wolf"),)),
        Thing(8, "lever", (3, 4, 0), does="opens the gate"),
        Thing(5, "music egg", (5, 5, 0), role="egg", note="song 3"),
        Thing(2, "", (6, 6, 6.5)),
        Thing(7, "chest", (0, 0, 0), role="container", note="locked"),
    ]  # fmt: skip


def test_things_inside_others_say_where_they_are() -> None:
    found = [(t.name, t.inside, t.place) for t in walk(_made_up())]
    chest = (10, 20, 1)
    assert found == [
        ("chest", "", chest),
        ("bag", "chest", chest),
        ("torch", "chest, bag", chest),
        ("candle", "chest, bag", chest),
        ("torch", "chest", chest),
        ("egg", "", (1, 2, 0)),  # the wolf isn't there yet
        ("lever", "", (3, 4, 0)),
        ("music egg", "", (5, 5, 0)),
        ("", "", (6, 6, 6.5)),
        ("chest", "", (0, 0, 0)),
    ]


def test_objects_go_by_kind() -> None:
    kinds = by_kind(_made_up())
    assert [(e.index, e.name, e.count, e.note) for e in kinds.entries] == [
        (4, "bag", 1, ""),
        (7, "chest", 2, ""),
        (5, "egg", 2, "egg, music egg"),
        (8, "lever", 1, ""),
        (9, "torch", 3, "also candle"),
        (2, "", 1, ""),
    ]
    assert len(kinds) == 6 and 9 in kinds and 30 not in kinds
    assert [thing.name for thing in kinds.read(9)] == ["torch", "candle", "torch"]
    assert kinds.entry(7).place is None
    for call in (kinds.entry, kinds.read):
        with pytest.raises(IndexError, match="there is no 30"):
            call(30)


def test_containers_and_eggs_are_lines_of_their_own() -> None:
    held = containers(_made_up())
    assert held.entries == (
        PlacedEntry(0, "chest", 2, "bag, torch", (10, 20, 1)),
        PlacedEntry(1, "bag", 2, "torch, candle", (10, 20, 1), part_of=0),
        PlacedEntry(2, "chest", 0, "locked", (0, 0, 0)),
    )
    [bag] = held.read(1)
    assert (bag.name, bag.inside, bag.place) == ("bag", "chest", (10, 20, 1))
    found = eggs(_made_up())
    assert [(e.index, e.name, e.count, e.note) for e in found.entries] == [
        (0, "egg", 1, "wolf"),
        (1, "lever", 0, "opens the gate"),
        (2, "music egg", 0, "song 3"),
    ]
    assert contents_text([Thing(n) for n in (1, 2, 2, 3)], 2) == "#1, 2 #2, and 1 more"
    assert (place_text((1, 2.5, 0.0)), place_text(None)) == ("1, 2.5, 0", "")


def test_rows_say_what_is_in_what() -> None:
    held = containers(_made_up())
    rows = list(thing_rows(held, [0, 1, 2]))
    assert [(r["entry"], r["row"], r["in_row"], r["name"]) for r in rows] == [
        (0, 0, None, "chest"),
        (0, 1, 0, "bag"),
        (0, 2, 1, "torch"),
        (0, 3, 1, "candle"),
        (0, 4, 0, "torch"),
        (2, 5, None, "chest"),  # the bag was in the first one
    ]
    assert rows[2] == {
        "entry": 0, "row": 2, "in_row": 1, "kind": 9, "name": "torch", "frame": None,
        "x": 10, "y": 20, "z": 1, "inside": "chest, bag", "note": "", "does": "",
        "amount": 3,
    }  # fmt: skip
    assert [r["name"] for r in thing_rows(held, [1])] == ["bag", "torch", "candle"]
    # A kind's things are on lines of their own, so what's in them isn't said again.
    assert [r["name"] for r in thing_rows(by_kind(_made_up()), [7, 7])] == ["chest"] * 2


def test_export_writes_a_table(tmp_path: Path) -> None:
    held = containers(_made_up())
    path = tmp_path / "new" / "containers.csv"
    assert export_placed(held, path) == 6
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))
    assert list(rows[0]) == [*COLUMNS, "amount"]
    assert [row["amount"] for row in rows] == ["", "", "3", "", "3", ""]
    assert (rows[1]["in_row"], rows[1]["inside"], rows[0]["x"]) == ("0", "chest", "10")

    assert export_placed(held, path.with_suffix(".json"), [2], json_format=True) == 1
    [row] = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    assert (row["name"], row["frame"], row["note"]) == ("chest", None, "locked")
    assert export_placed(held, path.with_suffix(".json"), [], json_format=True) == 0
    assert json.loads(path.with_suffix(".json").read_text(encoding="utf-8")) == []

    # A set that knows its things' details is gone through only once.
    read = []
    known = PlacedSet(
        [PlacedEntry(3)],
        lambda index: read.append(index) or [Thing(3, details={"hue": 7})],  # type: ignore[func-returns-value]
        details=("hue",),
    )
    assert export_placed(known, path) == 1 and read == [3]
    assert path.read_text(encoding="utf-8").splitlines()[0].endswith(",does,hue")


# -- the games' files ----------------------------------------------------------------------------


def _u6_object(
    x: int, y: int, number: int, *, z: int = 0, status: int = 0, frame: int = 0,
    qty: int = 0, quality: int = 0, inside: int | None = None,
) -> bytes:  # fmt: skip
    """*inside*: the position in its block of what it's in."""
    if inside is not None:
        x, y, status = inside, 0, status | 8
    kind = number | frame << 10
    return struct.pack(
        "<4BH2B", status, *pack_position(x, y, z), kind, qty, quality
    )  # fmt: skip


def _u6_block(*objects: bytes) -> bytes:
    return struct.pack("<H", len(objects)) + b"".join(objects)


def _tile_game(folder: Path, game_id: str) -> None:
    """Swords (object 1), dragons (2) and junk (4), and a save where the sword is gone."""
    _tile_objects(folder, game_id)
    egg = EGGS[game_id]
    surface = _u6_block(
        _u6_object(300, 500, 4, frame=1, status=1),
        _u6_object(0, 0, 1, qty=5, inside=0),
        _u6_object(0, 0, 4, inside=0),
        _u6_object(0, 0, 1, qty=1, inside=2),
        _u6_object(301, 502, egg, qty=75),
        _u6_object(0, 0, 2, qty=2, inside=4),
        _u6_object(9, 9, 1, qty=1, status=0x10),  # someone has it
    )
    dungeon = _u6_block(_u6_object(7, 8, 2, z=1, quality=9))
    empty = _u6_block()
    objects, below = surface + empty * 63, dungeon + empty * 4 + bytes(0x1C00)
    for name, data in (("LZOBJBLK", objects), ("LZDNGBLK", below)):
        (folder / name).write_bytes(packed_file(game_id, data))
    save = folder / "SAVEGAME"
    save.mkdir()
    for row in "ABCDEFGH":
        for column in "ABCDEFGH":
            (save / f"OBJBLK{column}{row}").write_bytes(empty)
    for level in "ABCDE":
        (save / f"OBJBLK{level}I").write_bytes(empty)
    (save / "OBJBLKBC").write_bytes(_u6_block(_u6_object(200, 300, 2)))
    (save / "OBJLIST").write_bytes(bytes(0x1C00))


def _ireg(
    x: int, y: int, shape: int, *, frame: int = 0, lift: int = 0, quality: int = 0
) -> bytes:
    """A thing at tile *x*, *y* of its superchunk."""
    spot = (x // 16 << 4 | x % 16, y // 16 << 4 | y % 16)
    return bytes([6, *spot, shape & 255, shape >> 8 | frame << 2, lift << 4, quality])


def _ireg_holding(x: int, y: int, shape: int, *contents: bytes) -> bytes:
    spot = (x // 16 << 4 | x % 16, y // 16 << 4 | y % 16)
    head = [12, *spot, shape & 255, shape >> 8, bool(contents), 0, 0, 0, 0, 2 << 4, 5]
    return bytes([*head, 0]) + b"".join(contents) + b"\1" * bool(contents)


def _ireg_egg(x: int, y: int, word: int, chance: int, *data: int) -> bytes:
    spot = (x // 16 << 4 | x % 16, y // 16 << 4 | y % 16)
    first, second = data
    egg = struct.pack("<HBHBH", word, chance, first, 0, second)
    return bytes([12, *spot, 275 & 255, 275 >> 8]) + egg


CHEST, GOLD, BREAD, EGG, WALL = 522, 644, 377, 275, 150


def _u7_start(**files: bytes) -> bytes:
    """An ``INITGAME.DAT`` or a save of Exult's."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in files.items():
            archive.writestr(name.replace("__", "/"), data)
    return b"A save".ljust(80, b"\0") + stream.getvalue()


def _u7_world(static: Path) -> None:
    (static / "U7MAP").write_bytes(bytes(144 * 512))
    kinds = bytearray(3 * 1024 + 512)
    for shape, shape_class in ((CHEST, 6), (GOLD, 3), (EGG, 7), (BREAD, 0), (WALL, 0)):
        kinds[shape * 3 + 1] = shape_class
    (static / "TFA.DAT").write_bytes(kinds)
    names = {CHEST: "chest", GOLD: "/gold coin//s", BREAD: "bread", EGG: "path"}
    names |= {WALL: "wall", 529: "slime"}
    _u7_file(
        static / "TEXT.FLX", {n: name.encode() + b"\0" for n, name in names.items()}
    )
    # Superchunk 1 is right of the first one: its tiles start at 256, 0.
    wall = bytes([2 << 4 | 3, 5, WALL, 2 << 2])
    _u7_file(static / "U7IFIX01", {0: wall, 1: wall})
    coins = _ireg(0, 0, GOLD, quality=0x80 | 40)
    inner = _ireg_holding(0, 0, CHEST, coins)
    things = (
        _ireg_holding(20, 35, CHEST, _ireg(0, 0, BREAD, frame=33), inner)
        + _ireg_holding(1, 1, CHEST)
        + _ireg_egg(4, 5, 1 | 5 << 4 | 3 << 10, 75, 14 << 8 | 4 << 2 | 2, 529)
        + _ireg_egg(6, 5, 7 | 1 << 4, 100, 255 | 13 << 8, 7 << 8 | 9)
        + _ireg_egg(7, 5, 7, 100, 4, 0)
        + _ireg_egg(8, 5, 2, 100, 12 | 1 << 8, 0)
        + _ireg(9, 9, BREAD, quality=3)
    )
    (static / "INITGAME.DAT").write_bytes(_u7_start(u7ireg01=things, u7ireg02=b""))


U8_NAMES = {10: "SACK", 11: "COINS", 16: "LEVER", 20: "TROLL", 1151 + 2: "TRAPDOOR"}
"""Ultima VIII's shapes here: a container, coins, a lever, a monster and an egg's code."""


def _u8_world(static: Path) -> None:
    families = {10: 6, 11: 2, 12: 4, 13: 8, 14: 7, 15: 3}
    flags = bytearray(30 * 8)
    for shape, family in families.items():
        flags[shape * 8 + 1] = family << 4
    (static / "TYPEFLAG.DAT").write_bytes(flags)

    def item(shape: int, x: int, y: int, **more: int) -> bytes:
        return item_bytes(
            x, y, **{"z": 8, "frame": 0, "quality": 0, "npc": 0, "map_num": 0, **more},
            shape=shape, next_item=0,
        )  # fmt: skip

    fixed = item(16, 64, 96, quality=5) + item(15, 0, 0) + item(13, 32, 32, frame=1)
    (static / "FIXED.DAT").write_bytes(map_flex({3: fixed, 5: item(16, 1, 2)}))
    moving = (
        item(10, 640, 320, status=0x10)
        + item(11, 1, 0x0A0A, quality=1200, status=8)
        + item(10, 1, 0x0A0A, status=8)
        + item(16, 2, 0x0A0A, status=8)
        + item(12, 128, 128, quality=2, npc=0x23)
        + item(13, 160, 160, quality=9, map_num=5)
        + item(14, 192, 192, quality=20, npc=2 << 3 | 1)
    )
    start = static.parent / "SAVEGAME"
    start.mkdir()
    (start / "U8SAVE.000").write_bytes(
        save_bytes(
            [("NONFIXED.DAT", map_flex({3: moving})), ("ITEMCACH.DAT", _u8_cache(7))]
        )
    )
    # In this one the Avatar is on map 3, and nothing is left of it but a sack.
    (static.parent / "U8SAVE.001").write_bytes(
        save_bytes(
            [("NONFIXED.DAT", map_flex({3: moving})), ("ITEMCACH.DAT", _u8_cache(3))]
        )
    )


def _u8_cache(number: int) -> bytes:
    """Map *number*, with coins in a sack, a glob and what it stamped."""
    arrays, about = map(bytearray, item_blocks())
    starts = (0, 18432, 36864, 46080, 64512, 73728, 92160, 110592, 119808)
    slots = {
        300: (900, 800, 8, 10, 0, 0, 0, 0, 0),
        301: (300, 0x0505, 0, 11, 0, 8, 25, 0, 0),
    }
    for slot, values in slots.items():
        for start, code, value in zip(starts, "HHBHBHHBB", values):
            at = start + slot * struct.calcsize(code)
            struct.pack_into("<" + code, arrays, at, value)
    struct.pack_into("<h", about, 0, number)
    return state_flex([bytes(arrays), bytes(about)])


def _u9_world(base: Path) -> None:
    static, runtime = base / "static", base / "runtime"
    runtime.mkdir()
    (static / "terrain.4").write_bytes(b"\0")
    (static / "terrain.5").write_bytes(b"\0")  # nothing is known to be there
    names = {1: ("chest", 6005), 2: ("apple", 0), 3: ("lever", 0), 4: ("oak", 0)}
    write_flx(
        static / "TYPENAME.FLX",
        {n: struct.pack("<iH", 0, i) + s.encode() + b"\0" for n, (s, i) in names.items()},
        count=8,
    )  # fmt: skip
    flags = {1: 0x80}
    (static / "TYPES.DAT").write_bytes(
        _u9_types([_u9_type(n, n, flags.get(n, 0)) for n in range(8)])
    )
    show, spawn = bytes([10, 1, 0, 0, 0, 0]), bytes([12, 1, 0, 0, 0, 0])
    write_flx(static / "TRIGGERS.FLX", {2: show + spawn + b"\xff" + bytes(5)}, count=8)
    page = _u9_page(
        base_x=4096, base_y=0, page_offset=0,
        objects=[_u9_object(x=5, y=6, z=7, type_index=4)],
    )  # fmt: skip
    (static / "fixed.9").write_bytes(_u9_fixed(2, 2, [0, 1, 0, 0], page))
    cell = [0x60 + n * 0x20 for n in range(8)]
    payload = _allocator_payload(
        entities={
            cell[0]: _entity(next_entity=cell[1], x=10, y=20, z=30, type_index=1, extra=cell[4]),
            cell[1]: _entity(next_entity=cell[2], x=11, y=21, z=31, type_index=3, extra=cell[5]),
            cell[2]: _entity(x=12, y=22, z=32, type_index=1134, link=7),
            cell[3]: _entity(type_index=2),
        },
        extras={
            cell[4]: _extra(1, (5, 0, 0), (cell[3], 0, 0)),
            cell[5]: _extra(1, (62, 0, 0), (2 | 3 << 16, 0, 0)),
        },
        heads=[cell[0]],
    )  # fmt: skip
    # The page's own place is in its header.
    payload = payload[:12] + struct.pack("<2I", 4096, 0) + payload[20:]
    region = _header(2, 2, [0, 1, 0, 0], payload_size=len(payload)) + payload
    (runtime / "nonfixed.9").write_bytes(region)
    (runtime / "nonfixed.4").write_bytes(_header(2, 2, [0, 0, 0, 0]))
    lonely = _allocator_payload(
        entities={cell[0]: _entity(x=1, y=2, z=3, type_index=2)}, extras={},
        heads=[cell[0]],
    )  # fmt: skip
    saved = _header(2, 2, [1, 0, 0, 0], payload_size=len(lonely)) + lonely
    (base / "u9game1.sav").write_bytes(_u9_save(maps=((9, saved),)))


SACK, KEY, TORCH, GOBLIN, DOOR = 0x80, 0x100, 0x90, 0x46, 0x140
UW_NAMES = {
    SACK: "a_sack&sacks", KEY: "a_key", TORCH: "a_torch&torches", GOBLIN: "a_goblin",
    DOOR: "a_door", 0x10F: "a_lock", 0x181: "a_teleport trap", 0x187: "a_create object trap",
    0x18B: "a_delete object trap", 0x1A2: "a_use trigger", 5: "a_sword",
}  # fmt: skip


def _uw_level() -> bytes:
    """Objects in slots 256 on, and a goblin's in the ones that have more to say."""
    block = bytearray(0x7E08)

    def put(
        slot: int, item: int, *, then: int = 0, link: int = 0, many: bool = False,
        quality: int = 40, owner: int = 0, z: int = 16, more: bytes = bytes(19),
    ) -> None:  # fmt: skip
        words = (item | many << 15, z | 4 << 10 | 2 << 13, quality | then << 6)
        data = struct.pack("<4H", *words, owner | link << 6)
        if slot < 256:
            block[0x4000 + slot * 27 : 0x4000 + slot * 27 + 27] = data + more
        else:
            block[0x5B00 + (slot - 256) * 8 : 0x5B00 + (slot - 256) * 8 + 8] = data

    def lies(x: int, y: int, slot: int) -> None:
        struct.pack_into("<H", block, (y * 64 + x) * 4 + 2, slot << 6)

    lies(12, 5, 260)
    put(260, SACK, link=261, then=264)
    put(261, TORCH, link=3, many=True, then=262)
    put(262, SACK, link=263)
    put(263, KEY, owner=6)
    # A locked door that sets off a teleport.
    put(264, DOOR, link=265)
    put(265, 0x10F, link=0x200, many=True, then=266)
    put(266, 0x1A2, link=267, quality=12, owner=5)
    put(267, 0x181, quality=30, owner=31, z=2)
    # A trap that brings a goblin and one that takes away the sack.
    lies(13, 5, 268)
    put(268, 0x187, link=5, then=269, quality=1)
    put(269, 0x18B, link=260, then=6)
    extra = bytearray(19)
    extra[0], extra[5] = 33, 4
    put(5, GOBLIN, more=bytes(extra))
    named = bytearray(extra)
    named[18] = 2
    put(6, GOBLIN, more=bytes(named))
    put(300, KEY)  # no chain leads to it
    return bytes(block)


def _uw_data(data: Path, monkeypatch: pytest.MonkeyPatch, second: bool) -> None:
    levels = {level: _uw_level() for level in ((0, 1) if second else range(9))}
    ark = _uw2_ark({**levels, 319: b""}) if second else _uw1_ark(levels)
    (data / "LEV.ARK").write_bytes(ark)
    items = bytearray(2 + 512 * 11)
    items[2 + SACK * 11 + 3] = 0x80
    (data / "COMOBJ.DAT").write_bytes(items)
    (data / "STRINGS.PAK").write_bytes(b"")
    names = [UW_NAMES.get(item, "") for item in range(512)]
    strings = GameStrings({4: names, 7: ["?"] * 17 + ["Corby", "Shak"]})
    monkeypatch.setattr(
        "titan._uw_placed.GameStrings.from_file", lambda path: strings
    )  # fmt: skip


LAZARUS_TEMPLATES = """
[t:template,n:barrel] { [aspect] { model = m_barrel; } [common] { screen_name = "Barrel"; } }
[t:template,n:cask_ale] {
  specializes = barrel;
  [inventory] { [pcontent] { [all*] { [oneof*] { il_main = beer; min = 1; max = 3; } } } }
}
[t:template,n:beer] { [common] { screen_name = "Beer"; } }
[t:template,n:helper] { [aspect] { model = m_box; force_no_render = true; } }
[t:template,n:rat] { [common] { screen_name = "Rat"; } }
[t:template,n:gen_rats] {
  specializes = helper;
  [mob_generator] { mob_template_names = "rat"; max_active_spawns = 4; }
}
"""


def _lazarus(
    workspace: Path,
    templates: str = LAZARUS_TEMPLATES,
    more: dict[str, str] | None = None,
    art: dict[str, bytes] | None = None,
) -> dict:
    """*more*: region file -> what's in it besides, *art*: textures of the mod's."""
    game = make_game(workspace / "game")
    folder = make_lazarus(workspace / "lazarus")
    trigger = (
        '[common] { [instance_triggers] { [*] { condition* = party_member_within_node(0x10);'
        ' action* = mood_change("dungeon"); } } }'
    )  # fmt: skip
    files = {
        "non_interactive": placed("barrel", "1,0,2,0x10") + placed("helper", "0,0,0,0x10"),
        "container": placed("cask_ale", "3,1,0,0x10"),
        "special": placed("helper", "1,0,1,0x10", more=trigger),
        "generator": placed("gen_rats", "0,0,3,0x10"),
        "interactive": placed("barrel", "0,0,1,0x10", more=trigger)
        + placed("barrel", "0,0,1,0x99"),  # on terrain that isn't there
    }  # fmt: skip
    root = "world/maps/lazarus/"
    for name in ("logic", "terrain", "objects"):
        make_tank(game / GAME_FILES[name][0], {"readme.txt": b"x"})
    for name in ("britannia_logic", "britannia_art", "lazarus_logic", "lazarus_art"):
        make_tank(
            folder / "resources" / LAZARUS_FILES[name],
            {"readme.txt": b"x", **(art or {} if name == "lazarus_art" else {})},
        )
    make_tank(
        folder / "resources" / LAZARUS_FILES["map"],
        {
            root + "main.gas": b"[t:map,n:lazarus] { }",
            root + "info/hotpoints.gas": b"[hotpoints] { [north] { id = 0x1; } }",
            "art/terrain/t_floor.sno": make_sno(),
            "world/contentdb/templates/a.gas": templates.encode(),
            **region_files("doom1", {0x10: {}}, title="Doom"),
            **{
                f"{root}regions/doom1/objects/{name}.gas": text.encode()
                for name, text in {
                    name: files.get(name, "") + (more or {}).get(name, "")
                    for name in (*files, *(more or {}))
                }.items()
            },
        },
        kind=1,
    )
    return {"game": {"base": str(game)}, "paths": {"lazarus": str(folder)}}


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with things on its maps, as the config file names it."""
    if game_id == "u5laz":
        import tomli_w

        monkeypatch.setattr(_stores, "drives", lambda: [])
        monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
        config_path = workspace / "titan.toml"
        text = tomli_w.dumps({game_id: _lazarus(workspace)})
        config_path.write_text(text, encoding="utf-8")
        config = _config.load_config(str(config_path))
        return config_path, config, _meta.list_flavors(game_id, config)[0]
    config_path, config, flavor = _palette_install(game_id, workspace)
    base = workspace / "game"
    if game_id in ENGINE_GAMES:
        _tile_game(engine_folder(base, game_id), game_id)
    elif game_id in ("uw1", "uw2"):
        _uw_data(base / "DATA", monkeypatch, game_id == "uw2")
    elif game_id in ("u7bg", "u7si"):
        _u7_world(base / "STATIC")
    elif game_id == "u8":
        _u8_world(base / "ENGLISH" / "STATIC")
        for module in ("placed_list", "egg_search", "people_list"):
            monkeypatch.setattr(
                f"titan.u8.{module}.load_u8_shape_names", lambda: U8_NAMES
            )
    elif game_id == "uo":
        monkeypatch.setattr(
            "titan.uo.map.FACET_DIMENSIONS", {0: (WIDTH, HEIGHT), 1: (WIDTH, HEIGHT)}
        )
        index, statics = _statics(
            {
                0: [(5, 1, 2, -3, 0), (4, 3, 3, 0, 0x21)],
                4: [(5, 0, 7, 10, 0), (7, 0, 0, 0, 0)],
            }
        )
        (base / "map0.mul").write_bytes(_land(_cell))
        (base / "staidx0.mul").write_bytes(index)
        (base / "statics0.mul").write_bytes(statics)
        names = {4: "deck%s% of cards", 5: "stone wall"}
        (base / "tiledata.mul").write_bytes(_tiledata({}, names))
    else:
        _u9_world(base)
    return config_path, config, flavor


# -- each game's lists ---------------------------------------------------------------------------


_JUNK = [
    (4, "junk", 2, ""),
    (1, "sword", 2, ""),
]
_JUNK_HELD = [
    ("junk", 2, "sword, junk", (300, 500, 0), None),
    ("junk", 1, "sword", (300, 500, 0), 0),
]
_DRAGONS = [("egg", "up to 2 dragon, 75% of the time", (301, 502, 0))]
_DOOR, _WALL = (12.25, 5.5, 16), (13.25, 5.5, 16)
_ON_LEVEL_2 = "teleport trap to 30, 31 on {}"

EXPECTED: dict[str, tuple] = {
    # game: (maps, one of them, its kinds, its containers, its eggs, the units, the note)
    "u5laz": (
        ["region:doom1"],
        [
            (0, "Barrel (barrel)", 2, ""),
            (2, "Barrel (cask_ale)", 1, ""),
            (1, "Beer", 1, ""),
            (3, "gen_rats", 1, ""),
            (4, "helper", 1, ""),
        ],
        [("Barrel (cask_ale)", 1, "Beer", (3, 0, 1), None)],
        [
            ("Barrel (barrel)", "mood change when party member within node", (0, 1, 0)),
            ("helper", "mood change when party member within node", (1, 1, 0)),
            ("gen_rats", "brings up to 4 Rat", (0, 3, 0)),
        ],
    ),
    "u6": (
        ["surface", *(f"dungeon:{level}" for level in range(5))],
        [(335, "egg", 1, ""), *_JUNK],
        _JUNK_HELD,
        _DRAGONS,
    ),
    "md": (
        ["surface", *(f"underground:{level}" for level in range(5))],
        [(466, "egg", 1, ""), *_JUNK],
        _JUNK_HELD,
        _DRAGONS,
    ),
    "se": (
        ["surface", *(f"underground:{level}" for level in range(3))],
        [(230, "egg", 1, ""), *_JUNK],
        _JUNK_HELD,
        # Only people come in the number an egg has.
        [("egg", "dragon, 75% of the time", (301, 502, 0))],
    ),
    "uw1": (
        [f"level:{level}" for level in range(1, 10)],
        [
            (0x187, "create object trap", 1, ""),
            (0x18B, "delete object trap", 1, ""),
            (DOOR, "door", 1, ""),
            (GOBLIN, "goblin", 1, ""),
            (KEY, "key", 1, ""),
            (SACK, "sack", 2, ""),
            (0x181, "teleport trap", 1, ""),
            (TORCH, "torch", 1, ""),
            (0x1A2, "use trigger", 1, ""),
        ],
        [("sack", 2, "torch, sack", _DOOR, None), ("sack", 1, "key", _DOOR, 0)],
        [
            ("door", f"use trigger, then {_ON_LEVEL_2}", _DOOR),
            ("create object trap", "brings goblin", _WALL),
            ("delete object trap", "takes away sack", _WALL),
            ("use trigger", _ON_LEVEL_2, _DOOR),
            ("teleport trap", "to 30, 31 on {}", _DOOR),
        ],
    ),
    "u7bg": (
        ["0"],
        [
            (BREAD, "bread", 2, ""),
            (CHEST, "chest", 3, ""),
            (EGG, "egg", 4, "teleport egg, monster egg, music egg"),
            (GOLD, "gold coin", 1, ""),
            (WALL, "wall", 2, ""),
        ],
        [
            ("chest", 2, "bread, chest", (276, 35, 2), None),
            ("chest", 1, "gold coin", (276, 35, 2), 0),
            ("chest", 0, "", (257, 1, 2), None),
        ],
        [
            ("monster egg", "up to 4 slime, 75% of the time", (260, 5, 0)),
            ("teleport egg", "to 265, 263, 0", (262, 5, 0)),
            ("teleport egg", "to path egg 4", (263, 5, 0)),
            ("music egg", "song 12", (264, 5, 0)),
        ],
    ),
    "u8": (
        ["3", "5"],
        [
            (11, "COINS", 1, ""),
            (13, "egg", 2, "teleport destination, teleport egg"),
            (16, "LEVER", 2, ""),
            (14, "monster egg", 1, ""),
            (10, "SACK", 2, ""),
            (12, "usecode egg", 1, ""),
        ],
        [
            ("SACK", 2, "COINS, SACK", (640, 320, 8), None),
            ("SACK", 1, "LEVER", (640, 320, 8), 0),
        ],
        [
            ("teleport destination", "number 0", (32, 32, 8)),
            ("usecode egg", "TRAPDOOR", (128, 128, 8)),
            ("teleport egg", "to 9 on map 5", (160, 160, 8)),
            ("monster egg", "TROLL, 5% of the time", (192, 192, 8)),
        ],
    ),
    "uo": (
        ["facet:0"],
        [(4, "deck of cards", 1, ""), (5, "stone wall", 2, ""), (7, "", 1, "")],
        None,
        None,
    ),
    "u9": (
        ["region:4", "region:9"],
        [
            (2, "apple", 1, ""),
            (1, "chest", 1, ""),
            (3, "lever", 1, ""),
            (1134, "marker", 1, ""),
            (4, "oak", 1, ""),
        ],
        [("chest", 1, "apple", (4106, 20, 30), None)],
        [
            (
                "lever",
                "on activation: show object, spawn object; on deactivation: trigger 3",
                (4107, 21, 31),
            )
        ],
    ),
}
EXPECTED["u7si"] = EXPECTED["u7bg"]
EXPECTED["uw2"] = (["slot:0", "slot:1"], *EXPECTED["uw1"][1:])


def _titled(expected: list[tuple], title: str) -> list[tuple]:
    return [
        tuple(s.format(title) if isinstance(s, str) else s for s in line)
        for line in expected
    ]


@pytest.mark.parametrize("game_id", GAMES)
def test_what_is_on_a_games_maps(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    keys, kinds, held, set_off = EXPECTED[game_id]
    subjects = _meta.get_game(game_id).placed_subjects  # type: ignore[union-attr]
    everything = _meta.list_placed(flavor, config)
    sets = [info for info in everything if info.subject in subjects]
    assert everything[: len(sets)] == sets  # people and monsters come after the maps
    # A map's own three come after each other, in the order of the menu.
    assert [(s.key, s.subject) for s in sets] == [
        (key, subject) for key in keys for subject in subjects
    ]
    assert all(info.path.exists() for info in sets)
    busy = keys[1] if game_id == "u9" else keys[0]
    here = {s.subject: s for s in sets if s.key == busy}
    second = {s.key: s.title for s in sets}[keys[1]] if len(keys) > 1 else ""

    lines = here["objects"].open().entries
    assert [(e.index, e.name, e.count, e.note) for e in lines] == kinds
    if held is None:
        assert not {"containers", "eggs"} & {s.subject for s in sets}
        return
    lines = here["containers"].open().entries
    assert [(e.name, e.count, e.note, e.place, e.part_of) for e in lines] == held
    lines = here["eggs"].open().entries
    assert [(e.name, e.note, e.place) for e in lines] == _titled(set_off, second)
    # The three show the same things.
    for info in here.values():
        assert info.units and info.args["numbers"] == ""
        assert info.args["placed_map"] == info.key


def _all_things(
    game_id: str, config: dict, flavor: _meta.Flavor, key: str, save: str | None = None
) -> dict[tuple[str, str], Thing]:
    """(name, what it's in) -> the first such thing on map *key*."""
    [info] = [
        info
        for info in _meta.list_placed(flavor, config, "objects", save)
        if info.key == key
    ]
    kinds = info.open()
    found: dict[tuple[str, str], Thing] = {}
    for entry in kinds.entries:
        for thing in kinds.read(entry.index):
            found.setdefault((thing.name, thing.inside), thing)
    return found


def test_what_is_known_of_things(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """By the words of each game's formats, and with the picture the game shows."""

    def known(game_id: str, key: str) -> dict[tuple[str, str], tuple]:
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        things = _all_things(game_id, config, flavor, key)
        return {
            name: (t.note, dict(t.details), t.picture) for name, t in things.items()
        }

    u6 = known("u6", "surface")
    assert u6["sword", "junk"] == ("5", {"amount": 5}, (1, 0))
    assert u6["junk", ""] == ("", {"free_to_take": True}, (4, 1))
    assert u6["egg", ""][1] == {"chance_percent": 75}

    u7 = known("u7bg", "0")
    # The bread is turned: its frame is 33, and picture 1 shows it.
    assert u7["bread", "chest"] == ("", {}, (BREAD, 1))
    assert u7["gold coin", "chest, chest"][0] == "40"
    assert u7["wall", ""] == ("", {"fixed": True}, (WALL, 2))
    assert u7["monster egg", ""][1] == {
        "type": "monster", "monster": 529, "monster_frame": 0, "monster_count": 4,
        "schedule": "sleep", "alignment": "evil", "when": "party footpad", "distance": 3,
        "chance_percent": 75,
    }  # fmt: skip
    assert u7["music egg", ""][1]["goes_on"] is True

    u8 = known("u8", "3")
    assert u8["COINS", "SACK"] == ("1,200", {"amount": 1200}, (11, 0))
    assert u8["SACK", ""][1] == {"invisible": True}
    assert u8["LEVER", ""][1] == {"quality": 5, "fixed": True}
    assert u8["usecode egg", ""][1] == {
        "type": "usecode", "usecode_class": 1153, "usecode_name": "TRAPDOOR",
        "reach_x": 64, "reach_y": 96,
    }  # fmt: skip

    uw = known("uw1", "level:1")
    assert uw["torch", "sack"] == ("3", {"amount": 3, "quality": 40}, (TORCH, 0))
    assert uw["door", ""][:2] == ("locked", {"quality": 40, "locked": True})
    assert uw["key", "sack, sack"][1] == {"quality": 40, "owner": 6}
    person = {
        "person": "Shak", "person_number": 2, "level": 4, "health": 33,
        "attitude": "hostile",
    }  # fmt: skip
    assert uw["goblin", ""][:2] == ("Shak", person)
    assert uw["teleport trap", ""][1]["set_off_by"] == "use trigger"
    assert uw["use trigger", ""][1] == {
        "target_x": 12, "target_y": 5, "set_off_by": "door",
    }  # fmt: skip

    u9 = known("u9", "region:9")
    assert u9["chest", ""][2] == (6005, 0) and u9["lever", ""][2] is None
    assert u9["lever", ""][1] == {"activation_trigger": 2, "deactivation_trigger": 3}
    assert (u9["oak", ""][1], u9["marker", ""][1]) == ({"fixed": True}, {"link": 7})


LAZARUS_CHESTS = (
    LAZARUS_TEMPLATES
    + """
[t:template,n:base_chest] {
  [aspect] { model = m_i_glb_chest-03; } [common] { screen_name = "Chest"; }
  [openable] { is_chest = true; locked = false; trapped = false; }
}
[t:template,n:full_chest] {
  specializes = base_chest; [openable] { locked = true; trapped = true; key_template = beer; }
  [inventory] { [delayed_pcontent] { [all*] {
    il_main = beer; il_main = rat; il_main = beer;
    [gold*] { min = 5; max = 5; chance = 0.7; }
  } } }
}
[t:template,n:fire_field] {
  [aspect] { model = m_i_gob_nut; force_no_render = true; } [common] { screen_name = "Fire Field"; }
}
[t:template,n:goat] { [aspect] { model = m_c_goat; } }
[t:template,n:mimic] { specializes = base_chest; [britannia_actor] { convo_key_name = mimic; } }
"""
)


def test_lazaruss_chests_are_among_its_people(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The game keeps its chests, traps and magic fields where people and monsters are."""
    import tomli_w

    monkeypatch.setattr(_stores, "drives", lambda: [])
    monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
    actors = "".join(
        placed(name, "0,0,2,0x10")
        for name in ("full_chest", "base_chest", "fire_field", "goat", "mimic")
    )
    text = tomli_w.dumps(
        {"u5laz": _lazarus(workspace, LAZARUS_CHESTS, {"actor": actors})}
    )
    (workspace / "titan.toml").write_text(text, encoding="utf-8")
    config = _config.load_config(str(workspace / "titan.toml"))
    flavor = _meta.list_flavors("u5laz", config)[0]
    held, unseen = (
        _meta.list_placed(flavor, config, subject)[0].open()
        for subject in ("containers", "eggs")
    )
    chests = {entry.name: entry for entry in held.entries}
    assert set(chests) == {
        "Barrel (cask_ale)", "Chest (full_chest)", "Chest (base_chest)",
    }  # fmt: skip
    [chest] = held.read(chests["Chest (full_chest)"].index)
    assert [(has.name, has.note) for has in chest.contents] == [
        ("Beer", ""), ("Rat", ""), ("Beer", ""), ("gold", "5, 70% of the time"),
    ]  # fmt: skip
    assert (
        chest.details.items()
        >= {"locked": True, "trapped": True, "key": "Beer"}.items()
    )
    assert held.read(chests["Chest (base_chest)"].index)[0].details.keys() == {"id"}
    assert "Fire Field (fire_field)" in [entry.name for entry in unseen.entries]


def test_a_facets_statics_are_made_when_asked_for(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uo", workspace, monkeypatch)
    [info] = _meta.list_placed(flavor, config, "objects")
    walls = info.open().read(5)
    assert [wall.place for wall in walls] == [(1, 2, -3), (8, 15, 10)]
    assert (walls[-1].place, len(walls[1:]), walls[1:][0].kind) == ((8, 15, 10), 1, 5)
    [deck] = info.open().read(4)
    assert (deck.name, deck.details, deck.picture) == (
        "deck of cards", {"hue": 0x21}, (4, 0),
    )  # fmt: skip
    path = workspace / "all.csv"
    assert export_placed(info.open(), path) == 4
    assert path.read_text(encoding="utf-8").splitlines()[0].endswith(",does,hue")
    assert _meta.get_game("uo").placed_subjects == ("objects",)  # type: ignore[union-attr]
    (workspace / "game" / "tiledata.mul").unlink()
    [info] = _meta.list_placed(flavor, config, "objects")
    assert [entry.name for entry in info.open().entries] == ["", "", ""]


@pytest.mark.parametrize(
    "name, one",
    [
        ("arrow%s%", "arrow"),
        ("loa%ves/f% of bread", "loaf of bread"),
        ("deck%s% of tarot cards", "deck of tarot cards"),
        ("bolt%s of cloth%", "bolt"),
        ("stone wall", "stone wall"),
    ],
)
def test_the_name_of_one_item(name: str, one: str) -> None:
    fields = dict.fromkeys(UOStaticTile.__dataclass_fields__, 0)
    assert UOStaticTile(**{**fields, "name": name}).singular == one  # type: ignore[arg-type]


# -- saves and mods ------------------------------------------------------------------------------


def _named(info: _meta.PlacedSetInfo) -> dict[str, int]:
    return {entry.name: entry.count for entry in info.open().entries}


def _objects(flavor: _meta.Flavor, config: dict, save: Path) -> dict[str, dict]:
    sets = _meta.list_placed(flavor, config, "objects", str(save))
    assert all(info.args["save"] == str(save) for info in sets)
    return {info.key: _named(info) for info in sets}


@pytest.mark.parametrize("game_id", ENGINE_GAMES)
def test_a_tile_games_save(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    folder = engine_folder(workspace / "game", game_id)
    found = _objects(flavor, config, folder / "SAVEGAME")
    assert found.pop("surface") == {"dragon": 1}
    assert len(found) == (3 if game_id == "se" else 5) and not any(found.values())


def test_an_ultima_7_save(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A file of Exult's, or a folder with the state of a game that goes on."""
    _, config, flavor = _configured("u7bg", workspace, monkeypatch)
    save, folder = workspace / "exult00bg.sav", workspace / "gamedat"
    data = _ireg(1, 1, BREAD) + _ireg(2, 2, BREAD)
    save.write_bytes(_u7_start(u7ireg00=data, npc__dat=b"x"))
    folder.mkdir()
    (folder / "u7ireg00").write_bytes(data)
    (folder / "u7iregxx").write_bytes(data)  # not one of the map's
    for where in (save, folder):
        assert _objects(flavor, config, where) == {"0": {"bread": 2, "wall": 2}}


def test_an_ultima_8_save(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The map the Avatar is on is all in ITEMCACH.DAT, with what never changes."""
    _, config, flavor = _configured("u8", workspace, monkeypatch)
    found = _objects(flavor, config, workspace / "game" / "ENGLISH" / "U8SAVE.001")
    assert found == {"3": {"COINS": 1, "SACK": 1}, "5": {"LEVER": 1}}
    # Without the save a new game starts from, only what never changes is known.
    (workspace / "game" / "ENGLISH" / "SAVEGAME" / "U8SAVE.000").unlink()
    first = _meta.list_placed(flavor, config, "objects")[0]
    assert _named(first) == {"LEVER": 1, "teleport destination": 1}
    assert first.path.name == "FIXED.DAT" and "no U8SAVE.000" in first.notes[-1]


def test_an_ultima_9_save(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It has the regions the Avatar has been to; the others are as in a new game."""
    _, config, flavor = _configured("u9", workspace, monkeypatch)
    save = workspace / "game" / "u9game1.sav"
    assert _objects(flavor, config, save) == {
        "region:4": {}, "region:9": {"apple": 1, "oak": 1},
    }  # fmt: skip


def test_games_that_take_no_save(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uw1", workspace, monkeypatch)
    assert "save" not in _meta.list_placed(flavor, config)[0].args
    with pytest.raises(UnsupportedError, match="no saves of uw1"):
        _meta.list_placed(flavor, config, save="1")


def test_a_mods_maps(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its files with fixed objects lie over the game's; it starts from its own
    INITGAME.DAT, and can bring maps of its own."""
    _, config, base = _configured("u7bg", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    (patch / "map01").mkdir(parents=True)
    _u7_file(patch / "u7ifix01", {0: bytes([0, 0, BREAD & 255, BREAD >> 8])})
    _u7_file(patch / "map01" / "u7ifix00", {0: bytes([0, 0, WALL, 0])})
    start = _u7_start(
        u7ireg00=_ireg_holding(0, 0, CHEST),
        map01__u7ireg00=_ireg(3, 3, GOLD, quality=1),
    )
    (patch / "initgame.dat").write_bytes(start)
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7bg", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "bg", "mod": "mymod"},
    )  # fmt: skip
    sets = {info.key: info for info in _meta.list_placed(flavor, config, "objects")}
    assert {key: _named(info) for key, info in sets.items()} == {
        "0": {"bread": 1, "chest": 1}, "01": {"gold coin": 1, "wall": 1},
    }  # fmt: skip
    assert sets["0"].path == patch / "initgame.dat"


# -- what is missing or damaged ------------------------------------------------------------------


@pytest.mark.parametrize(
    "game_id, name, wrong",
    [
        ("u6", "LZOBJBLK", b"\x05\0\0\0" + bytes(9)),
        ("md", "MARTIAN/LZOBJBLK", b"\x05\0\0\0"),
        ("se", "SAVAGE/LZDNGBLK", b"\x05\0\0\0"),
        ("uw1", "DATA/LEV.ARK", _uw1_ark({0: b"short"})),
        ("u7bg", "STATIC/INITGAME.DAT", b"nothing"),
        ("u8", "ENGLISH/SAVEGAME/U8SAVE.000", b"nothing"),
        ("uo", "statics0.mul", b""),
        ("u9", "runtime/nonfixed.9", b"nothing"),
    ],
)
def test_a_damaged_file(
    game_id: str, name: str, wrong: bytes, workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """It's still listed, and opening it says what is wrong."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    path = workspace / "game" / name
    path.write_bytes(wrong)
    info = [i for i in _meta.list_placed(flavor, config) if i.path.samefile(path)][0]
    with pytest.raises((InvalidDataError, OSError)):
        info.open()


@pytest.mark.parametrize(
    "game_id, name",
    [
        ("u6", "LZOBJBLK"),
        ("u6", "BASETILE"),
        ("md", "MARTIAN/LZOBJBLK"),
        ("se", "SAVAGE/SEPAL"),
        ("uw1", "DATA/LEV.ARK"),
        ("u8", "ENGLISH/STATIC/TYPEFLAG.DAT"),
        ("uo", "statics0.mul"),
        ("u5laz", "../lazarus/resources/Lazarus.dsmap"),
    ],
)
def test_nothing_is_listed_without_the_files(
    game_id: str, name: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    assert _meta.list_placed(flavor, config)
    (workspace / "game" / name).unlink()
    # What's in a save besides the things in the world doesn't need them, nor do what kinds of
    # things there are and what the places are called.
    without = ("saves", "types", "places")
    left = [i for i in _meta.list_placed(flavor, config) if i.subject not in without]
    assert left == []


def test_things_without_the_files_that_name_them(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The numbers are all there is to say then."""
    for game_id, gone, key, line in (
        ("uw1", ["DATA/STRINGS.PAK", "DATA/COMOBJ.DAT"], "level:1", (SACK, "", 2)),
        ("u7bg", ["STATIC/TEXT.FLX"], "0", (BREAD, "", 2)),
        ("u9", ["static/TYPENAME.FLX", "static/TRIGGERS.FLX"], "region:9", (4, "", 1)),
    ):
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        for name in gone:
            (folder / "game" / name).unlink()
        [info] = [
            i for i in _meta.list_placed(flavor, config, "objects") if i.key == key
        ]
        entries = {e.index: (e.index, e.name, e.count) for e in info.open().entries}
        assert entries[line[0]] == line, game_id


def test_games_that_list_nothing() -> None:
    for subject in VIEWS:
        listed = {g.id for g in _meta.GAMES if _meta.has_placed(g.id, subject)}
        alone = {"uo", "akalabeth"} if subject != "objects" else set()
        assert listed == {"akalabeth", *GAMES} - alone
    assert _meta.placed_command("u3nes") is None
    assert _meta.placed_command("uo", "eggs") is None
    nes = _meta.Flavor("u3nes", "configured", "NES", "install")
    assert _meta.list_placed(nes, {}) == []


# -- the commands --------------------------------------------------------------------------------


COMMANDS = {
    "objects": ("objectset", "--objects"),
    "containers": ("containerset", "--containers"),
    "eggs": ("eggset", "--eggs"),
}


def _run(config: Path, *argv: str):
    return CliRunner().invoke(app, ["--config", str(config), *argv])


def _options(game_id: str) -> list[str]:
    option = _meta.get_game(game_id).game_option  # type: ignore[union-attr]
    return ["--game", option] if option else []


def test_every_game_with_things_on_its_maps_has_the_commands() -> None:
    root = typer.main.get_command(app)
    for subject, (start, option) in COMMANDS.items():
        for game in _meta.GAMES:
            commands = root.commands[game.cli_group].commands
            path = _meta.placed_command(game.id, subject)
            assert (path is None) != (f"{start}-export" in commands), game.id
            if path is None:
                continue
            assert path == (game.cli_group, f"{start}-export")
            for name, more in (("list", set()), ("export", {"output"})):
                params = {p.name: p for p in commands[f"{start}-{name}"].params}
                more |= {"game", "mod"} if game.game_option else set()
                more |= {"save"} if game.saves else set()
                assert set(params) - {"help"} == {
                    "placed_map", "numbers", "output_format",
                } | more  # fmt: skip
                assert params["numbers"].opts == [option]
                info = _meta.command_meta(game.cli_group, f"{start}-{name}")
                assert info is not None
                action = "view" if name == "list" else name
                assert (info.subject, info.action) == (subject, action)
                if game.saves:
                    assert info.params["save"] == "save"
                if game.game_option:  # a front end fills in the mod
                    assert info.params["mod"] == "mod"


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_the_things(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, lines' numbers in ``numbers``."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    # Without a table of Exult's flavors the command takes the game's folder.
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)
    seen = set()
    for info in _meta.list_placed(flavor, config):
        if info.subject not in VIEWS or info.subject in seen:
            continue
        found = info.open()
        if not found:
            continue
        seen.add(info.subject)
        line = found.entries[-1]
        path = _meta.placed_command(game_id, info.subject)
        command = [*path, info.args["placed_map"], *_options(game_id)]  # type: ignore[misc]
        option = [COMMANDS[info.subject][1], f"{line.index}"]
        result = _run(config_path, *command, *option, "--format", "json")
        assert result.exit_code == 0, result.output
        [file] = map(Path, json.loads(results.read_text(encoding="utf-8"))["outputs"])
        own = "/".join([command[1], *_options(game_id)[1:]])
        stem = info.key.replace(":", "_")
        assert file.as_posix().endswith(f"/{command[0]}/exports/{own}/{stem}.json")
        rows = json.loads(file.read_text(encoding="utf-8"))
        assert rows == json.loads(json.dumps(list(thing_rows(found, [line.index]))))
        assert f"on {info.title} -> " in result.output
    assert seen == set(_meta.get_game(game_id).placed_subjects)  # type: ignore[union-attr]


def test_lists_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u8", workspace, monkeypatch)

    def shown(*argv: str) -> str:
        result = _run(config, "u8", *argv)
        assert result.exit_code == 0, result.output
        return result.output

    text = shown("objectset-list")
    assert "3  Map 3; U8SAVE.000; FIXED.DAT; New game" in text
    text = shown("objectset-list", "3")
    assert "Map 3 \N{EM DASH} 9 objects of 6 kinds" in text
    assert "13        2  egg  (teleport destination, teleport egg)" in text
    text = shown("containerset-list", "map 3")
    assert "2 containers, places in world units" in text
    assert "0  640, 320, 8           SACK: COINS, SACK" in text
    text = shown("containerset-list", "3", "--containers", "0")
    assert "  in SACK: COINS (frame 0): 1,200" in text
    assert "    invisible True" in text
    assert "160, 160, 8           teleport egg: to 9" in shown("eggset-list", "3")

    maps = json.loads(shown("eggset-list", "--format", "json"))
    assert [m["key"] for m in maps] == ["3", "5"] and maps[0]["units"] == "world units"
    lines = json.loads(shown("containerset-list", "3", "--format", "json"))["lines"]
    assert lines[1] == {
        "index": 1, "name": "SACK", "count": 1, "note": "LEVER",
        "place": [640, 320, 8], "part_of": 0,
    }  # fmt: skip
    things = json.loads(shown("eggset-list", "3", "--eggs", "3", "--format", "json"))
    assert things["things"][0]["monster"] == 20


def test_a_save_and_a_file_to_write(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u8", workspace, monkeypatch)
    save = workspace / "game" / "ENGLISH" / "U8SAVE.001"
    options = ["--save", str(save)]
    text = _run(config, "u8", "objectset-list", "3", *options).output
    assert "2 objects of 2 kinds" in text
    result = _run(
        config, "u8", "containerset-export", "3", *options, "-o", "new/held.csv"
    )
    assert result.exit_code == 0 and "Exported 2 things on Map 3" in result.output
    rows = list(csv.DictReader((workspace / "new" / "held.csv").open(encoding="utf-8")))
    assert [(row["name"], row["inside"]) for row in rows] == [
        ("SACK", ""), ("COINS", "SACK"),
    ]  # fmt: skip
    result = _run(config, "u8", "objectset-export", "3", *options)
    where = "/u8/exports/objectset-export/U8SAVE.001/3.csv"
    assert "".join(result.output.replace("\\", "/").split()).endswith(where)


def test_commands_say_what_went_wrong(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("uw1", workspace, monkeypatch)
    result = _run(config, "uw1", "eggset-export", "level:10")
    assert result.exit_code == 2 and "level:1, level:2" in result.output
    for wrong in ("99", "x"):
        result = _run(config, "uw1", "eggset-export", "level:1", "--eggs", wrong)
        assert result.exit_code == 2, wrong
    assert "there is no trigger 99" in " ".join(
        _run(config, "uw1", "eggset-list", "level:1", "--eggs", "99")
        .output.replace("\N{BOX DRAWINGS LIGHT VERTICAL}", " ").split()
    )  # fmt: skip
    assert _run(config, "uw1", "objectset-list", "--save", "1").exit_code == 2
    assert _run(config, "uw2", "objectset-list", "slot:0").exit_code == 78
    assert _run(config, "uo", "eggset-list").exit_code == 2
    (workspace / "game" / "DATA" / "LEV.ARK").write_bytes(_uw1_ark({0: b"short"}))
    result = _run(config, "uw1", "objectset-list", "level:1")
    assert result.exit_code == 65 and "a level of 5 bytes" in result.output
