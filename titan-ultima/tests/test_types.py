"""What each game's kinds of things are: the lists (titan._meta.list_placed with the subject
``types``) and the commands every game has for them."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
import typer.main

from tests.engine_fixtures import ENGINE_GAMES, engine_folder
from tests.test_dos_program import dos_program
from tests.test_dungeon_siege import make_raw, make_tank
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import (
    _gr,
    _gump,
    _mul,
    _tiledata,
    _u7_file,
    _u7_shape,
    _u8_shape,
)
from tests.test_placed import (
    BREAD,
    CHEST,
    DOOR,
    EGG,
    GAMES,
    GOBLIN,
    GOLD,
    KEY,
    SACK,
    TORCH,
    U8_NAMES,
    UW_NAMES,
    _configured as _placed_install,
    _options,
    _run,
)
from tests.test_u6_spells import NUMBERS, spellbook
from tests.test_u6_weapons import arms
from tests.test_u7_monster_browser import weapon
from tests.test_u7_shape_properties import combat
from tests.test_u7_spells import spell_scripts
from tests.test_u8_spells import spell_usecode
from tests.test_u8_weapons import weapons_and_armour
from tests.test_u9_types_dat import _build as _u9_types
from tests.test_u9_spells import spell_texts
from tests.test_u9_text import _string as _u9_string
from tests.test_u9_types_dat import _record as _u9_type
from tests.test_u9_weapons import fighting
from tests.test_uo_spells import TEXTS, cliloc
from tests.test_uw_spells import COUNT, spell_table
from titan import _meta, _results
from titan.cli import app
from titan.errors import InvalidDataError, TitanError
from titan.flex import FlexArchive
from titan.md.weapons import MD_WEAPONS
from titan.placed import Thing, thing_rows
from titan.se.weapons import SE_WEAPONS
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.u6.weapons import U6_WEAPONS
from titan.u9.flx_writer import write_flx
from titan.uw2.strings import GameStrings

SWORD, BOW, ARROW, SHIRT, APPLE, WATER, FIST = 5, 24, 18, 0x23, 0xB1, 0xB2, 15


# -- made-up installs ------------------------------------------------------------------------

_LAZARUS = """
[t:template,n:blade] {
  is_meta_group = true;
  [common] { screen_name = "Blade"; }
  [gui] { equip_slot = es_weapon_hand; inventory_icon = b_gui_blade; }
}
[t:template,n:long_sword] {
  specializes = blade; category_name = "weapons";
  [aspect] { model = m_sword; gold_value = 30; }
  [attack] { damage_min = 2; damage_max = 8; is_two_handed = true; attack_range = 0.5; }
  [common] { screen_name = "Long Sword"; description = "Very sharp.\\nWeight: 5"; }
  [gui] { equip_requirements = strength:12,dexterity:9; }
  [pb_item] { weight = 5; }
}
[t:template,n:coat] {
  [common] { screen_name = "Coat"; }
  [defend] { defense = 4; }
  [gui] { equip_slot = es_chest; }
}
[t:template,n:crate] {
  [common] { screen_name = "Crate"; }
  [attack] { damage_min = 1; damage_max = 1; }
  [inventory] { [pcontent] { [all*] { il_main = long_sword; } } }
  [trapped] { trap = fire; }
}
[t:template,n:an_nox] {
  [common] { screen_name = "Cure"; }
  [magic] { mana_cost = 3; }
  [spell] { spell_circle = 2; incantation = "'An Nox'"; }
}
[t:template,n:guard] { [common] { screen_name = "Guard"; } [actor] { alignment = aa_evil; } }
[t:template,n:nameless] { [aspect] { model = m_box; } }
"""


def _more_of_lazarus(workspace: Path) -> None:
    """Templates of the mod's own and of Dungeon Siege's, of which it has replaced the well,
    and a picture of the sword."""
    folder = workspace / "lazarus" / "resources"
    templates = "world/contentdb/templates/"
    rock = '[t:template,n:rock] { [common] { screen_name = "Rock"; } }'
    well = '[t:template,n:well] { [common] { screen_name = "%s"; } }'
    make_tank(
        workspace / "game" / GAME_FILES["logic"][0],
        {
            templates + "regular/rocks.gas": rock.encode(),
            templates + "regular/wells.gas": (well % "Well").encode(),
            templates + "veteran/rocks.gas": rock.replace("rock", "2w_rock").encode(),
        },
    )
    make_tank(
        folder / LAZARUS_FILES["lazarus_logic"],
        {
            templates + "lazarus/things.gas": _LAZARUS.encode(),
            templates + "lazarus/dev/test.gas": rock.replace("rock", "test").encode(),
            templates + "regular/wells.gas": (well % "Dry Well").encode(),
        },
        priority=1,
    )
    icon = "art/bitmaps/uvl/gui/inventory/b_gui_blade.raw"
    make_tank(folder / LAZARUS_FILES["lazarus_art"], {icon: make_raw()})


_UW_SPELLS = {
    2: (5, "Ort Jux", 1),
    19: (5, "Ort Grav", 2),
    40: (4, "In Mani", 4),
    42: (0, "Quas Lor", 0x85),
    52: (10, "", 9),
    68: (10, "", 9),
}
_UW_SPELL_NAMES = {0: "First", 2: "Magic Arrow", 40: "Heal ", 42: "Night Vision"}


def _more_of_the_underworlds(
    game_id: str, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    common = bytearray(2 + 512 * 11)

    def say(number: int, *values: tuple[int, int]) -> None:
        for at, value in values:
            common[2 + number * 11 + at] = value

    # Two stones, taken, somebody's, worth 260, and in a state of the first kind.
    say(SWORD, (1, 20 << 4 & 0xFF), (2, 20 >> 4), (7, 0xA0), (4, 4), (5, 1))
    say(GOBLIN, (9, 1))
    say(DOOR, (3, 4), (9, 2), (10, 1))
    (data / "COMOBJ.DAT").write_bytes(common)
    items = bytearray(0xD92)

    def put(at: int, *values: int) -> None:
        items[at : at + len(values)] = bytes(values)

    put(0x02 + SWORD * 8, 9, 4, 6, 0, 0, 0, 3, 30)
    put(0x02 + FIST * 8, 1, 2, 1, 0, 0, 0, 6, 255)
    put(0x82 + (ARROW - 16) * 3, 7, 0, 128)
    put(0x82 + (BOW - 16) * 3, 0, 0, ARROW - 16)
    put(0x82 + (23 - 16) * 3, 8, 0, 189)  # what the spell of a magic arrow shoots
    put(0xB2 + (SHIRT - 32) * 4, 3, 255, 0, 1)
    put(0xD32 + (SACK - 128) * 3, 80, 255, 0)
    put(0xD32 + (SACK - 128 + 1) * 3, 200, 0, 0)
    put(0xD62 + (TORCH - 144) * 2, 20, 0)
    put(0xD62 + (TORCH - 144 + 4) * 2, 20, 9)
    put(0xD82 + APPLE - 0xB0, 12, 0xFE)
    (data / "OBJECTS.DAT").write_bytes(items)
    names = dict(UW_NAMES)
    names |= {BOW: "a_bow", ARROW: "an_arrow&arrows", SHIRT: "a_shirt"}
    names |= {APPLE: "an_apple", WATER: "a_bottle of water", SACK + 1: "a_rune bag"}
    names |= {TORCH + 4: "a_lit torch"}
    states = ["ruined", "worn", "", "worn", "fine ", "new", *["broken", "shut"] * 3]
    spells = [_UW_SPELL_NAMES.get(number - 256, "") for number in range(256 + 53)]
    objects = [names.get(item, "") for item in range(512)]
    strings = GameStrings({4: objects, 5: states, 6: spells, 7: []})
    monkeypatch.setattr("titan._uw_types.GameStrings.from_file", lambda path: strings)
    program = data.parent / ("UW.EXE" if game_id == "uw1" else "UW2.EXE")
    program.write_bytes(spell_table(game_id, _UW_SPELLS))
    (data / "SPELLS.GR").write_bytes(_gr(1, 2, 3, None, *range(4, 27)))


_U7_SPELLS = {
    # what each game says at 11, 18 and 24, and what it throws
    "u7bg": ({11: "Vas An Flam", 18: "Vas Flam", 24: "@Des Sanct@"}, {856: 10, 281: 0}),
    "u7si": ({11: "@Vas Frio@", 18: "@Ort Ylem@", 24: "@Rel Por@"}, {856: 10}),
}


def _more_of_ultima_vii(static: Path, game_id: str) -> None:
    said, hits = _U7_SPELLS[game_id]
    (static / "USECODE").write_bytes(spell_scripts(said))
    _u7_file(static / "GUMPS.VGA", {36: _u7_shape(*range(1, 10))})
    ground = bytes([6]) * 64
    shapes = {
        3: ground,
        CHEST: _u7_shape(1, 2),
        GOLD: _u7_shape(3),
        BREAD: _u7_shape(4),
    }
    _u7_file(static / "SHAPES.VGA", {**shapes, EGG: _u7_shape(5)})
    kinds = bytearray((static / "TFA.DAT").read_bytes())
    kinds[CHEST * 3 : CHEST * 3 + 3] = bytes([1 << 3 | 2 << 5, 6, 1 | 2 << 3])
    kinds[BREAD * 3 + 2] = 1 << 6
    kinds[3 * 3] = 1 << 4
    kinds[3072 + CHEST // 2] = 0
    (static / "TFA.DAT").write_bytes(kinds)
    weights = bytearray(1024 * 2)
    weights[CHEST * 2 : CHEST * 2 + 2] = bytes((25, 60))
    (static / "WGTVOL.DAT").write_bytes(weights)
    sword = bytearray(weapon(GOLD, BREAD))
    sword[4 + 2] = 6
    weapons = [sword]
    for shape, damage in sorted(hits.items()):
        thrown = bytearray(weapon(shape, -1))
        # Hurts with fire from 24 squares away, or curses from 30 and always hits.
        thrown[6:9] = damage, 1 << 4, 24 << 3 if damage else 30 << 3 | 1
        thrown[11] = 0 if damage else 1 << 2
        weapons.append(thrown)
    (static / "WEAPONS.DAT").write_bytes(bytes([len(weapons)]) + b"".join(weapons))
    (static / "AMMO.DAT").write_bytes(b"\1" + combat(BREAD, 13, value=GOLD & 0xFF))
    (static / "ARMOR.DAT").write_bytes(b"\1" + combat(CHEST, 10, value=2))
    (static / "READY.DAT").write_bytes(b"\1" + combat(CHEST, 9, value=1 << 3))


def _more_of_ultima_viii(static: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = FlexArchive()
    shapes = {10: _u8_shape(1, 2), 11: _u8_shape(3), 14: _u8_shape(4), 25: _u8_shape(5)}
    archive.records = [shapes.get(number, b"") for number in range(26)]
    archive.save(str(static / "U8SHAPES.FLX"))
    flags = bytearray((static / "TYPEFLAG.DAT").read_bytes())
    flags[10 * 8 : 10 * 8 + 8] = bytes((1 | 2, 6 << 4, 2 << 4, 3 | 4 << 4, 0, 0, 9, 8))
    flags[25 * 8 + 1 : 25 * 8 + 3] = bytes((4, 6))
    flags += bytes(823 * 8 - len(flags))
    for shape, slot in ((539, 1), (540, 6), (821, 6)):
        flags[shape * 8 + 2] = slot
    (static / "TYPEFLAG.DAT").write_bytes(flags)
    names = {**U8_NAMES, 539: "SHIELD", 540: "HAMMER", 816: "SLAYER", 821: "SCIMOKG"}
    monkeypatch.setattr("titan.u8.type_list.load_u8_shape_names", lambda: names)
    does = {540: (9, 4, 0, 0, 0, 4), 816: (9, 4, 0, 0, 0, 0x64)}
    program = weapons_and_armour({**does, 821: (9, 5, 1, 2, 3, 0x32)})
    (static.parent / "U8.EXE").write_bytes(program)
    (static.parent / "USECODE").mkdir(exist_ok=True)
    (static.parent / "USECODE" / "EUSECODE.FLX").write_bytes(spell_usecode())


def _more_of_ultima_online(base: Path) -> None:
    land = {1: ("grass", 0), 2: ("water", 7), 6: ("", 0)}
    items = {4: "deck%s% of cards", 5: "stone wall", 8: "robe", 9: "chest", 10: "lamp"}
    data = bytearray(_tiledata(land, items, {8: 400}))
    struct.pack_into("<I", data, 4 + 2 * 26, 0x80 | 0x40)
    for number, flags, weight, quality, height in (
        (5, 0x10 | 0x40 | 0x2000 | 0x4000, 255, 0, 20),
        (8, 0x400000, 3, 22, 1),
        (9, 0x200000 | 0x800, 8, 0, 125),
        (10, 0x800000, 1, 29, 3),
    ):
        at = 512 * (4 + 32 * 26) + 4 + number * 37
        struct.pack_into("<IBB", data, at, flags, weight, quality)
        data[at + 16] = height
    (base / "tiledata.mul").write_bytes(data)
    (base / "Cliloc.enu").write_bytes(cliloc(TEXTS))
    index, gumps = _mul({0x8C0: _gump(3, 31)}, 0x8C1)
    (base / "gumpidx.mul").write_bytes(index)
    (base / "gumpart.mul").write_bytes(gumps)


def _more_of_ultima_ix(static: Path) -> None:
    types = [_u9_type(n, n) for n in range(8)]
    types[1] = _u9_type(1, 5, 0x80 | 0x100, 255)
    types[2] = _u9_type(2, 6, 0, 3, 2, durability_points=12)
    types[3] = _u9_type(2, 7, 0x2, 254)
    nothing = types[7] = _u9_type(0, 0)  # nothing is known of it
    types += [nothing] * (5690 - len(types))
    for number in _U9_FIGHTS:
        types[number] = _u9_type(number, 9, 0, 4 if number != 4814 else 255)
    (static / "TYPES.DAT").write_bytes(_u9_types(types, npc_type_count=1))
    texts = {number: _u9_string(text) for number, text in spell_texts().items()}
    write_flx(static / "misctext.flx", texts, count=400)
    (static / "bitmap16.flx").write_bytes(b"")
    cut, blunt = (1, 1, 0), (1, 2, 6)
    program = fighting(
        {
            752: (50, 80, 1), 5426: (20, 20, 1), 4773: (10, 30, 30), 4777: (500, 500, 32),
            4814: (55, 85, 64), 5217: (35, 65, 30), 5683: (40, 60, 64),
            4836: (1, 6, 2000), 5689: (45, 50, 4000),
        },
        {
            **{(5, 3): (0, 2, 6), (4773, 0): (1, 0x41, 12), (4777, 0): (1, 4, 18)},
            **{(5217, 0): (1, 1, 13), (5217, 1): cut, (5683, 1): (1, 2, 15)},
            **{(3, 0): (1, 2, 11), (3, 1): blunt, (3, 2): (0, 2, 5), (3, 3): (0, 0, 0)},
            (5683, 2): (0, 2, 15), (5683, 3): (0, 0, 0),
        },
        {(4779, 3): 2, (4779, 4): 6, (5425, 2): 3},
    )  # fmt: skip
    (static.parent / "u9.exe").write_bytes(program)


_U9_FIGHTS = (
    574, 752, 4773, 4777, 4779, 4814, 4836, 5217, 5425, 5426, 5683, 5689,
)  # fmt: skip
_U9_SHOWN = sorted((*_U9_FIGHTS, 1134))  # titan has a name for that one: marker
_FIREBALL, _HEAL = 0x22, 0x06
_SPELLS = {_FIREBALL: ("Fireball", "PF", 0x84), _HEAL: ("Heal", "IM", 0x01)}


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """The made-up install of ``tests/test_placed.py``, with more to say of its things."""
    found = _placed_install(game_id, workspace, monkeypatch)
    base = workspace / "game"
    if game_id == "u5laz":
        _more_of_lazarus(workspace)
    elif game_id in ENGINE_GAMES:
        path = engine_folder(base, game_id) / "TILEFLAG"
        flags = bytearray(path.read_bytes())
        flags[0x1000 + 1], flags[0x1000 + 4] = 25, 255  # swords, junk
        flags[512], flags[0x800 + 512], flags[0x1400 + 512] = 2 | 8, 2 | 16, 1
        flags[5] = 1 | 3 << 4
        path.write_bytes(flags)
        if game_id == "u6":
            image = arms(U6_WEAPONS, damage={4: 9}, protection={1: 2})
            image += spellbook(_SPELLS)
        elif game_id == "md":
            image = arms(MD_WEAPONS, protection={4: 2}, warmth={1: 3, 4: 1})
        else:
            image = arms(SE_WEAPONS, damage={1: 25, 4: 9}, protection={2: 2})
        path.with_name("GAME.EXE").write_bytes(dos_program(image))
    elif game_id in ("uw1", "uw2"):
        _more_of_the_underworlds(game_id, base / "DATA", monkeypatch)
    elif game_id in ("u7bg", "u7si"):
        monkeypatch.setattr("titan.u7.install.default_u7_exult_flx", lambda game: None)
        _more_of_ultima_vii(base / "STATIC", game_id)
    elif game_id == "u8":
        _more_of_ultima_viii(base / "ENGLISH" / "STATIC", monkeypatch)
    elif game_id == "uo":
        _more_of_ultima_online(base)
    else:
        _more_of_ultima_ix(base / "static")
    return found


# -- what is said of them --------------------------------------------------------------------

_STATES = "ruined, worn, fine, new"
_TILES = [
    ("objects", "objects", [1, 2, 4]),
    ("tiles", "all", list(range(2048))),
]
_ITEMS = [SWORD, FIST, ARROW, BOW, SHIRT, GOBLIN, SACK, SACK + 1, TORCH, TORCH + 4]
_ITEMS += [APPLE, WATER, KEY, 0x10F, DOOR, 0x181, 0x187, 0x18B, 0x1A2]
SETS: dict[str, list[tuple[str, str, list[int]]]] = {
    # game: the sets, the picture set that shows them, and the numbers of their lines
    "u5laz": [
        ("objects", "items", [1, 6, 7, 11, 16]),
        ("dungeon-siege", "items", [14]),
    ],
    "u6": [*_TILES, ("spells", "", NUMBERS)],
    "md": _TILES,
    "se": _TILES,
    **{
        game: [("objects", "objects", _ITEMS), ("spells", "icons", list(range(count)))]
        for game, (count, _) in COUNT.items()
    },
    "u7bg": [
        ("objects", "objects", [EGG, BREAD, CHEST, GOLD]),
        ("ground", "ground", [3]),
        ("spells", "windows", [11, 18, 24]),
    ],
    "u8": [
        ("objects", "objects", [10, 11, 14, 16, 20, 25, 539, 540, 816, 821]),
        ("spells", "objects", [0, 8, 13, 16, 81, 86, 93]),
    ],
    "uo": [
        ("objects", "objects", [4, 5, 8, 9, 10]),
        ("ground", "ground", [1, 2]),
        ("spells", "windows", list(range(1, 65))),
    ],
    "u9": [
        ("objects", "items", [1, 2, 3, 4, 5, 6, *_U9_SHOWN]),
        ("spells", "windows", [*range(1, 46), 47]),
    ],
}
SETS["u7si"] = SETS["u7bg"]

_SWORD_TILE = "can't be walked on, does damage, drawn on top, warm"
KNOWN: dict[str, dict[tuple[str, int], tuple[str, str, dict]]] = {
    # game: set and number -> name, note, and details (those that aren't there are None)
    "u5laz": {
        ("objects", 11): (
            "Long Sword",
            "weapon, 2 to 8 damage",
            {
                "template": "long_sword", "description": "Very sharp.", "price": 30,
                "both_hands": True, "worn": "weapon hand", "weight": 5, "range": 0.5,
                "needs": "strength 12, dexterity 9", "category": "weapons",
            },
        ),
        ("objects", 6): ("Coat", "armour, 4 protection", {"worn": "chest", "damage": None}),
        ("objects", 7): ("Crate", "container", {"trapped": True, "damage": "1"}),
        ("objects", 1): (
            "Cure", "spell of circle 2", {"mana": 3, "incantation": "An Nox"},
        ),
        ("objects", 16): ("Dry Well", "", {"template": "well"}),
        ("dungeon-siege", 14): ("Rock", "", {"template": "rock"}),
    },
    "u6": {
        ("objects", 1): (
            "sword",
            "armour, 2 protection, 2.5 stones, gives light",
            {
                "protection": 2, "worn": "head", "damage": None, "weight": 2.5, "can_be_taken": True, "comes_in_numbers": True, "light": 2,
                "flags": _SWORD_TILE, "frames": 2, "first_tile": 512,
            },
        ),
        ("objects", 4): (
            "junk",
            "weapon, 1 to 9 damage",
            {
                "damage": "1 to 9", "range": 1, "hits_by": "strength", "weight": None,
                "can_be_taken": None,
            },
        ),
        ("tiles", 5): ("grass", "water", {"slows_by": 3, "flags": "water"}),
        ("tiles", 512): (
            "sword",
            "can't be walked on, does damage, gives light",
            {"flags": _SWORD_TILE, "slows_by": None},
        ),
        ("spells", _FIREBALL): (
            "Fireball",
            "spell of circle 3, 1 to 20 damage",
            {
                "incantation": "Pw Fw", "circle": 3, "mana": 3, "damage": "1 to 20",
                "reagents": "herb 2, herb 7", "cast_on": "someone", "range": 8,
                "resisted_by": None,
            },
        ),
        ("spells", _HEAL): (
            "Heal",
            "spell of circle 1",
            {"description": "Gives back some health.", "heals": "1 to 30", "damage": None},
        ),
    },
    "uw1": {
        ("objects", SWORD): (
            "sword",
            "weapon, up to 9 damage",
            {
                "slash": 9, "bash": 4, "stab": 6, "skill": "sword", "durability": 30,
                "weight": 2, "value": 260, "can_be_taken": True, "can_be_stolen": True,
                "may_be": _STATES,
            },
        ),
        ("objects", FIST): ("", "weapon, up to 2 damage", {"durability": "never wears"}),
        ("objects", ARROW): ("arrow", "missile, 7 damage", {"damage": 7}),
        ("objects", BOW): ("bow", "weapon", {"shoots": "arrow", "damage": None}),
        ("objects", SHIRT): ("shirt", "armour, 3 protection", {"worn": "body"}),
        ("objects", GOBLIN): ("goblin", "", {"drawn_as": "creature", "weight": None}),
        ("objects", SACK): ("sack", "container", {"holds": 8, "holds_only": None}),
        ("objects", SACK + 1): ("rune bag", "holds runes", {"holds": 20}),
        ("objects", TORCH): ("torch", "", {"brightness": None}),
        ("objects", TORCH + 4): ("lit torch", "light", {"brightness": 9, "lasts": 20}),
        ("objects", APPLE): ("apple", "food", {"feeds": 12}),
        ("objects", WATER): ("bottle of water", "drink", {"feeds": None}),
        ("objects", DOOR): (
            "door", "", {"drawn_as": "3D model", "can_be_used": True, "may_be": "broken, shut"},
        ),
        ("spells", 2): (
            "Magic Arrow",
            "spell of circle 1, 2 to 8 damage",
            {
                "incantation": "Ort Jux", "circle": 1, "mana": 3, "needs": "level 1",
                "damage": "2 to 8", "cast_on": "where the caster aims", "lasts": None,
                "resisted_by": "resistance to magic or missiles", "fails_in": None,
            },
        ),
        ("spells", 40): ("Heal", "spell of circle 7", {"heals": "4 to 32", "needs": "level 13"}),
        ("spells", 42): (
            "Night Vision",
            "spell of circle 8",
            {"brightness": 5, "lasts": "9 to 28 minutes", "mana": 24, "fails_in": None},
        ),
        ("spells", 52): (
            "", "spell without runes",
            {"incantation": None, "circle": None, "mana": None, "needs": None,
             "cast_by": "creatures and things only"},
        ),
    },
    "u7bg": {
        ("objects", CHEST): (
            "chest",
            "armour, 2 protection, container",
            {
                "class": "container", "size": "2 x 3 x 2", "weight": 2.5, "volume": 60,
                "worn": "left hand", "flags": "solid", "frames": 2,
            },
        ),
        ("objects", GOLD): (
            "gold coin",
            "weapon, 6 damage",
            {"class": "comes in numbers", "ammunition": "bread", "damage_type": "normal"},
        ),
        ("objects", BREAD): ("bread", "ammunition, gives light", {"class": "scenery"}),
        ("ground", 3): ("", "", {"flags": "water", "size": None}),
        ("spells", 11): (
            "Great Douse", "spell of circle 1",
            {
                "incantation": "Vas An Flam", "circle": 1, "mana": 1, "range": 25,
                "reagents": "garlic, spider silk", "needs": "level 1", "changed": None,
            },
        ),
        ("spells", 18): (
            "Fire Blast", "spell of circle 2, 10 damage",
            {
                "incantation": "Vas Flam", "damage": 10, "damage_type": "fire", "range": 24,
                "reagents": "black pearl, sulfurous ash", "always_hits": None,
                "cast_on": "someone",
            },
        ),
        ("spells", 24): (
            "Curse", "spell of circle 3",
            {
                "incantation": "Des Sanct", "damage": None, "damage_type": None, "range": 30,
                "always_hits": True, "resisted_by": "intelligence",
                "lasts": "8 minutes on average",
            },
        ),
    },
    "u8": {
        ("objects", 10): (
            "SACK",
            "container",
            {"size": "2 x 3 x 4", "weight": 9, "volume": 8, "flags": "can't be moved, solid"},
        ),
        ("objects", 14): ("", "monster egg", {"frames": 1}),
        ("objects", 16): ("LEVER", "", {"frames": None}),
        ("objects", 25): ("", "weapon", {"worn": "weapon", "flags": "roof"}),
        ("objects", 539): (
            "SHIELD",
            "armour, 3 to 4 protection",
            {
                "protection": "3 to 4", "protection_by_frame": "4 in 0 and 1, 3 in 2 and 3",
                "worn": "shield",
            },
        ),
        ("objects", 540): (
            "HAMMER",
            "weapon, 4 to 13 damage",
            {"damage_type": "blunt", "dexterity_in_attack": None, "special": None},
        ),
        ("objects", 816): (
            "SLAYER",
            "weapon, 4 to 13 damage",
            {
                "damage_type": "blunt, magic", "special": "one blow in ten does 255 damage",
            },
        ),
        ("objects", 821): (
            "SCIMOKG",
            "weapon, 5 to 14 damage",
            {
                "damage_type": "blade, magic", "dexterity_in_attack": 1,
                "dexterity_in_defence": 2, "protection": 3,
                "special": "meant to harm undead twice as much, which the program never does",
            },
        ),
        ("spells", 0): (
            "Death Speak",
            "necromancy",
            {
                "incantation": "Kal Wis Corp", "school": "necromancy", "mana": 1,
                "reagents": "vial of blood, pile of bone shards", "candles": None,
                "cast_on": "someone dead", "uses": None,
            },
        ),
        ("spells", 13): (
            "Flame Bolt",
            "sorcery, 10 to 25 damage",
            {
                "incantation": "In Ort Flam", "mana": "4 to 6 to charge a focus",
                "candles": "red at Aphelion, Mesostel Pa and Perivolcan Ze, the others black",
                "reagents": "volcanic ash (Mesostel Pa), pumice (Perivolcan Ze), "
                "iron (Mesostel Ze)",
                "needs": "wand, rod, staff or symbol", "damage_type": "fire",
            },
        ),
        ("spells", 81): (
            "Confusion Blast",
            "thaumaturgy",
            {"mana": "3 to enchant the book", "needs": "its spellbook"},
        ),
        ("spells", 93): (
            "Divination",
            "theurgy",
            {"mana": 3, "needs": "sextant focus", "reagents": None},
        ),
    },
    "uo": {
        ("objects", 4): ("deck of cards", "", {"can_be_taken": True, "height": None}),
        ("objects", 5): (
            "stone wall",
            "",
            {"weight": None, "height": 20, "flags": "wall, impassable, stops missiles"},
        ),
        ("objects", 8): (
            "robe", "wearable", {"weight": 3, "worn": "outer torso", "worn_look": 400},
        ),
        ("objects", 9): ("chest", "container", {"holds": 125, "flags": "stacks, container"}),
        ("objects", 10): ("lamp", "light source", {"light": 29, "worn": None}),
        ("ground", 2): ("water", "impassable, wet", {"slope_texture": 7}),
        ("spells", 18): (
            "Fireball",
            "spell of circle 3, 26 to 31 damage",
            {
                "incantation": "Vas Flam", "mana": 9, "reagents": "Black Pearl",
                "needs": "10.1 Magery", "casting_time": "1 second",
            },
        ),
        ("spells", 64): (
            "Water",
            "spell of circle 8",
            {"needs": "80.1 Magery, 3 control slots", "casting_time": "2.25 seconds"},
        ),
    },
    "u9": {
        ("objects", 1): (
            "chest",
            "container",
            {
                "model": 5, "can_be_moved": None,
                "flags": "container, solid in its exact shape",
            },
        ),
        ("objects", 2): (
            "apple",
            "can be taken along",
            {"can_be_taken": True, "mass_code": 3, "volume_code": 2, "durability": 12},
        ),
        ("objects", 3): (
            "lever",
            "",
            {
                "can_be_moved": True, "can_be_taken": None, "acts_like": "apple",
                "flags": "stops people only",
            },
        ),
        ("objects", 574): ("", "gives light, can be taken along", {"skill": None}),
        ("objects", 752): (
            "", "shield, 5 to 8 protection, can be taken along",
            {
                "protection": "5 to 8", "worn": "shield hand", "damage": None,
                "attacks": "third special of a one-handed weapon: strikes for 50 to 80 "
                "damage, pushes back and can't be blocked",
            },
        ),
        ("objects", 5426): (
            "", "shield, 2 protection, can be taken along",
            {"protection": "2", "special": "adds 5 to the most mana"},
        ),
        ("objects", 4773): (
            "", "weapon, 10 to 30 damage, can be taken along",
            {
                "damage": "10 to 30", "damage_type": "fire", "skill": "one-handed",
                "reach": 30, "range": None, "special": None,
                "attacks": "third special: strikes with the shield",
            },
        ),
        ("objects", 4777): (
            "", "weapon, 500 damage, can be taken along",
            {"damage": "500", "damage_type": None, "special": "breaks when it hits"},
        ),
        ("objects", 4814): (
            "", "weapon, 55 to 85 damage, with blood on it",
            {
                "attacks": "plain: stuns, first special: pushes back, second special: "
                "knocks down and can't be blocked, third special: no damage",
                "special": "a halberd, though the game names it a suit of armour",
                "can_be_taken": None,
            },
        ),
        ("objects", 4836): (
            "", "weapon, 1 to 6 damage, can be taken along",
            {
                "skill": "ranged", "range": 2000, "reach": None, "special": None,
                "attacks": "first special: three arrows, second special: bursts into "
                "flames for 30 damage and takes a flask of oil, third special: bursts "
                "for 45 damage and takes 20 mana",
            },
        ),
        ("objects", 5689): (
            "", "weapon, 45 to 50 damage, can be taken along",
            {
                "attacks": "first special: three arrows, second special: bursts into "
                "flames for 30 damage and takes a flask of oil, third special: bursts "
                "for 45 damage and takes 10 mana",
            },
        ),
        ("objects", 5217): (
            "", "weapon, 35 to 65 damage, can be taken along",
            {
                "special": "10 more damage to the undead, "
                "the only weapon that harms Lothar",
            },
        ),
        ("objects", 5683): (
            "", "weapon, 40 to 60 damage, can be taken along",
            {
                "special": "one blow in five casts Charm",
                "attacks": "second special: can't be blocked, third special: no damage",
            },
        ),
        ("objects", 4779): (
            "", "armour, up to 8 protection, can be taken along",
            {"protection": "up to 8", "worn": "arms, chest", "special": None},
        ),
        ("objects", 5425): (
            "", "armour, up to 3 protection, can be taken along",
            {
                "worn": "legs",
                "special": "jumps go half as far again, and a quarter higher",
            },
        ),
        ("spells", 8): (
            "Light Heal", "spell of circle 1", {"mana": 5, "heals": 30, "damage": None},
        ),
        ("spells", 13): (
            "Meteorite", "spell of circle 6, 50 to 55 damage",
            {
                "incantation": "Kal Jux Ylem", "circle": 6, "mana": 30, "element": "earth",
                "reagents": "Blood Moss, Mandrake Root, SA", "cast_on": "a place",
                "needs": "6 cleansed shrines to put it in the spellbook",
                "damage": "50 to 55", "damage_type": None,
            },
        ),
        ("spells", 41): (
            "Spirit Speak", "ritual",
            {"description": "To talk with the dead.", "circle": None, "mana": None},
        ),
        ("spells", 47): (
            "Stone", "creatures' spell, 10 to 20 damage",
            {"cast_by": "creatures only", "mana": 10, "needs": None, "element": None},
        ),
    },
}  # fmt: skip
KNOWN["u7si"] = {
    **{line: said for line, said in KNOWN["u7bg"].items() if line[0] != "spells"},
    ("spells", 11): (
        "Cold Blast", "spell of circle 2, 10 damage",
        {
            "incantation": "Vas Frio", "mana": 2, "needs": "level 1", "damage_type": "fire",
            "reagents": "black pearl, sulfurous ash, worm heart",
        },
    ),
    ("spells", 18): (
        "Enchant Missiles", "spell of circle 3", {"cast_on": "arrows or bolts", "damage": None},
    ),
    ("spells", 24): (
        "Blink", "spell of circle 4",
        {"description": "Never works: it always fizzles.", "incantation": "Rel Por"},
    ),
}  # fmt: skip
KNOWN["uw2"] = {
    **{line: said for line, said in KNOWN["uw1"].items() if line[0] != "spells"},
    ("spells", 2): ("Magic Arrow", "spell of circle 1, 2 to 8 damage", {"needs": "level 1"}),
    ("spells", 40): (
        "Heal", "spell of circle 6", {"heals": "4 to 32", "mana": 18, "fails_in": "Britannia"},
    ),
    ("spells", 42): ("Night Vision", "spell of circle 6", {"brightness": 5}),
    ("spells", 68): (
        "", "spell without runes",
        {"cast_by": "nobody: the program has it, but never uses it", "description": None},
    ),
}  # fmt: skip
KNOWN["md"] = {
    **{line: said for line, said in KNOWN["u6"].items() if line[0] != "spells"},
    ("objects", 1): (
        "sword",
        "2.5 stones, gives light",
        {"warmth": 3, "worn": "head", "protection": None, "weight": 2.5},
    ),
    ("objects", 4): (
        "junk", "armour, 2 protection", {"protection": 2, "warmth": 1, "damage": None},
    ),
}  # fmt: skip
KNOWN["se"] = {
    **{line: said for line, said in KNOWN["u6"].items() if line[0] == "tiles"},
    # Object 1 is the magic spear, 2 a shield.
    ("objects", 1): (
        "sword", "weapon, 1 to 25 damage, 2.5 stones, gives light",
        {"damage": "1 to 25", "thrown": True, "hits_by": None, "worn": "right hand"},
    ),
    ("objects", 2): ("dragon", "armour, 2 protection", {"protection": 2, "worn": "left hand"}),
}  # fmt: skip
WITHOUT_PICTURE = {
    ("u5laz", 1),
    ("u5laz", 6),
    ("u5laz", 7),
    ("u5laz", 14),
    ("u5laz", 16),
}
WITHOUT_PICTURE |= {("u6", _FIREBALL), ("u6", _HEAL)}
WITHOUT_PICTURE |= {(game, n) for game in COUNT for n in (2, 40, 52, 68)}
WITHOUT_PICTURE |= {("u8", n) for n in (16, 20, 539, 540, 816, 821)}
WITHOUT_PICTURE |= {("u9", number) for number in (*range(2, 7), 47, *_U9_FIGHTS)}


def _types(flavor: _meta.Flavor, config: dict) -> list[_meta.PlacedSetInfo]:
    return _meta.list_placed(flavor, config, "types")


@pytest.mark.parametrize("game_id", GAMES)
def test_what_a_games_things_are(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    sets = _types(flavor, config)
    assert [(info.key, info.pictures) for info in sets] == [
        (key, pictures) for key, pictures, _ in SETS[game_id]
    ]
    assert sets == [
        i for i in _meta.list_placed(flavor, config) if i.subject == "types"
    ]
    assert all(info.path.is_file() and info.title and info.noun for info in sets)
    opened = {info.key: info.open() for info in sets}
    for key, _, numbers in SETS[game_id]:
        lines = opened[key].entries
        assert [line.index for line in lines] == numbers
        # Nothing is in them, and they aren't anywhere.
        assert all(line.count == 0 and line.place is None for line in lines)
    for (key, number), (name, note, details) in KNOWN[game_id].items():
        [thing] = opened[key].read(number)
        assert isinstance(thing, Thing) and (thing.kind, thing.role) == (number, "type")
        [line] = [line for line in opened[key].entries if line.index == number]
        assert (thing.name, thing.note) == (name, note)
        assert (line.name, line.note) == (name or f"#{number}", note)
        found = {name: thing.details.get(name) for name in details}
        assert found == details, (key, number)
        shown = (game_id, number) not in WITHOUT_PICTURE
        assert (thing.picture is not None) == shown, (key, number)


@pytest.mark.parametrize(
    ("game_id", "gone", "left"),
    [
        ("u5laz", "../lazarus/resources/Lazarus.dsmap", 0),
        ("u6", "TILEFLAG", 1),  # the spells are in the program
        ("md", "MARTIAN/TILEFLAG", 0),
        ("se", "SAVAGE/TILEFLAG", 0),
        ("uw1", "DATA/COMOBJ.DAT", 1),
        ("uw2", "DATA/COMOBJ.DAT", 1),
        ("u7bg", "STATIC/SHAPES.VGA", 0),
        ("u7si", "STATIC/TFA.DAT", 0),
        ("u8", "ENGLISH/STATIC/TYPEFLAG.DAT", 1),
        ("uo", "tiledata.mul", 1),
        ("u9", "static/TYPES.DAT", 1),
    ],
)
def test_types_need_the_file_that_describes_them(
    game_id: str, gone: str, left: int, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    path = workspace / "game" / gone
    sets = _types(flavor, config)
    path.write_bytes(b"\xff" * 5)
    if game_id not in ("u7si", "u8"):  # what they have of the file is what counts
        with pytest.raises((TitanError, ValueError)):
            sets[0].open()
    path.unlink()
    assert len(_types(flavor, config)) == left


def test_types_without_the_files_that_say_more(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, gone, number, expected in (
        ("uw1", ["DATA/OBJECTS.DAT"], SWORD, ("sword", "")),
        ("u7bg", ["STATIC/TEXT.FLX", "STATIC/WEAPONS.DAT"], GOLD, ("", "")),
        ("u6", ["GAME.EXE"], 4, ("junk", "")),
        ("u8", ["ENGLISH/STATIC/U8SHAPES.FLX"], 10, ("SACK", "container")),
        ("u9", ["static/TYPENAME.FLX"], 1, ("", "container")),
    ):
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor = _configured(game_id, folder, monkeypatch)
        for name in gone:
            (folder / "game" / name).unlink()
        [thing] = _types(flavor, config)[0].open().read(number)
        assert (thing.name, thing.note) == expected, game_id


@pytest.mark.parametrize(
    ("game_id", "name", "number", "expected"),
    [
        ("u6", "GAME.EXE", 1, "2.5 stones, gives light"),
        ("md", "MARTIAN/GAME.EXE", 4, ""),
        ("se", "SAVAGE/GAME.EXE", 2, ""),
        ("u8", "ENGLISH/U8.EXE", 540, "weapon"),
        ("u8", "ENGLISH/U8.EXE", 539, "worn: shield"),
        ("u9", "u9.exe", 4773, "can be taken along"),
    ],
)
def test_types_with_another_program(
    game_id: str, name: str, number: int, expected: str, workspace: Path,
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:  # fmt: skip
    """All else is in other files, so the list is there, without what weapons do."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    program = workspace / "game" / name
    assert program.name in _types(flavor, config)[0].notes
    for other in (b"no program", dos_program(bytes(900))):
        program.write_bytes(other)
        caplog.clear()
        [thing] = _types(flavor, config)[0].open().read(number)
        assert thing.note == expected and "damage" not in thing.details
        assert "weapons and armour" in caplog.text and program.name in caplog.text


