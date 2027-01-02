"""Who is in each game, what they do all day, and its monsters: the lists
(titan._meta.list_placed for people) and the commands every game has for them."""

from __future__ import annotations

import csv
import json
import struct
from dataclasses import dataclass
from pathlib import Path

import pytest
import typer.main

from tests.engine_fixtures import (
    EGGS,
    ENGINE_GAMES,
    FIRST_TALK,
    engine_folder,
    new_objlist,
    packed_file,
)
from tests.md_fixtures import martian_library
from tests.moving_fixtures import u8_moves
from tests.script_fixtures import u8_class, u8_engine, u8_text
from tests.test_archives import _library
from tests.test_dos_program import dos_program, packed_program
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import _psd, _u7_file, _u7_shape, _u8_shape
from tests.test_placed import BREAD, CHEST, GOBLIN, KEY, WALL, _lazarus, _options, _run
from tests.test_placed import _configured as _placed_install
from tests.test_placed import _ireg, _ireg_holding, _u6_block, _u6_object, _u7_start
from tests.test_placed import _uw1_ark, _uw2_ark, _uw_level
from tests.test_u6_actor import _set_appearance, _set_position
from tests.test_u6_monsters import creatures
from tests.test_u6_schedule import _make_entry, _make_schedule
from tests.test_u7_monster_browser import definition, weapon
from tests.test_u7_npc_browser import npc_bytes
from tests.test_u8_cached_state import item_blocks, save_bytes, state_flex
from tests.test_u8_map_items import item_bytes, map_flex
from tests.test_u8_monsters import TROLL, program
from tests.test_u9_activity import _entry as _u9_activity
from tests.test_u9_activity import _record as _u9_sequence
from tests.test_u9_npc import _record as _u9_npc
from tests.test_u9_savegame import _archive as _u9_save
from titan import _config, _meta, _results, _stores
from titan._placed_list import step, steps_text
from titan.cli import app
from titan.errors import TitanError
from titan.md.monster_list import MD_TABLES
from titan.placed import PlacedSet, Thing, numbered, thing_rows
from titan.se.monster_list import SE_TABLES
from titan.u6.actor import OFFSET_HP, OFFSET_STATUS_FLAGS, OFFSET_STRENGTH
from titan.u6.monsters import U6_TABLES
from titan.u9.flx_writer import write_flx

SUBJECTS = ("npcs", "schedules", "monsters")
LISTED = {
    "u5laz": SUBJECTS,
    "u6": SUBJECTS,
    "md": SUBJECTS,
    "se": SUBJECTS,
    "uw1": ("npcs", "monsters"),
    "uw2": ("npcs", "monsters"),
    "u7bg": SUBJECTS,
    "u7si": SUBJECTS,
    "u8": ("npcs", "monsters"),
    "u9": SUBJECTS,
}
"""What titan can say of each game's people."""


# -- titan.placed ----------------------------------------------------------------------------


def _somebody() -> Thing:
    purse = Thing(3, "purse", role="container", contents=(Thing(4, "coin"),))
    return Thing(
        9, "Ann", (5, 6, 0), role="person", note="baker", contents=(purse,), map="town"
    )  # fmt: skip


def test_each_line_is_somebody_with_what_they_have() -> None:
    found = numbered([(12, _somebody()), (3, Thing(1, "", role="person"))])
    assert [(e.index, e.name, e.count, e.note, e.place) for e in found.entries] == [
        (12, "Ann", 1, "baker", (5, 6, 0)), (3, "#1", 0, "", None),
    ]  # fmt: skip
    assert found.with_contents
    rows = list(thing_rows(found, [12]))
    assert [(r["name"], r["inside"], r["in_row"], r["x"]) for r in rows] == [
        ("Ann", "", None, 5), ("purse", "Ann", 0, 5), ("coin", "Ann, purse", 1, 5),
    ]  # fmt: skip


def test_steps_of_a_day_have_places_and_times_of_their_own() -> None:
    eats = step(1, "eat", "12:00", (1, 2, 0), map="inn")
    person = Thing(9, "Ann", role="person", contents=(eats, step(2, "sleep")))
    rows = list(thing_rows(numbered([(0, person)]), [0]))
    assert [(r["name"], r.get("when"), r["x"]) for r in rows] == [
        ("Ann", None, None), ("eat", "12:00", 1), ("sleep", None, None),
    ]  # fmt: skip
    many = [step(n, f"do {n % 8}") for n in range(12)]
    assert steps_text(many[:3]) == "do 0, do 1, do 2"
    assert steps_text(many) == "do 0, do 1, do 2, do 3, do 4, do 5, ..."


# -- made-up installs ------------------------------------------------------------------------


def _actors(state: bytearray) -> bytes:
    """Iolo, whom the party knows, at 10, 20 and a dragon (object 2), one level down."""
    for number, (thing, place) in {5: (1, (10, 20, 0)), 6: (2, (3, 4, 1))}.items():
        _set_appearance(state, number, thing, 0)
        _set_position(state, number, *place)
        state[OFFSET_HP + number] = 30 + number
        state[OFFSET_STRENGTH + number] = 15
    state[OFFSET_STATUS_FLAGS + 5] = 2 << 5  # good
    return bytes(state)


_DRAGON = {
    "obj_n": 2, "strength": 10, "dexterity": 20, "intelligence": 30, "armour": 4,
    "damage": 12, "health": 40, "side": 1, "flags": 0x100,
    # A bow and a spear, a sword, a chest and gold.
    "has": ((0x01,), (0x29, 0x24), (1,), (0x62, 0x58)),
}  # fmt: skip


_TABLES = {"u6": U6_TABLES, "md": MD_TABLES, "se": SE_TABLES}


def _tile_people(folder: Path, game_id: str) -> None:
    egg = EGGS[game_id]
    actors = _actors(new_objlist(game_id))
    # What somebody carries is in the block of the map they started on.
    surface = _u6_block(
        _u6_object(5, 0, 1, status=0x10), _u6_object(300, 500, 4, status=1),
        # Two eggs with dragons. In Martian Dreams the second never hatches.
        _u6_object(301, 502, egg, qty=75), _u6_object(0, 0, 2, qty=2, inside=2),
        _u6_object(302, 502, egg, quality=100), _u6_object(0, 0, 2, inside=4),
    )  # fmt: skip
    below = _u6_block() * 5 + actors
    for name, data in (("LZOBJBLK", surface + _u6_block() * 63), ("LZDNGBLK", below)):
        (folder / name).write_bytes(packed_file(game_id, data))
    (folder / "SAVEGAME" / "OBJLIST").write_bytes(actors)
    day = [_make_entry(20, 0, 0x91, 11, 21, 0), _make_entry(6, 0, 0x8F, 10, 20, 0)]
    (folder / "SCHEDULE").write_bytes(_make_schedule(256, {5: day}))
    image = creatures(_TABLES[game_id], {9: _DRAGON})
    program = packed_program(image) if game_id == "u6" else dos_program(image)
    (folder / "GAME.EXE").write_bytes(program)
    talk = {0: b"\xff\5Iolo_Arbalest\xf1\xf2"}
    if game_id != "u6":
        before = [None] * (5 - FIRST_TALK[game_id]) if game_id == "se" else []
        talks = martian_library([*before, *talk.values()])
        (folder / "TALK.LZC").write_bytes(talks)
        # The Avatar's is number 1 in Martian Dreams, 0 in Savage Empire.
        name, first = ("MDFACES.LZC", 0) if game_id == "md" else ("FACES.LZC", 1)
        faces = martian_library([*[None] * (5 - first), _u7_shape(5)])
        (folder / name).write_bytes(faces)
        return
    (folder / "CONVERSE.A").write_bytes(_library(talk, sized=False))
    (folder / "PORTRAIT.A").write_bytes(
        _library({4: b"\5" * 3584, 9: b"\5" * 3584}, sized=False)
    )


SWORD = 5


def _creatures() -> bytes:
    """Goblins: health 20, a fist, a sword always, a key and food at times."""
    records = bytearray(0x132 + 64 * 0x30)
    at = 0x132 + (GOBLIN - 0x40) * 0x30
    records[at : at + 0x0D] = bytes([2, 2, 1, 255, 20, 9, 8, 7, 0, 3, 0x80, 0, 6])
    records[at + 0x13 : at + 0x19] = bytes([5, 4, 70, 6, 9, 30])
    records[at + 0x20] = SWORD << 1 | 1
    struct.pack_into("<H", records, at + 0x22, KEY << 4 | 4)
    records[at + 0x26], records[at + 0x27] = 8 << 4, 8
    struct.pack_into("<h", records, at + 0x28, 45)
    return bytes(records)


def _u7_people(static: Path) -> None:
    """Iolo with a chest of bread, one more person, someone dead and a slot nobody is in."""
    held = _ireg_holding(0, 0, CHEST, _ireg(0, 0, BREAD, frame=33)) + b"\1"
    iolo = bytearray(npc_bytes("Iolo", flags=1 << 11, inventory=held))
    iolo[7] = 0  # on the main map; the others are on one there isn't
    struct.pack_into("<H", iolo, 29, 24)  # the face
    ann = npc_bytes("Ann")
    people = [bytes(iolo), ann, npc_bytes("Mortis", flags=1 << 15)]
    npcs = struct.pack("<HH", 4, 0) + b"".join([*people, npc_bytes("", unused=True)])
    entries = [(4, 5, 300, 400, 0x7F), (2, 14, 301, 401, 3)]
    schedule = struct.pack("<iI5H", -1, 5, 0, 2, 2, 2, 2) + b"".join(
        struct.pack("<HHBBBB", x, y, 1, when, kind, days)
        for when, kind, x, y, days in entries
    )
    (static / "INITGAME.DAT").write_bytes(
        _u7_start(**{"npc.dat": npcs, "schedule.dat": schedule})
    )
    monsters = [definition(529, 20), definition(BREAD, equip=0)]
    (static / "MONSTERS.DAT").write_bytes(b"\2" + b"".join(monsters))
    loot = struct.pack("<HBB2x", 377, 50, 4) + struct.pack("<HBB2x", 522, 100, 1)
    (static / "EQUIP.DAT").write_bytes(b"\1" + loot.ljust(60, b"\0"))
    (static / "WEAPONS.DAT").write_bytes(b"\1" + weapon(522, BREAD))
    _u7_file(static / "FACES.VGA", {24: _u7_shape(4)})