def test_spells_are_in_the_program_alone(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u6", workspace, monkeypatch)
    spells = _types(flavor, config)[-1]
    assert (spells.key, spells.noun, spells.notes) == ("spells", "spell", ("GAME.EXE",))
    program = workspace / "game" / "GAME.EXE"
    program.write_bytes(dos_program(bytes(900)))
    with pytest.raises(TitanError, match="another version"):
        _types(flavor, config)[-1].open()
    program.unlink()
    assert "spells" not in [info.key for info in _types(flavor, config)]


def test_ultima_onlines_spells(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uo", workspace, monkeypatch)
    spells = _types(flavor, config)[-1]
    assert (spells.key, spells.noun, spells.path.name) == (
        "spells", "spell", "Cliloc.enu",
    )  # fmt: skip
    [clumsy] = spells.open().read(1)
    assert clumsy.picture == (0x8C0, 0)
    [windows] = [
        i for i in _meta.list_pictures(flavor, config, "gumps") if i.key == "windows"
    ]
    assert windows.open().picture(0x8C0).name == "Clumsy"

    # A client without gumps still says what they do.
    game = workspace / "game"
    (game / "gumpidx.mul").unlink()
    spells = _types(flavor, config)[-1]
    assert spells.pictures == "" and spells.open().read(1)[0].picture is None
    (game / "Cliloc.enu").write_bytes(cliloc({500000: "Hail"}))
    with pytest.raises(InvalidDataError, match="no names of spells"):
        _types(flavor, config)[-1].open()
    (game / "Cliloc.enu").unlink()
    assert "spells" not in [info.key for info in _types(flavor, config)]


@pytest.mark.parametrize(("game_id", "name"), [("uw1", "UW.EXE"), ("uw2", "UW2.EXE")])
def test_the_underworlds_spells(
    game_id: str, name: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    spells = _types(flavor, config)[-1]
    assert (spells.key, spells.noun, spells.notes) == ("spells", "spell", (name,))
    [night_vision] = spells.open().read(42)
    # Its place in SPELLS.GR, less one for the empty image before it.
    place = {"uw1": 19, "uw2": 25}[game_id]
    assert night_vision.picture == (place - 1, 0)
    [icons] = [
        i for i in _meta.list_pictures(flavor, config, "gumps") if i.key == "icons"
    ]
    assert icons.open().picture(place - 1).name == f"SPELLS.GR, {place}"

    # What isn't there is left out, or left unsaid.
    data = workspace / "game" / "DATA"
    (data / "SPELLS.GR").unlink()
    (data / "OBJECTS.DAT").unlink()
    (data / "STRINGS.PAK").unlink(missing_ok=True)
    spells = _types(flavor, config)[-1]
    assert spells.pictures == "" and spells.open().read(42)[0].picture is None
    [arrow] = spells.open().read(2)
    assert (arrow.name, arrow.note) == ("", "spell of circle 1")
    program = workspace / "game" / name
    program.write_bytes(bytes(900))
    with pytest.raises(TitanError, match="another version"):
        _types(flavor, config)[-1].open()
    program.unlink()
    assert [info.key for info in _types(flavor, config)] == ["objects"]


def test_ultima_viiis_spells(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, config, flavor = _configured("u8", workspace, monkeypatch)
    spells = _types(flavor, config)[-1]
    assert (spells.key, spells.noun, spells.path.name) == (
        "spells", "spell", "EUSECODE.FLX",
    )  # fmt: skip
    opened = spells.open()
    pictures = [opened.read(number)[0].picture for number in (8, 13, 81, 93)]
    assert pictures == [(746, 8), (397, 6), (288, 11), (396, 8)]

    # What isn't there is left out, or left unsaid.
    english = workspace / "game" / "ENGLISH"
    (english / "STATIC" / "U8SHAPES.FLX").unlink()
    spells = _types(flavor, config)[-1]
    assert spells.pictures == "" and spells.open().read(81)[0].picture is None
    usecode = english / "USECODE" / "EUSECODE.FLX"
    usecode.write_bytes(spell_usecode({10: (0x0F, {0: "sack"})}))
    with pytest.raises(TitanError, match="no names of spells"):
        _types(flavor, config)[-1].open()
    usecode.unlink()
    assert [info.key for info in _types(flavor, config)] == ["objects"]


def test_ultima_viis_spells(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """They're the scripts of the game that is played, so a mod can have its own."""
    _, config, base = _configured("u7bg", workspace, monkeypatch)
    spells = _types(base, config)[-1]
    assert (spells.key, spells.noun, spells.path.name) == ("spells", "spell", "USECODE")
    [curse] = spells.open().read(24)
    assert curse.picture == (33, 3)  # the fourth opening of the book, the first on it

    patch = workspace / "game" / "mods" / "mymod" / "patch"
    patch.mkdir(parents=True)
    (patch / "usecode").write_bytes(spell_scripts({18: "@Vas Kal@"}))
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7bg", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "bg", "mod": "mymod"},
    )  # fmt: skip
    modded = _types(flavor, config)[-1]
    assert modded.path == patch / "usecode"
    [douse], [blast] = modded.open().read(11), modded.open().read(18)
    assert (douse.note, douse.details.get("changed")) == ("spell of circle 1", None)
    assert blast.note == "spell of circle 2, 10 damage, changed by My Mod"
    assert blast.details["incantation"] == "Vas Kal"
    assert blast.details["changed"].startswith("My Mod has a script of its own")

    # What isn't there is left out, or left unsaid.
    static = workspace / "game" / "STATIC"
    (static / "GUMPS.VGA").unlink()
    (static / "WEAPONS.DAT").unlink()
    spells = _types(base, config)[-1]
    [blast] = spells.open().read(18)
    assert (spells.pictures, blast.picture) == ("", None)
    assert (blast.note, blast.details.get("range")) == ("spell of circle 2", None)
    (static / "USECODE").write_bytes(b"\1" * 5)
    with pytest.raises(InvalidDataError, match="no script of any spell"):
        _types(base, config)[-1].open()
    (static / "USECODE").unlink()
    assert [info.key for info in _types(base, config)] == ["objects", "ground"]


def test_ultima_ixs_spells(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, config, flavor = _configured("u9", workspace, monkeypatch)
    spells = _types(flavor, config)[-1]
    assert (spells.key, spells.noun, spells.path.name) == (
        "spells",
        "spell",
        "misctext.flx",
    )
    assert any("reagents" in note for note in spells.notes)
    [meteorite] = spells.open().read(13)
    assert meteorite.picture == (7010, 0)

    # Without the textures there are no pictures, and without the names no spells.
    static = workspace / "game" / "static"
    (static / "bitmap16.flx").unlink()
    spells = _types(flavor, config)[-1]
    assert (spells.pictures, spells.open().read(13)[0].picture) == ("", None)
    write_flx(static / "misctext.flx", {2: _u9_string("The gate is locked.")}, count=4)
    with pytest.raises(InvalidDataError, match="no names of spells"):
        _types(flavor, config)[-1].open()
    (static / "misctext.flx").unlink()
    assert [info.key for info in _types(flavor, config)] == ["objects"]


# -- the commands ----------------------------------------------------------------------------


def test_every_game_with_types_has_the_commands() -> None:
    root = typer.main.get_command(app)
    for game in _meta.GAMES:
        listed = game.id in GAMES or game.id == "akalabeth"
        assert _meta.has_placed(game.id, "types") == listed
        commands = root.commands[game.cli_group].commands
        path = _meta.placed_command(game.id, "types")
        assert (path is None) != ("typeset-export" in commands), game.id
        if path is None:
            continue
        assert path == (game.cli_group, "typeset-export")
        for name in ("list", "export"):
            params = {p.name: p for p in commands[f"typeset-{name}"].params}
            assert params["numbers"].opts == ["--types"]
            assert "save" not in params  # they're the same in every save
            info = _meta.command_meta(game.cli_group, f"typeset-{name}")
            assert info is not None and info.subject == "types"
            assert info.action == ("view" if name == "list" else name)


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_the_types(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)
    for info in _types(flavor, config):
        found = info.open()
        last = found.entries[-1].index
        path = _meta.placed_command(game_id, "types")
        command = [*path, info.args["placed_map"], *_options(game_id)]  # type: ignore[misc]
        result = _run(config_path, *command, "--types", f"{last}", "--format", "json")
        assert result.exit_code == 0, result.output
        [file] = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        rows = json.loads(Path(file).read_text(encoding="utf-8"))
        assert rows == json.loads(json.dumps(list(thing_rows(found, [last]))))
        assert rows[0]["kind"] == last
        assert f"of {info.title} -> " in result.output


def test_types_as_text(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _, _ = _configured("uw1", workspace, monkeypatch)
    result = _run(config, "uw1", "typeset-list")
    assert "objects  Objects and creatures; COMOBJ.DAT; OBJECTS.DAT" in result.output
    result = _run(config, "uw1", "typeset-list", "objects")
    assert "19 types" in result.output
    assert f"{SWORD}  sword: weapon, up to 9 damage\n" in result.output
    result = _run(config, "uw1", "typeset-list", "objects", "--types", f"{SWORD}")
    assert "slash 9" in result.output and "weight 2," in result.output
    result = _run(config, "uw1", "typeset-list", "objects", "--types", "400")
    assert result.exit_code == 2