def _u8_people(base: Path) -> None:
    """Somebody in slot 7 with coins in a sack; the Avatar is dead and nowhere. An egg brings
    more of the same kind, the only one of the program's with a picture."""
    arrays, about = map(bytearray, item_blocks())
    starts = (0, 18432, 36864, 46080, 64512, 73728, 92160, 110592, 119808)
    slots = {
        1: (0, 0, 0, 1, 0, 64, 0, 1, 0),
        7: (640, 320, 8, 20, 4, 64, 0, 7, 3),
        300: (7, 0x0505, 0, 10, 0, 8, 0, 0, 0),
        301: (300, 0x0505, 0, 11, 0, 8, 25, 0, 0),
    }
    for slot, values in slots.items():
        for start, code, value in zip(starts, "HHBHBHHBB", values):
            at = start + slot * struct.calcsize(code)
            struct.pack_into("<" + code, arrays, at, value)
    people = bytearray(256 * 49)
    people[7 * 49 : 7 * 49 + 4] = bytes((10, 11, 12, 30))
    people[7 * 49 + 7] = 1  # the frame's high byte
    struct.pack_into("<H", people, 1 * 49 + 47, 0x10)
    egg = item_bytes(
        192, 192, 8, shape=14, frame=0, quality=20, npc=2 << 3 | 1, map_num=0, next_item=0
    )  # fmt: skip
    parts = [
        ("ITEMCACH.DAT", state_flex([bytes(arrays), bytes(about)])),
        ("NPCDATA.DAT", state_flex([bytes(people)])),
        ("NONFIXED.DAT", map_flex({3: egg})),
    ]
    for path in (base / "SAVEGAME" / "U8SAVE.000", base / "U8SAVE.001"):
        path.write_bytes(save_bytes(parts))
    (base / "U8.EXE").write_bytes(program({20: TROLL, 30: (1, 1)}))
    static = base / "STATIC"
    shapes = [_u8_shape(4) if n == 20 else b"" for n in range(21)]
    (static / "U8SHAPES.FLX").write_bytes(state_flex(shapes))
    (static / "ANIM.DAT").write_bytes(u8_moves({20: {2: (40,)}}, 1))
    pointer = b"\x6b\x40\x06"
    look = b"\x5a\0" + u8_text("troll") + pointer + u8_engine(0x49, 8)
    classes = [b""] * 20 + [u8_class({0: look + b"\x65\x04\x6e\xf8\x79"})]
    names = bytes(4 + 13 * 20) + b"TROLL".ljust(13, b"\0")
    (base / "USECODE").mkdir(exist_ok=True)
    (base / "USECODE" / "EUSECODE.FLX").write_bytes(state_flex([b"", names, *classes]))


def _u9_people(base: Path) -> None:
    """A baker in region 9, somebody on no map, and a goblin to copy."""
    words = lambda *values: struct.pack("<4H", *values)  # noqa: E731
    people = [
        _u9_npc("Avatar", pool_handle=1, region=9, pos=(1, 2, 3)),
        _u9_npc(
            "Ann", pool_handle=2, gender=1, region=9, pos=(5, 6, 7),
            health=(9, 9, 9), core_codes=(3, 0x1E1E1E00, 0), state_flags=1,
        ),
        _u9_npc("Ghost", trait_flags=0x210),
        _u9_npc(
            "Goblin Grunt", state_flags=0x800, health=(50, 50, 50), armor=(4, 0),
            combat_behavior_id=0,
        ),
        _u9_npc(),
        *(_u9_npc(f"Extra {n}", pool_handle=3) for n in range(12)),
    ]  # fmt: skip
    block = b"".join(people)
    write_flx(base / "runtime" / "NPC.FLX", {0: block})
    step_ = lambda code, *values: bytes([code]) + words(*values)  # noqa: E731
    baker = _u9_activity(
        [
            _u9_sequence(
                1,
                "Sequence 1",
                [
                    step_(1, 6, 7, 8 * 60 + 5, 40),
                    step_(4, 18, 0, 0, 20 << 2),
                    step_(6, 1, 0, 0, 0),
                    step_(7, 2, 0, 0, 0),
                ],
            ),
            _u9_sequence(2, "to bed", [step_(3, 99, 4, 0, 0), step_(5, 3, 0, 0, 0)]),
            _u9_sequence(3, "idle", []),
        ]
    )
    write_flx(
        base / "static" / "activity.flx",
        {1: baker, 2: _u9_activity([_u9_sequence(1, "nothing", [])])},
        count=8,
    )
    saved = block.replace(b"Ann\0", b"Eve\0")
    (base / "u9game1.sav").write_bytes(
        _u9_save(maps=(), processes=b"\xff" * 1032 + saved + b"\xff" * 700)
    )


LAZARUS_PEOPLE = """
[t:template,n:base_npc] {
  [common] { screen_name = "Somebody"; } [aspect] { max_life = 60; is_invincible = true; }
  [actor] { alignment = aa_neutral; portrait_icon = b_u6p_g_ig_icon_ann; }
}
[t:template,n:ann_npc] {
  specializes = base_npc; [common] { screen_name = "Ann"; }
  [britannia_actor] { convo_key_name = ann; is_shopkeeper = true; strength = 12; }
  [schedule] { npc_storage_template_name = storage_npc_ann; }
  [inventory] {
    gold = 35; [equipment] { es_feet = boots; }
    [other] { il_main = #armor/1-5; il_main = boots; il_active_primary_spell = zap; }
  }
}
[t:template,n:guard_npc] {
  specializes = base_npc;
  [britannia_actor] { convo_key_name = guard; guard_portrait = b_uvl_gui_por_guardm; }
}
[t:template,n:lost_npc] { specializes = base_npc; [britannia_actor] { convo_key_name = lost; } }
[t:template,n:ann_sched_2000] {
  extra_doc = "Asleep in bed";
  [local_schedule_starter] {
    npc_template_name = ann_npc; start_time = 2000; stop_time = 0655; is_sleep_schedule = true;
  }
}
[t:template,n:ann_sched_0655] {
  extra_doc = "Baking";
  [local_schedule_starter] { npc_template_name = ann_npc; start_time = 0655; stop_time = 2000; }
}
[t:template,n:boots] {
  [common] { screen_name = "Boots"; } [gui] { inventory_icon = b_gui_boots; }
}
[t:template,n:rat] {
  [common] { screen_name = "Rat"; } [actor] { alignment = aa_evil; } [aspect] { max_life = 7; }
  [attack] { damage_min = 1; damage_max = 3; }
  [inventory] { [pcontent] { [all*] {
    chance = 0.5;
    [oneof*] { chance = 0.25; il_main = boots; es_feet = boots; }
    [gold*] { min = 3; max = 5; }
  } } }
}
[t:template,n:unused_rat] { specializes = rat; }
[t:template,n:gen_rats] { [mob_generator] { mob_template_names = "rat"; } }
"""


def _lazarus_people(workspace: Path) -> dict:
    from tests.test_dungeon_siege import make_raw, placed

    spot = "0,0,1,0x10"
    return _lazarus(
        workspace,
        LAZARUS_PEOPLE,
        {
            "special": placed("ann_sched_2000", spot) + placed("ann_sched_0655", spot),
            "actor": placed("guard_npc", spot) + placed("rat", spot),
            "generator": placed("gen_rats", spot),
        },
        {
            "art/bitmaps/uvl/gui/portraits/b_uvl_gui_por_ann.psd": _psd((9, 8, 7)),
            "art/bitmaps/uvl/gui/portraits/b_uvl_gui_por_guardm.psd": _psd((1, 1, 1)),
            "art/bitmaps/uvl/gui/inventory/b_gui_boots.raw": make_raw(),
            "art/bitmaps/uvl/gui/inventory/b_gui_boots.psd": _psd((0, 0, 0)),
        },
    )  # fmt: skip


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with people in it, as the config file names it."""
    if game_id == "u5laz":
        import tomli_w

        monkeypatch.setattr(_stores, "drives", lambda: [])
        monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
        config_path = workspace / "titan.toml"
        text = tomli_w.dumps({game_id: _lazarus_people(workspace)})
        config_path.write_text(text, encoding="utf-8")
        config = _config.load_config(str(config_path))
        return config_path, config, _meta.list_flavors(game_id, config)[0]
    config_path, config, flavor = _placed_install(game_id, workspace, monkeypatch)
    base = workspace / "game"
    if game_id in ENGINE_GAMES:
        _tile_people(engine_folder(base, game_id), game_id)
    elif game_id in ("uw1", "uw2"):
        data = base / "DATA"
        (data / "OBJECTS.DAT").write_bytes(_creatures())
        (data / "CHARHEAD.GR").write_bytes(b"\1" + struct.pack("<H", 2))
        # Shak is on one level, and on the other a goblin nobody knows.
        level = _uw_level()
        nobody = bytearray(level)
        nobody[0x4000 + 6 * 27 + 8 + 18] = 0
        second = game_id == "uw2"
        none = bytes(len(level))
        blocks = {0: level, 1: nobody, 2: none} if second else {0: level, 1: nobody}
        ark = (
            _uw2_ark(blocks)
            if second
            else _uw1_ark({n: blocks.get(n, none) for n in range(9)})
        )
        (data / "LEV.ARK").write_bytes(ark)
    elif game_id in ("u7bg", "u7si"):
        monkeypatch.setattr("titan.u7.install.default_u7_exult_flx", lambda game: None)
        _u7_people(base / "STATIC")
    elif game_id == "u8":
        _u8_people(base / "ENGLISH")
    else:
        _u9_people(base)
    return config_path, config, flavor


def _sets(
    flavor: _meta.Flavor, config: dict, save: Path | None = None
) -> dict[tuple[str, str], PlacedSet]:
    """Subject and key -> the set, opened."""
    where = str(save) if save else None
    return {
        (info.subject, info.key): info.open()
        for subject in SUBJECTS
        for info in _meta.list_placed(flavor, config, subject, where)
    }


def _lines(placed: PlacedSet) -> list[tuple]:
    return [(e.index, e.name, e.note, e.place) for e in placed.entries]


def _tree(things: tuple[Thing, ...]) -> list:
    """Names (after the time of day), each followed by what is in it."""
    said: list = []
    for thing in things:
        said.append(" ".join(filter(None, (thing.when, thing.name))))
        if thing.contents:
            said.append(_tree(thing.contents))
    return said


# -- each game's lists ---------------------------------------------------------------------------

GOBLINS = [(GOBLIN, "goblin", "health 20, armour 2", None)]
U7_LINES = {
    ("npcs", "people"): [
        (0, "Iolo", "wall", (256, 256, 3)), (1, "Ann", "wall", None),
        (2, "Mortis", "wall, dead", None),
    ],
    ("schedules", "people"): [(1, "Ann", "sleep, eat", None)],
    ("monsters", "monsters"): [
        (BREAD, "bread", "evil, strength 10, armour 2", None),
        (529, "slime", "evil, strength 20, armour 2", None),
    ],
}  # fmt: skip
IOLO = [
    (5, "Iolo Arbalest", "sword", (10, 20, 0)), (6, "dragon", "", (3, 4, 1)),
]  # fmt: skip
CREATURES = [
    *((n, "junk", "neutral, health 0, damage 0", None) for n in range(8)),
    (9, "dragon", "evil, health 40, damage 1 to 12", None),
]
LINES = {
    "u5laz": {
        ("npcs", "people"): [(0, "Ann", "shopkeeper", None), (6, "Somebody", "", None)],
        ("schedules", "people"): [(0, "Ann", "Baking, Asleep in bed", None)],
        ("monsters", "monsters"): [(8, "Rat (rat)", "health 7, damage 1 to 3", None)],
    },
    "u6": {
        ("npcs", "people"): IOLO,
        ("schedules", "people"): [(5, "Iolo Arbalest", "sleep, wander", None)],
        ("monsters", "monsters"): CREATURES,
    },
    "md": {
        ("npcs", "people"): [
            (1, "Avatar", "junk", (0, 0, 0)), (2, "Spector", "junk", (1, 0, 0)),
            (3, "Nellie Bly", "junk", (2, 0, 0)), *IOLO,
        ],
        ("schedules", "people"): [(5, "Iolo Arbalest", "sleep, wander", None)],
        ("monsters", "monsters"): CREATURES,
    },
    "se": {
        ("npcs", "people"): [
            (1, "Avatar", "junk", (0, 0, 0)), *IOLO, (9, "Triolo", "junk", (1, 0, 0)),
        ],
        ("schedules", "people"): [(5, "Iolo Arbalest", "sleep, wander", None)],
        ("monsters", "monsters"): CREATURES,
    },
    "uw1": {
        ("npcs", "people"): [(1006, "Shak", "goblin", (13.25, 5.5, 16.0))],
        ("npcs", "creatures"): [(2006, "goblin", "", (13.25, 5.5, 16.0))],
        ("monsters", "monsters"): GOBLINS,
    },
    "uw2": {
        ("npcs", "people"): [(6, "Shak", "goblin", (13.25, 5.5, 16.0))],
        ("npcs", "creatures"): [(1006, "goblin", "", (13.25, 5.5, 16.0))],
        ("monsters", "monsters"): GOBLINS,
    },
    "u7bg": U7_LINES,
    "u7si": U7_LINES,
    "u8": {
        ("npcs", "people"): [
            (1, "Avatar", "dead", None), (7, "Mordea", "TROLL", (640, 320, 8)),
        ],
        ("monsters", "monsters"): [
            (20, "troll", "health 150 to 225, damage 10 to 28", None),
        ],
    },
    "u9": {
        ("npcs", "people"): [
            (0, "Avatar", "", (1, 2, 3)), (1, "Ann", "", (5, 6, 7)),
            (2, "Ghost", "boss, undead", None),
            *((5 + n, f"Extra {n}", "", None) for n in range(12)),
        ],
        ("schedules", "people"): [
            (
                1, "Ann",
                "walk, keep shop, use chest, do to bed, appear elsewhere, talk", None,
            )
        ],
        ("monsters", "monsters"): [(3, "Goblin Grunt", "health 50, armour 4", None)],
    },
}  # fmt: skip


@pytest.mark.parametrize("game_id", LISTED)
def test_who_is_in_a_game(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    sets = _sets(flavor, config)
    assert {where: _lines(placed) for where, placed in sets.items()} == LINES[game_id]
    pictures = {
        info.key: info for info in _meta.list_pictures(flavor, config, "sprites")
    }
    for info in _meta.list_placed(flavor, config):
        if info.subject in SUBJECTS:
            assert info.args == {
                "placed_map": info.key, "numbers": "",
                **({"save": ""} if "save" in info.args else {}),
            }  # fmt: skip
            noun = "monster" if info.subject == "monsters" else "person"
            assert info.noun == noun and info.path.is_file()
            if game_id not in ("uw1", "uw2"):  # these have no pictures here
                for key in filter(None, (info.pictures, info.portraits)):
                    assert key in pictures, key


@dataclass(frozen=True)
class Known:
    """What is said of one line besides its name, note and place."""

    facts: dict
    """Some of the details."""
    map: str = ""
    holds: list | None = None
    """What it has, or does, with what is in that."""
    picture: tuple[int, int] | None = None
    portrait: tuple[int, int] | None = None


SWORDSMAN = {"alignment": "good", "health": 35, "strength": 15}
GOBLIN_FACTS = {
    "flies": True, "speed": 6, "treasure_percent": 50, "experience": 45,
    "attacks": "4 damage, skill 5, 70%; 9 damage, skill 6, 30%",
}  # fmt: skip
GOBLIN_KIND = Known(GOBLIN_FACTS, "", ["sword", "key", "food"], (GOBLIN, 0))
SHAK = {"person_number": 2, "health": 33, "attitude": "hostile"}
U7_KNOWN = {
    ("npcs", "people", 0): Known(
        {"map": "Main world", "in_party": True, "activity": "farm", "food": 24},
        "0", ["chest", ["bread"]], (WALL, 0), (24, 0),
    ),
    ("npcs", "people", 2): Known({"health": 23}, "", None, (WALL, 0)),
    ("schedules", "people", 1): Known({}, "", ["06:00 sleep", "12:00 eat"], (WALL, 0)),
    ("monsters", "monsters", 529): Known(
        {"dexterity": 12, "vulnerable_to": "fire", "summons": True},
        "", ["bread", "chest", "bread"], (529, 0),
    ),
}  # fmt: skip
KNOWN = {
    "u5laz": {
        ("npcs", "people", 0): Known(
            {"map": "doom1: Doom", "strength": 12, "gold": 35, "cannot_die": True},
            "region:doom1", ["Boots", "any armor/1-5", "Boots", "zap"], None, (0, 0),
        ),
        ("npcs", "people", 6): Known({"conversation": "guard"}, "region:doom1", None, None, (1, 0)),
        ("schedules", "people", 0): Known(
            {}, "region:doom1", ["06:55 Baking", "20:00 Asleep in bed"], None, (0, 0)
        ),
        ("monsters", "monsters", 8): Known(
            {"standing_there": 1, "brought_by": 2, "regions": "doom1: Doom"},
            "", ["Boots", "Boots", "gold"],
        ),
    },
    "u6": {
        ("npcs", "people", 5): Known(SWORDSMAN, "surface", ["sword"], (1, 0), (4, 0)),
        ("npcs", "people", 6): Known({"map": "Dungeon level 0"}, "dungeon:0"),
        ("schedules", "people", 5): Known(
            {"map": "Surface"}, "surface", ["20:00 sleep", "06:00 wander"], (1, 0), (4, 0)
        ),
        ("monsters", "monsters", 9): Known(
            {"flies": True, "casts": "Detect Magic", "experience": 29, "standing_there": 1,
             "brought_by": 2, "maps": "Surface, Dungeon level 0"},
            "", ["junk", "junk", "junk", "sword", "junk", ["junk"] * 6, "junk"], (2, 0),
        ),
    },
    "md": {
        ("npcs", "people", 3): Known({"in_party": True}, "surface"),
        ("npcs", "people", 5): Known(SWORDSMAN, "surface", ["sword"], (1, 0), (5, 0)),
        ("schedules", "people", 5): Known(
            {"map": "Surface"}, "surface", ["20:00 sleep", "06:00 wander"], (1, 0), (5, 0)
        ),
        ("monsters", "monsters", 9): Known(
            {"flies": True, "experience": 70, "standing_there": 1, "brought_by": 1,
             "maps": "Surface, Underground level 0"},
            "", None, (2, 0),
        ),
    },
    "se": {
        ("npcs", "people", 9): Known({"in_party": True}, "surface"),
        ("npcs", "people", 5): Known(SWORDSMAN, "surface", ["sword"], (1, 0), (4, 0)),
        ("schedules", "people", 5): Known(
            {"map": "Surface"}, "surface", ["20:00 sleep", "06:00 wander"], (1, 0), (4, 0)
        ),
        ("monsters", "monsters", 9): Known(
            {"flies": True, "experience": 70, "standing_there": 1, "brought_by": 2,
             "maps": "Surface, Underground level 0"},
            "", None, (2, 0),
        ),
    },
    "uw1": {
        ("npcs", "people", 1006): Known(
            {"map": "Level 1", **SHAK}, "level:1", None, (GOBLIN, 0), (1, 0)
        ),
        ("npcs", "creatures", 2006): Known({"map": "Level 2"}, "level:2", None, (GOBLIN, 0)),
        ("monsters", "monsters", GOBLIN): GOBLIN_KIND,
    },
    "uw2": {
        ("npcs", "people", 6): Known(SHAK, "slot:0", None, (GOBLIN, 0), (1, 0)),
        ("monsters", "monsters", GOBLIN): GOBLIN_KIND,
    },
    "u7bg": U7_KNOWN,
    "u7si": U7_KNOWN,
    "u8": {
        ("npcs", "people", 1): Known({"dead": True}, "", None, (1, 0)),
        # Frame 260: the high byte is among the person's own things.
        ("npcs", "people", 7): Known(
            {"map": "Map 3", "health": 30, "intelligence": 12}, "3", ["SACK", ["COINS"]], (20, 260)
        ),
        # Without the shape of the real troll it isn't known what it leaves.
        ("monsters", "monsters", 20): Known(
            {
                "usecode_class": "TROLL", "health": "150 to 225", "standing_there": 1,
                "brought_by": 1, "maps": "Map 3",
            },
            "", None, (20, 43),
        ),
    },
    "u9": {
        ("npcs", "people", 1): Known(
            {"map": "Britannia", "female": True, "health": 9, "might": 3, "cannot_die": True},
            "region:9",
        ),
        ("schedules", "people", 1): Known(
            {"map": "Britannia"}, "region:9",
            [
                "Sequence 1", ["08:05 walk", "keep shop", "use chest", "do to bed"],
                "to bed", ["appear elsewhere", "talk"],
            ],
        ),
        ("monsters", "monsters", 3): Known({"fights_as": "avatar"}),
    },
}  # fmt: skip


@pytest.mark.parametrize("game_id", LISTED)
def test_what_is_known_of_somebody(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    sets = _sets(flavor, config)
    for (subject, key, number), known in KNOWN[game_id].items():
        [thing] = sets[subject, key].read(number)
        assert thing.role == ("monster" if subject == "monsters" else "person")
        assert known.facts.items() <= dict(thing.details).items(), number
        assert (thing.map, _tree(thing.contents), thing.picture, thing.portrait) == (
            known.map, known.holds or [], known.picture, known.portrait,
        ), number  # fmt: skip


STEPS = {
    "u5laz": [("06:55", None, "region:doom1"), ("20:00", None, "region:doom1")],
    "u6": [("20:00", (11, 21, 0), "surface"), ("06:00", (10, 20, 0), "surface")],
    "md": [("20:00", (11, 21, 0), "surface"), ("06:00", (10, 20, 0), "surface")],
    "se": [("20:00", (11, 21, 0), "surface"), ("06:00", (10, 20, 0), "surface")],
    "u7bg": [("06:00", (301, 401, 1), "0"), ("12:00", (300, 400, 1), "0")],
    "u7si": [("06:00", (301, 401, 1), "0"), ("12:00", (300, 400, 1), "0")],
    # A walk to a marker, and one to a marker there isn't.
    "u9": [
        ("08:05", (4108, 22, 32), "region:9"), ("", None, ""), ("", None, ""),
        ("", None, ""), ("", None, ""), ("", None, ""),
    ],
}  # fmt: skip


@pytest.mark.parametrize("game_id", STEPS)
def test_a_day_says_when_and_where(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    placed = _sets(flavor, config)["schedules", "people"]
    [thing] = placed.read(placed.entries[0].index)
    steps = [
        step for day in thing.contents for step in (day.contents or (day,))
    ]  # Ultima IX's are in sequences
    assert {step.role for step in steps} == {"step"}
    assert [(step.when, step.place, step.map) for step in steps] == STEPS[game_id]
    titles = {info.key: info.title for info in _meta.list_maps(flavor, config)}
    for done in steps:
        assert done.details.get("map", "") == titles.get(done.map, "")


@pytest.mark.parametrize("game_id", ["u5laz", "u6", "uw1", "uw2", "u7bg"])
def test_how_often_a_monster_has_something(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    placed = _sets(flavor, config)["monsters", "monsters"]
    [thing] = placed.read(placed.entries[-1].index)
    some = [
        ("sword", "always"), ("key", "25% of the time"), ("food", "50% of the time"),
    ]  # fmt: skip
    assert [(has.name, has.note) for has in thing.contents] == {
        # Half of half the time there is one of two things.
        "u5laz": [
            ("Boots", "one of 2, 12.5% of the time"),
            ("Boots", "one of 2, 12.5% of the time"),
            ("gold", "3 to 5, 50% of the time"),
        ],
        # The bow, its arrows and a spear, then what protects, then treasures.
        "u6": [
            ("junk", "50% of the time"), ("junk", "12 to 24, 50% of the time"),
            ("junk", "6 to 12, 25% of the time"), ("sword", "50% of the time"),
            ("junk", "50% of the time"), ("junk", "2 to 60, 25% of the time"),
        ],
        "uw1": some,
        "uw2": some,
        "u7bg": [
            ("bread", "4, 50% of the time"), ("chest", "always"),
            ("bread", "2 to 20, always"),
        ],
    }[game_id]  # fmt: skip


# -- saves, mods, missing and damaged files -----------------------------------------------------


@pytest.mark.parametrize(
    ("game_id", "save"),
    [
        ("u6", "SAVEGAME"), ("md", "MARTIAN/SAVEGAME"), ("se", "SAVAGE/SAVEGAME"),
        ("u7bg", "../exult00bg.sav"),
        ("u8", "ENGLISH/U8SAVE.001"), ("u9", "u9game1.sav"),
    ],
)  # fmt: skip
def test_who_is_in_a_save(
    game_id: str, save: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    path = (workspace / "game" / save).resolve()
    if game_id == "u7bg":
        people = struct.pack("<HH", 1, 0) + npc_bytes("Eve")
        path.write_bytes(_u7_start(**{"npc.dat": people}))
    infos = {
        info.subject: info
        for info in _meta.list_placed(flavor, config, save=str(path))
        if info.key in ("people", "monsters")
    }
    people_in = {e.index: e.name for e in infos["npcs"].open().entries}
    if game_id == "u7bg":
        assert people_in == {0: "Eve"}
        assert infos["schedules"].open().entries == ()
    elif game_id == "u8":
        assert people_in == {1: "Avatar", 7: "Mordea"}
    elif game_id == "u9":
        assert people_in[1] == "Eve"
    else:
        assert people_in[5] == "Iolo Arbalest"
    # These say the same whatever the save.
    for subject in ("monsters", "schedules"):
        if subject in infos and game_id != "u7bg":
            assert infos[subject].path != path


def test_a_mods_people(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """They are in the mod's own INITGAME.DAT; its monsters replace some of the game's."""
    _, config, base = _configured("u7bg", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    patch.mkdir(parents=True)
    people = struct.pack("<HH", 1, 0) + npc_bytes("Modder")
    (patch / "initgame.dat").write_bytes(_u7_start(**{"npc.dat": people}))
    (patch / "monsters.dat").write_bytes(b"\1" + definition(BREAD, 25, equip=0))
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7bg", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "bg", "mod": "mymod"},
    )  # fmt: skip
    sets = _sets(flavor, config)
    assert [e.name for e in sets["npcs", "people"].entries] == ["Modder"]
    notes = {e.name: e.note for e in sets["monsters", "monsters"].entries}
    assert notes["bread"] == "evil, strength 25, armour 2"
    assert notes["slime"] == "evil, strength 20, armour 2"


@pytest.mark.parametrize(
    ("game_id", "gone", "left"),
    [
        ("u5laz", "../lazarus/resources/Lazarus.dsmap", []),
        ("u6", "LZDNGBLK", []),
        ("u6", "SCHEDULE", ["npcs", "monsters"]),
        ("u6", "GAME.EXE", ["npcs", "schedules"]),
        ("md", "MARTIAN/LZOBJBLK", []),
        ("se", "SAVAGE/SCHEDULE", ["npcs", "monsters"]),
        ("uw1", "DATA/OBJECTS.DAT", ["npcs", "npcs"]),
        ("uw2", "DATA/LEV.ARK", []),
        ("u7bg", "STATIC/MONSTERS.DAT", ["npcs", "schedules"]),
        ("u7si", "STATIC/INITGAME.DAT", ["monsters"]),
        ("u8", "ENGLISH/SAVEGAME/U8SAVE.000", []),
        ("u8", "ENGLISH/U8.EXE", ["npcs"]),
        ("u9", "runtime/NPC.FLX", []),
        ("u9", "static/activity.flx", ["npcs", "monsters"]),
    ],
)
def test_what_is_listed_without_a_file(
    game_id: str, gone: str, left: list[str], workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    (workspace / "game" / gone).unlink()
    found = [i.subject for s in SUBJECTS for i in _meta.list_placed(flavor, config, s)]
    assert found == left


def test_people_without_the_files_that_name_them(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, gone, where, line in (
        ("u6", ["CONVERSE.A", "PORTRAIT.A"], ("npcs", "people"), (5, "sword", None)),
        ("md", ["MARTIAN/TALK.LZC"], ("npcs", "people"), (5, "sword", (5, 0))),
        ("se", ["SAVAGE/TALK.LZC"], ("npcs", "people"), (5, "sword", (4, 0))),
        ("uw1", ["DATA/STRINGS.PAK"], ("monsters", "monsters"), (GOBLIN, "#70", None)),
        ("uw2", ["DATA/CHARHEAD.GR"], ("npcs", "people"), (6, "Shak", None)),
        ("u7bg", ["STATIC/FACES.VGA"], ("npcs", "people"), (0, "Iolo", None)),
        ("u9", ["static/TYPENAME.FLX"], ("schedules", "people"), (1, "Ann", None)),
    ):
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        for name in gone:
            (folder / "game" / name).unlink()
        placed = _sets(flavor, config)[where]
        names = {entry.index: entry.name for entry in placed.entries}
        [thing] = placed.read(line[0])
        assert (names[line[0]], thing.portrait) == line[1:], game_id


@pytest.mark.parametrize(
    ("game_id", "name", "data", "subject"),
    [
        ("u6", "SCHEDULE", b"short", "schedules"),
        ("u6", "GAME.EXE", b"short", "monsters"),
        ("md", "MARTIAN/GAME.EXE", dos_program(bytes(500)), "monsters"),
        ("se", "SAVAGE/LZDNGBLK", b"short", "npcs"),
        ("uw1", "DATA/OBJECTS.DAT", b"short", "monsters"),
        ("u7bg", "STATIC/MONSTERS.DAT", b"\5short", "monsters"),
        ("u8", "ENGLISH/SAVEGAME/U8SAVE.000", b"short", "npcs"),
        ("u8", "ENGLISH/U8.EXE", b"short", "monsters"),
        ("u9", "runtime/NPC.FLX", b"short", "npcs"),
    ],
)
def test_a_damaged_file(
    game_id: str, name: str, data: bytes, subject: str, workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """The set is there; opening it says what is wrong with the file."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    (workspace / "game" / name).write_bytes(data)
    info = _meta.list_placed(flavor, config, subject)[0]
    with pytest.raises((TitanError, ValueError)):
        info.open()


# -- the commands --------------------------------------------------------------------------------


COMMANDS = {
    "npcs": ("npcset", "--npcs"),
    "schedules": ("scheduleset", "--npcs"),
    "monsters": ("monsterset", "--monsters"),
}


def test_every_game_with_people_has_the_commands() -> None:
    found = {
        game.id: tuple(s for s in SUBJECTS if _meta.has_placed(game.id, s))
        for game in _meta.GAMES
    }
    assert found.pop("akalabeth") == ("monsters",)
    assert {game: subjects for game, subjects in found.items() if subjects} == LISTED
    root = typer.main.get_command(app)
    for subject, (start, option) in COMMANDS.items():
        for game in _meta.GAMES:
            commands = root.commands[game.cli_group].commands
            path = _meta.placed_command(game.id, subject)
            assert _meta.has_placed(game.id, subject) == (path is not None)
            assert (path is None) != (f"{start}-export" in commands), game.id
            if path is None:
                continue
            assert path == (game.cli_group, f"{start}-export")
            for name in ("list", "export"):
                params = {p.name: p for p in commands[f"{start}-{name}"].params}
                more = {"output"} if name == "export" else set()
                more |= {"game", "mod"} if game.game_option else set()
                more |= {"save"} if game.saves and subject != "monsters" else set()
                assert set(params) - {"help"} == {
                    "placed_map", "numbers", "output_format",
                } | more, (game.id, subject)  # fmt: skip
                assert params["numbers"].opts == [option]
                info = _meta.command_meta(game.cli_group, f"{start}-{name}")
                assert info is not None and info.subject == subject
                assert info.action == ("view" if name == "list" else name)


@pytest.mark.parametrize("game_id", LISTED)
def test_the_listed_arguments_export_the_people(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, lines' numbers in ``numbers``."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    # Without a table of Exult's flavors the command takes the game's folder.
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)
    seen = []
    for subject in SUBJECTS:
        for info in _meta.list_placed(flavor, config, subject):
            seen.append((subject, info.key))
            found = info.open()
            line = found.entries[-1]
            path = _meta.placed_command(game_id, subject)
            command = [*path, info.args["placed_map"], *_options(game_id)]  # type: ignore[misc]
            option = [COMMANDS[subject][1], f"{line.index}"]
            result = _run(config_path, *command, *option, "--format", "json")
            assert result.exit_code == 0, result.output
            said = json.loads(results.read_text(encoding="utf-8"))
            [file] = map(Path, said["outputs"])
            assert file.name == f"{info.key}.json"
            rows = json.loads(file.read_text(encoding="utf-8"))
            assert rows == json.loads(json.dumps(list(thing_rows(found, [line.index]))))
            assert f"of {info.title} -> " in result.output
    assert seen == list(LINES[game_id])


def test_people_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _configured("u7bg", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)

    def shown(*argv: str) -> str:
        result = _run(config, "u7", *argv, "--game", "bg")
        assert result.exit_code == 0, result.output
        return result.output

    assert "people  People; INITGAME.DAT" in shown("npcset-list")
    text = shown("npcset-list", "people")
    assert "3 people" in text
    assert "0  Iolo: wall (Main world, 256, 256, 3)" in text
    text = shown("npcset-list", "people", "--npcs", "0")
    assert "in party True" in text and "in Iolo, chest: bread" in text
    text = shown("scheduleset-list", "people", "--npcs", "1")
    assert "  06:00  sleep (Main world, 301, 401, 1, days 1, 2)" in text
    assert "529  slime: evil, strength 20" in shown("monsterset-list", "monsters")

    lines = json.loads(shown("npcset-list", "people", "--format", "json"))["lines"]
    assert lines[0] == {
        "index": 0, "name": "Iolo", "count": 1, "note": "wall",
        "place": [256, 256, 3], "part_of": None, "map": "Main world",
    }  # fmt: skip
    said = json.loads(
        shown("scheduleset-list", "people", "--npcs", "1", "--format", "json")
    )
    assert [(t["name"], t.get("when")) for t in said["things"]] == [
        ("Ann", None), ("sleep", "06:00"), ("eat", "12:00"),
    ]  # fmt: skip


def test_people_as_a_table(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _, _ = _configured("uw1", workspace, monkeypatch)
    result = _run(config, "uw1", "monsterset-export", "monsters", "-o", "new/all.csv")
    assert result.exit_code == 0 and "rows of Monsters" in result.output
    rows = list(csv.DictReader((workspace / "new" / "all.csv").open(encoding="utf-8")))
    assert [(row["name"], row["inside"], row["chance_percent"]) for row in rows] == [
        ("goblin", "", ""), ("sword", "goblin", "100"), ("key", "goblin", "25"),
        ("food", "goblin", "50"),
    ]  # fmt: skip


def test_commands_say_what_went_wrong(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("uw1", workspace, monkeypatch)
    result = _run(config, "uw1", "npcset-export", "folk")
    said = " ".join(
        result.output.replace("\N{BOX DRAWINGS LIGHT VERTICAL}", " ").split()
    )
    assert result.exit_code == 2
    assert "no set called 'folk' (there is people, creatures)" in said
    assert _run(config, "uw1", "npcset-list", "people", "--npcs", "5").exit_code == 2
    assert _run(config, "uw1", "scheduleset-list").exit_code == 2
    assert _run(config, "uw2", "monsterset-list", "monsters").exit_code == 78
