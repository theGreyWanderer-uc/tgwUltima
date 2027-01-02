"""What is in each game's saves, and its story flags: the lists (titan._meta.list_placed for
saves and flags) and the commands every game has for them."""

from __future__ import annotations

import csv
import json
import re
import struct
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest
import typer.main

from tests.engine_fixtures import ENGINE_GAMES, FIRST_TALK, engine_folder
from tests.md_fixtures import martian_library
from tests.test_archives import _library
from tests.test_palette_list import workspace as workspace
from tests.test_people import _configured
from tests.test_pictures import _u7_file, _u7_shape
from tests.test_placed import WALL, _options, _run, _u7_start
from tests.test_u7_npc_browser import npc_bytes
from tests.test_u8_cached_state import state_flex
from tests.test_u8_kernel_process import kernel_bytes, process_object
from tests.test_u8_native_runtime_state import avatar_bytes
from tests.test_u8_save_state import native_save
from tests.test_u9_npc import _record as _u9_npc
from tests.test_u9_texture import _build_entry
from titan import _meta, _results
from titan._placed_list import Uses, flag, quoted, titled
from titan.cli import app
from titan.errors import InvalidDataError
from titan.md import flag_notes as md_notes
from titan.placed import (
    PlacedSet,
    StoryStage,
    Thing,
    numbered,
    thing_rows,
    value_text,
)
from titan.se import flag_notes as se_notes
from titan.u6 import flag_notes as u6_notes
from titan.u6.actor import OFFSET_STATUS_FLAGS, OFFSET_TALK_FLAGS
from titan.u6.gamestate import OFFSET_GAMETIME, OFFSET_KARMA, OFFSET_WIND_DIR
from titan.u7 import flag_uses
from titan.u7.flag_uses import (
    FlagName,
    flag_towns,
    read_flag_names,
    read_flag_notes,
    read_story_stages,
)
from titan.u7.story_list import _in_a_mod
from titan.u8.flag_uses import find_flag_uses
from titan.u9.flx_writer import write_flx

SUBJECTS = ("saves", "flags")
GAMES = ("u6", "se", "md", "u7bg", "u7si", "u8", "u9")
"""Those whose saves titan reads."""


# -- the words -------------------------------------------------------------------------------


def test_a_flag_without_a_name_goes_by_who_uses_it() -> None:
    uses = Uses()
    for who, sets in (("Iolo", ""), ("Ann", "turns it on"), ("Bo", "turns it off")):
        uses.add(7, 1, who, sets, "" if sets else "checks it", when_told="job")
    uses.add(7, 1, "Ann", "turns it on", when_told="job", says="Again.")
    found = uses.of(7)
    # Who sets it comes first, and nobody twice for the same.
    assert [(use.name, use.does, use.note) for use in found] == [
        ("Ann", "turns it on", ""), ("Bo", "turns it off", ""), ("Iolo", "", "checks it"),
    ]  # fmt: skip
    assert flag(7, 1, found).name == "Set by Ann, Bo"
    assert flag(7, 1, found[2:]).name == "Checked by Iolo"
    assert flag(7, 1, found, "Met Iolo").name == "Met Iolo"
    lonely = flag(8, None)
    assert (lonely.name, lonely.value) == ("Flag 8", None)
    assert lonely.details == {"used": "by none of the game's scripts"}
    assert uses.of(9) == () and list(uses) == [7]


def test_names_and_speech_to_read() -> None:
    assert titled("ASKED_REYNA_ABOUT_MOTHER") == "Asked Reyna about Mother"
    assert titled("devonHeardLurker") == "Devon Heard Lurker"
    assert titled("WHEEL_1") == "Wheel 1" and titled("") == ""
    assert quoted('"Thou art\n*\nwell met, @Avatar."') == "Thou art well met, Avatar."
    assert quoted("word " * 40) == " ".join(["word"] * 20) + "..."
    assert [value_text(value) for value in (None, 0, 1, 3)] == ["", "off", "on", "3"]


def test_a_use_has_a_place_of_its_own() -> None:
    lever = Thing(3, "Lever", (1, 2, 0), role="use", does="turns it on", map="9")
    placed = numbered([(5, flag(5, 1, [lever]))])
    assert placed.entries[0].value == 1
    rows = list(thing_rows(placed, [5]))
    assert [(row["name"], row["x"], row.get("value")) for row in rows] == [
        ("Set by Lever", None, 1), ("Lever", 1, None),
    ]  # fmt: skip


# -- made-up installs ------------------------------------------------------------------------

EVAL, IOLO = 0xA7, 5
_WHO = b"\xd3\xeb\xa7"  # whoever is speaking


def _conversation() -> bytes:
    """Iolo's: he is met, tells his name, and asks about flag 5 of person 6."""
    return (
        b"\xff\5Iolo\xf1a bard.\xf2"
        + b"\xa4" + _WHO + b"\0\xa7"
        + b'"Well met."\xf7'
        + b"\xefname,iolo\xf6\"I am @Iolo.\"\xa4" + _WHO + b"\5\xa7\xb0\1\0\0\0"
        + b"\xefgyps\xf6\xa1\6\5\xab\xa7\xa5\6\xa7\5\xa7\xa2"
        + b"\xa6\x1a\xb2\xa8\1\xa7\xa1\x15\xb2\xa7\xa2\xee\xb6"
    )  # fmt: skip


def _tile_story(folder: Path, game_id: str) -> None:
    script = _conversation()
    if game_id != "u6":
        items = [*[None] * (IOLO - FIRST_TALK[game_id]), script]
        (folder / "TALK.LZC").write_bytes(martian_library(items))
    else:
        (folder / "CONVERSE.A").write_bytes(_library({0: script}, sized=False))
    path = folder / "SAVEGAME" / "OBJLIST"
    state = bytearray(path.read_bytes())
    if game_id == "md":
        flags = 0x18F1
        state[flags + 115] = 1 << 2
    elif game_id == "se":
        flags = 0x18F1
        state[flags + 1] = 1 << 2  # the generators
        state[0x12F1 + 6] = 1 << 7  # each has eight more there: 15 of person 6
    else:
        flags = OFFSET_TALK_FLAGS
        state[OFFSET_STATUS_FLAGS + IOLO] |= 0x80  # in the party
        struct.pack_into("<4BH", state, OFFSET_GAMETIME, 5, 14, 9, 7, 161)
        state[OFFSET_KARMA], state[OFFSET_WIND_DIR] = 80, 1
    state[flags + IOLO], state[flags + 6] = 1 << 5, 1 << 3
    path.write_bytes(state)


def _function(number: int, code: bytes, data: bytes = b"", calls: tuple = ()) -> bytes:
    body = struct.pack("<H", len(data)) + data + struct.pack("<3H", 0, 0, len(calls))
    body += struct.pack(f"<{len(calls)}H", *calls) + code
    return struct.pack("<HH", number, len(body)) + body


def _u7_usecode() -> bytes:
    """Iolo sets flag 5 when told "name" and calls a function that changes both flags; the wall
    checks the other one."""
    data = b"name\0Well met.\0"
    told = b"\x1c\5\0\x33\x13\x43\5\0"
    iolo = b"\x1d\0\0\x07\1\0" + struct.pack("<H", len(told)) + told
    iolo += b"\x42\5\0\x24\0\0\x25"
    helper = b"\x44\3\x43\6\0\x14\x43\5\0\x25"
    return (
        _function(WALL, b"\x42\6\0\x25")
        + _function(0x400, iolo, data, (0x900,))
        + _function(0x900, helper)
    )


LISTS = (
    b"# List of flags, by somebody\n0x5:MET_IOLO\n#0x6\tnot used\n",
    b"# List of flags, by somebody\n# In the notebook\n0x5:I met my friend Iolo.\n",
)


_NOTE = "<note><time> 2:8:5 </time><gflag> 5 </gflag><text>\n{}\n</text></note>"
NOTEBOOK = "".join(
    ["<notebook>", _NOTE.format("Bread &amp;\nbutter"), _NOTE.format(""), "</notebook>"]
)


def _u7_story(base: Path, save: Path, config: dict, config_path: Path) -> None:
    (base / "STATIC" / "USECODE").write_bytes(_u7_usecode())
    names = b"%%section framenames\n%%endsection\n"
    lists = {2: LISTS[0], 3: LISTS[1], 4: names, 7: names}
    _u7_file(base / "exult_bg.flx", {1: b"junk", **lists})
    paths = {"bg_flx": str(base / "exult_bg.flx"), "si_flx": str(base / "exult_bg.flx")}
    config["exult"] = {"paths": paths}
    with config_path.open("a", encoding="utf-8") as text:
        text.write("\n[exult.paths]\n")
        text.writelines(f"{key} = '{value}'\n" for key, value in paths.items())
    iolo = bytearray(npc_bytes("Iolo", flags=1 << 11))
    iolo[7] = 0
    people = struct.pack("<HH", 2, 0) + bytes(iolo) + npc_bytes("Ann")
    info = struct.pack("<4BH2B2HB", 30, 21, 10, 10, 2011, 45, 7, 3, 12, 1)
    save.write_bytes(
        _u7_start(
            **{
                "npc.dat": people,
                "flaginit": bytes([0, 0, 0, 0, 0, 1, 0, 0, 0, 1]),
                "gamewin.dat": struct.pack("<5H", 0, 0, 3, 7, 45),
                "saveinfo.dat": info.ljust(128, b"\0"),
                "identity": b"FORGE\n",
                "exult.ver": b"Exult version 1.12\nBuilt somewhere",
                "keyring.dat": struct.pack("<3H", 9, 4, 9),
                "notebook.xml": NOTEBOOK.encode(),
                "scrnshot.shp": _u7_shape(5, size=(6, 4)),
            }
        )
    )


def _u8_class(*events: tuple[int, bytes], rest: bytes = b"") -> bytes:
    """A class with a function for each of *events*, and more that others call."""
    table, code = [0] * 32, b""
    for event, function in events:
        table[event] = 128 + len(code)
        code += function
    return bytes(12) + struct.pack("<32I", *table) + code + rest


def _text(said: bytes) -> bytes:
    return b"\x0d" + struct.pack("<H", len(said)) + said + b"\0"


def _u8_usecode() -> bytes:
    """Devon, told of the Lurker, sets a flag; who steals from Bane sets one of two bits."""
    told = _text(b"I feared as much.") + b"\x0f\x08\x49\0" + b"\x0a\1\x4f\x0b\0\1"
    use = _text(b"The Lurker is free!") + b"\x26\x51" + struct.pack("<H", len(told))
    look = b"\x4e\x0b\0\1\x79"
    devon = _u8_class((0, look), (1, use + told + b"\x7a"), rest=b"\x4e\3\0\2\x7a")
    bane = _u8_class((19, b"\x0b\2\0\x4f\3\0\2\x50\x7a"))
    names = bytes(4) + b"DEVON".ljust(13, b"\0") + b"BANE".ljust(13, b"\0")
    return state_flex([b"", names, devon, bane])


def _u8_story(base: Path) -> None:
    (base / "USECODE").mkdir(exist_ok=True)
    (base / "USECODE" / "EUSECODE.FLX").write_bytes(_u8_usecode())
    ticks = 27000 * 25 + 450 * 7
    clock = process_object(
        0x0305, 0x230,
        struct.pack("<IHIIIiiiiBB", 2, 30, 33333, 77, 1234, -5, ticks, 25, -1, 8, 9),
    )  # fmt: skip
    path = base / "U8SAVE.001"
    from titan.u8.save import U8SaveArchive

    kept = U8SaveArchive.from_bytes(path.read_bytes())
    parts = [(name, kept.get_data(name) or b"") for name in kept.entries]
    flags = bytearray(1024)
    flags[0] = 2 << 3 | 1 << 7  # "baneWarned" and a bit nothing uses
    path.write_bytes(
        native_save(
            [
                *parts, ("FLAG.DAT", bytes(flags)), ("AVATAR.DAT", avatar_bytes()),
                ("KERNEL.DAT", kernel_bytes(clock)),
            ]
        )
    )  # fmt: skip


def _u9_story(base: Path) -> None:
    """The lever's triggers cleanse Britain's shrine and look at flag 300, which one that no
    object runs sets to 4."""

    def record(opcode: int, value: int) -> bytes:
        return struct.pack("<BBHH", opcode, 0, 0, value)

    end = b"\xff" + bytes(5)
    write_flx(
        base / "static" / "TRIGGERS.FLX",
        {
            2: record(0x0D, 2 | 1 << 9) + end,
            3: record(0x0E, 300 | 2 << 9 | 0x1000) + record(0x5B, 300 | 1 << 9) + end,
            5: record(0x0D, 300 | 4 << 9) + record(0x0E, 2) + end,
        },
        count=8,
    )
    (base / "static" / "ankh.pal").write_bytes(
        b"".join(bytes([n, 0, 0, 0]) for n in range(256))
    )
    flags = bytearray(1032)
    flags[8 + 2], flags[8 + 213] = 1, 7
    people = [_u9_npc("Avatar", pool_handle=1, region=9, pos=(1, 2, 3))]
    people += [_u9_npc() for _ in range(16)]
    shot = bytearray(_build_entry(4, 2, 0, 0, bytes(range(8))))
    shot[2:4], shot[6:8] = b"\x38\x13", b"\x65\x13"  # left over from something else
    data = bytearray(b"U9:008")
    for text in (b"", b"In the woods\0"):
        data += struct.pack("<i", len(text)) + text
    time = 150 * 60 * (6 * 60 + 25) + 77
    data += struct.pack("<3f4f3f3i", 1, 2, 3, 0, 0, 0, 1, 4, 5, 6, 9, time, 2)
    diary = b"Day 1: Hawkwind tells me\r\n all.\r\n\r\nDay 3: Rest.\r\n"
    processes = bytes(flags) + b"".join(people) + b"\xff" * 700
    for payload in (bytes(shot), processes, diary):
        data += struct.pack("<i", len(payload)) + payload
    (base / "u9game1.sav").write_bytes(bytes(data) + struct.pack("<i", -1))


SAVES = {
    "u6": "SAVEGAME", "md": "MARTIAN/SAVEGAME", "se": "SAVAGE/SAVEGAME",
    "u7bg": "exult00bg.sav",
    "u7si": "exult00si.sav", "u8": "ENGLISH/U8SAVE.001", "u9": "u9game1.sav",
}  # fmt: skip


def _game(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor, Path]:
    """An install of the game with a story and one save."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    base = workspace / "game"
    save = base / SAVES[game_id]
    if game_id in ENGINE_GAMES:
        _tile_story(engine_folder(base, game_id), game_id)
    elif game_id in ("u7bg", "u7si"):
        _u7_story(base, save, config, config_path)
    elif game_id == "u8":
        _u8_story(base / "ENGLISH")
    else:
        _u9_story(base)
    known = _meta.SaveInfo("1", save, "A save", save.stat().st_mtime)
    monkeypatch.setattr("titan._placed_list.flavor_saves", lambda f, c=None: [known])
    return config_path, config, flavor, save


def _sets(
    flavor: _meta.Flavor, config: dict, save: Path | None = None
) -> dict[str, PlacedSet]:
    where = str(save) if save else None
    return {
        info.key: info.open()
        for info in _meta.list_placed(flavor, config, "flags", where)
    }


# -- flags ---------------------------------------------------------------------------------------


def _said(thing: Thing) -> tuple:
    """A use in a line: who, what they do with the flag, and the rest."""
    return (thing.name, thing.does or thing.note, dict(thing.details))


IOLO_TALK = {
    40: ("Iolo: met", 0, [("Iolo", "turns it on", {})]),
    45: (
        "Iolo: flag 5", 1,
        [("Iolo", "turns it on", {"when_told": "name, iolo", "says": "I am Iolo."})],
    ),
    51: ("Person 6: flag 3", 1, []),
    53: (
        "Person 6: flag 5", 0,
        [
            ("Iolo", "turns it off", {"when_told": "gyps"}),
            ("Iolo", "checks it", {"when_told": "gyps"}),
        ],
    ),
}  # fmt: skip
U7_FLAGS = {
    5: (
        "Met Iolo", 1,
        [
            ("Iolo", "turns it on", {"when_told": "name", "says": "Well met.", "function": "0400"}),
            ("Function 0900", "turns it off", {"called_by": "Iolo"}),
            ("Iolo", "checks it", {"function": "0400"}),
        ],
    ),
    6: (
        "Set by Function 0900", 0,
        [
            ("Function 0900", "sets it to 3", {"called_by": "Iolo"}),
            ("wall", "checks it", {"function": f"{WALL:04X}"}),
        ],
    ),
    9: ("Flag 9", 1, []),
}  # fmt: skip
FLAGS: dict[str, dict[str, dict]] = {
    "u6": {
        # In the game this is Lord British's.
        "talk": {
            **IOLO_TALK,
            45: ("Iolo: the Orb of the Moons is explained", *IOLO_TALK[45][1:]),
        },
        "quest": {
            21: ("Knows Gargish", 0, [("Iolo", "checks it", {"when_told": "gyps"})]),
            26: ("On a sacred quest", 0, [("Iolo", "turns it on", {"when_told": "gyps"})]),
        },
    },
    "md": {"talk": {**IOLO_TALK, 922: ("Person 115: the power is on", 1, [])}},
    # Sixteen flags for each person, not eight.
    "se": {
        "talk": {
            18: ("Avatar: the generators are destroyed", 1, []),
            80: IOLO_TALK[40],
            85: IOLO_TALK[45],
            99: IOLO_TALK[51],
            101: IOLO_TALK[53],
            111: ("Person 6: stays and waits", 1, []),
        }
    },
    "u7bg": {"global": U7_FLAGS},
    # Of flag 9 titan's notes on Serpent Isle know more than its number.
    "u7si": {"global": {**U7_FLAGS, 9: ("Temporary Flag 3", 1, [])}},
    "u8": {
        "global": {
            3: (
                "Bane Warned", 2,
                [
                    ("Bane", "sets it to 2", {"event": "avatar stole something"}),
                    ("Devon", "checks it", {}),
                ],
            ),
            7: ("Started Questions", 1, []),
            11: (
                "Devon Heard Lurker", 0,
                [
                    (
                        "Devon", "turns it on",
                        {
                            "when_told": "The Lurker is free!", "says": "I feared as much.",
                            "event": "use",
                        },
                    ),
                    ("Devon", "checks it", {"event": "look"}),
                ],
            ),
        },
    },
    "u9": {
        "global": {
            2: (
                "Britain's shrine cleansed", 1,
                [
                    ("lever", "turns it on", {"trigger": 2, "map": "Britannia"}),
                    ("Trigger 5", "checks it", {}),
                ],
            ),
            213: ("Flag 213", 7, []),
            300: (
                "Set by Trigger 5", 0,
                [
                    ("Trigger 5", "sets it to 4", {}),
                    ("lever", "checks if it's below 2", {"trigger": 3, "map": "Britannia"}),
                    ("lever", "checks if it's above 9", {"trigger": 3, "map": "Britannia"}),
                ],
            ),
        },
    },
}  # fmt: skip


def _only_noted(flag: Thing) -> bool:
    """Is it only listed because titan has a note on it? (Ultima VI, Martian Dreams)"""
    return "about" in flag.details and not flag.contents and not flag.value


@pytest.mark.parametrize("game_id", GAMES)
def test_the_flags_of_a_save(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor, save = _game(game_id, workspace, monkeypatch)
    found = {
        key: {
            entry.index: (entry.name, entry.value, [*map(_said, thing.contents)])
            for entry in placed.entries
            for thing in placed.read(entry.index)
            if not _only_noted(thing)
        }
        for key, placed in _sets(flavor, config, save).items()
    }
    assert found == FLAGS[game_id]
    for info in _meta.list_placed(flavor, config, "flags", str(save)):
        assert info.args == {"placed_map": info.key, "numbers": "", "save": str(save)}
        assert info.noun == "flag" and info.notes == (f"Save {save.name}",)
        assert bool(info.writer) == _meta.get_game(game_id).writes_flags


@pytest.mark.parametrize("game_id, face", [("u6", 4), ("md", 5), ("se", 4)])
def test_whose_flag_it_is(
    game_id: str, face: int, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where each person has flags of their own; the first portrait is not of number 0 in U6."""
    _, config, flavor, save = _game(game_id, workspace, monkeypatch)
    [info, *_] = _meta.list_placed(flavor, config, "flags", str(save))
    placed = info.open()
    each = 16 if game_id == "se" else 8
    whose = {n: placed.read(n)[0] for n in (5 * each, 6 * each + 5)}
    assert info.key == "talk" and info.portraits == "portraits"
    assert [flag.details["person"] for flag in whose.values()] == ["Iolo", "Person 6"]
    assert [flag.portrait for flag in whose.values()] == [(face, 0), None]


def test_what_a_machine_does_with_a_flag(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Some of Martian Dreams' flags aren't only about what people say."""
    _, config, flavor, save = _game("md", workspace, monkeypatch)
    talk = _sets(flavor, config, save)["talk"]
    [power], [plain] = talk.read(115 * 8 + 2), talk.read(IOLO * 8)
    assert "lamps" in str(power.details["about"])
    assert "about" not in plain.details


@pytest.mark.parametrize("started", [False, True])
def test_a_flag_that_only_the_program_uses(
    started: bool, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One that no conversation tells of is there to be switched too, while it's off."""
    _, config, flavor, save = _game("md", workspace, monkeypatch)
    talk = _sets(flavor, config, save if started else None)["talk"]
    [lens], [debug] = talk.read(46 * 8 + 7), talk.read(1 * 8 + 6)
    assert (lens.name, lens.value) == ("Person 46: the lens is in its holder", 0)
    assert _only_noted(lens) and _only_noted(debug)
    assert debug.name == "Avatar: the debug keys work"


@pytest.mark.parametrize("notes", [u6_notes, md_notes, se_notes])
def test_the_notes_on_peoples_flags(notes: ModuleType) -> None:
    """What a note calls another flag is what that one is called."""
    waits = {(person, 15) for person in range(256)} if notes is se_notes else set()
    assert notes.KNOWN_FLAGS.keys() - waits <= notes.ABOUT_FLAGS.keys()
    for (person, bit), about in notes.ABOUT_FLAGS.items():
        assert 0 < person < 256 and 0 <= bit < 8 and about.endswith(".")
        assert set(re.findall('"(.+?)"', about)) <= {*notes.KNOWN_FLAGS.values()}


def test_the_notes_on_the_flags_of_ultima_vi(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The program looks at two of Lord British's, whoever has that number here, and at the
    game's own."""
    _, config, flavor, save = _game("u6", workspace, monkeypatch)
    sets = _sets(flavor, config, save)
    talk = {number: sets["talk"].read(number)[0] for number in (40, 45, 47, 1616)}
    assert {number: flag.name for number, flag in talk.items()} == {
        40: "Iolo: met", 45: "Iolo: the Orb of the Moons is explained",
        47: "Iolo: the castle key is given", 1616: "Person 202: met",
    }  # fmt: skip
    assert "about" not in talk[40].details
    assert str(talk[1616].details["about"]).startswith("Does nothing")
    for number, word in ((21, "vocabulary"), (26, "Codex")):
        [flag] = sets["quest"].read(number)
        assert word in str(flag.details["about"])


@pytest.mark.parametrize("game_id", GAMES)
def test_the_flags_of_a_new_game(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same ones without those only the save has, and all off, if titan can tell."""
    _, config, flavor, _ = _game(game_id, workspace, monkeypatch)
    if game_id in ("u7bg", "u7si"):  # what a game starts with is among its people
        with pytest.raises(InvalidDataError, match="no flags in it"):
            _sets(flavor, config)
        start = workspace / "game" / "STATIC" / "INITGAME.DAT"
        people = struct.pack("<HH", 1, 0) + npc_bytes("Iolo")
        start.write_bytes(_u7_start(**{"npc.dat": people, "flaginit": bytes(10)}))
    sets = _sets(flavor, config)
    for key, known in FLAGS[game_id].items():
        used = {number for number, (_, _, uses) in known.items() if uses}
        noted = {
            e.index for e in sets[key].entries if _only_noted(*sets[key].read(e.index))
        }
        assert {entry.index for entry in sets[key].entries} - noted == used
        assert bool(noted) == (key == "talk")
        value = None if game_id == "u9" else 0
        assert {entry.value for entry in sets[key].entries} == {value}


def test_a_place_that_sets_a_flag_can_be_found(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor, _ = _game("u9", workspace, monkeypatch)
    [cleansed] = _sets(flavor, config)["global"].read(2)
    lever, unseen = cleansed.contents
    assert (lever.place, lever.map, lever.kind) == ((4107, 21, 31), "region:9", 3)
    assert (unseen.place, unseen.map) == (None, "")


def test_exults_names_for_flags(tmp_path: Path) -> None:
    bundle, own = tmp_path / "exult_bg.flx", tmp_path / "autonotes.txt"
    _u7_file(bundle, {0: LISTS[0], 1: LISTS[1]})
    own.write_bytes(b"5:I met him.\n:7:Another.\nnonsense\n")
    met = FlagName("MET_IOLO", "I met my friend Iolo.")
    assert read_flag_names(bundle) == {5: met}
    assert read_flag_names(bundle, own) == {
        5: FlagName("MET_IOLO", "I met him."), 7: FlagName("", "Another."),
    }  # fmt: skip
    assert read_flag_names(None, tmp_path / "gone.flx") == {}


@pytest.mark.parametrize(("game", "room"), [("bg", 837), ("si", 793)])
def test_titans_notes_on_the_flags(game: str, room: int) -> None:
    path = Path(flag_uses.__file__).with_name("flag_notes") / f"{game}_flags.json"
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert (stored["format"], stored["version"]) == ("titan-u7-flag-notes", 1)
    assert stored["game"] == f"u7-{game}"
    numbers = [row["flag"] for row in stored["flags"]]
    # As many as a new game's FLAGINIT has room for, in order.
    assert numbers == sorted(set(numbers)) and 0 <= numbers[0] and numbers[-1] < room
    names = [row["name"] for row in stored["flags"] if "name" in row]
    assert len(set(names)) == len(names)
    assert all(re.fullmatch(r"[A-Z][A-Z0-9_]+", name) for name in names)
    # Each town has some, and is there once.
    assert {row["town"] for row in stored["flags"]} == set(stored["towns"])
    assert flag_towns(game) == tuple(dict.fromkeys(stored["towns"]))
    for row in stored["flags"]:
        assert set(row) <= {"flag", "town", "name", "note", "unsure"}, row
        assert row["town"] in stored["towns"], row
        assert row["note"].strip() == row["note"] != "", row
        assert row.get("unsure", True) is True, row
        # In plain words: which functions use a flag is listed with it anyway.
        assert not re.search(r"(?i)\b0[0-9A-F]{3}\b|function|usecode", row["note"]), row


def test_the_notes_go_with_the_names() -> None:
    met = FlagName("FINN_3", "He asked me.")
    notes = read_flag_notes("bg", {44: met, 2000: met})
    assert notes[2000] == met  # nothing known of it
    assert (notes[44].symbol, notes[44].note) == ("FINN_3", "He asked me.")
    assert notes[44].name == "FINNIGAN_ASKED_DEEP_FOREST_LATITUDE" and notes[44].about
    # Serpent Isle's flags have notes of their own, and another game's none.
    simon = read_flag_notes("si", {68: met})[68]
    assert (simon.symbol, simon.town) == ("FINN_3", "Monitor")
    assert simon.name == "SIMON_UNMASKED_AS_GOBLIN" and simon.about != notes[68].about
    assert read_flag_notes("u8", {68: met}) == {68: met} and flag_towns("u8") == ()
    # A note that says more than the scripts show begins so.
    notes = read_flag_notes("si", {})
    unsure = [n for n, known in notes.items() if known.about.startswith("Probably: ")]
    assert 0 < len(unsure) < len(notes) / 10


@pytest.mark.parametrize("game", ["bg", "si"])
def test_what_a_flag_does_in_the_story(
    game: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Titan's notes are shown of either game's flags, not of a game made with Exult."""
    _, config, flavor, save = _game(f"u7{game}", workspace, monkeypatch)
    (thing,) = _sets(flavor, config, save)["global"].read(5)
    known = read_flag_notes(game, {})[5]
    assert list(thing.details)[-1] == "about"
    assert thing.details["about"] == known.about
    own = replace(flavor, kind="exult-game")
    (thing,) = _sets(own, config, save)["global"].read(5)
    assert "about" not in thing.details and "symbol" not in thing.details


@pytest.mark.parametrize("game", ["bg", "si"])
def test_the_stages_of_the_story(game: str) -> None:
    notes = Path(flag_uses.__file__).with_name("flag_notes")
    path = notes / f"{game}_stages.json"
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert (stored["format"], stored["version"]) == ("titan-u7-story-stages", 1)
    assert stored["game"] == f"u7-{game}"
    rows, stages, noted = (
        stored["stages"],
        read_story_stages(game),
        read_flag_notes(game, {}),
    )
    assert [row["title"] for row in rows] == [stage.title for stage in stages]
    assert len({stage.title for stage in stages}) == len(stages)
    before = StoryStage("", "", {}, {})
    for row, stage in zip(rows, stages):
        assert set(row) <= {
            "title", "about", "on", "off", "left_off", "missing", "playable", "optional",
        }, row  # fmt: skip
        assert row["on"] and len(set(row["on"])) == len(row["on"]), row
        # Each flag comes once, is one titan has a note on, and is left off for a reason.
        assert not before.flags.keys() & {*row["on"], *row.get("off", ())}, row
        assert stage.flags.keys() | stage.left_off.keys() <= noted.keys(), row
        assert not stage.flags.keys() & stage.left_off.keys(), row
        for said in (stage.about, *stage.left_off.values(), *stage.missing):
            assert said.strip() == said and said.endswith("."), row
        # It has what those before it have, and one can't go on from a later one either.
        assert before.flags.items() <= stage.flags.items(), row
        assert stage.missing[: len(before.missing)] == before.missing, row
        assert before.playable or not stage.playable, row
        if not stage.optional:
            before = stage


def test_the_stages_of_the_black_gate() -> None:
    """Joining the Fellowship is up to the player: nothing after it takes it for granted."""
    stages = read_story_stages("bg")
    by_title = {stage.title: stage for stage in stages}
    member, last = by_title["A member of the Fellowship"], stages[-1]
    assert member.optional and member.flags[6] and 144 in member.left_off
    assert 6 not in last.flags and 144 not in last.left_off
    # What is only on for a while ends off, and what was left off is on once it has to be.
    assert last.flags[408] is False and last.flags[481] and 221 in last.left_off
    assert "can't be finished" in last.missing[-2] and not last.playable


def test_the_stages_of_serpent_isle() -> None:
    """One can play on up to Captain Hawk's fine: whoever hands over something needed still does."""
    stages = read_story_stages("si")
    knight, cantra, traitors, invited, trial, fine, crossing = stages[:7]
    assert [stage.playable for stage in stages] == [True] * 6 + [False] * 14
    # The storm is a scene of its own, and no flag stands in for it.
    assert {6, 126} <= knight.left_off.keys() <= fine.left_off.keys()
    # The key to Iolo's cell is Marsten's to give, and Brendann's once he is found out.
    assert {91, 120, 205} <= cantra.left_off.keys() and traitors.flags[56]
    assert "Brendann" not in cantra.left_off[205]
    assert "Brendann" in traitors.left_off[205] and "Brendann" in traitors.left_off[120]
    # Lady Yelinda's necklace comes with the trial. Without it the Hound needs Iolo's lute.
    assert invited.flags[348] and 437 in invited.left_off
    assert trial.flags[437] and trial.flags[368] and trial.flags[370]
    assert trial.flags[369] is trial.flags[371] is False
    assert {395, 396, 400} <= trial.left_off.keys() and "lute" in trial.missing[-1]
    # Hawk is still in jail, and Selina has the key to the gold.
    assert {465, 485} <= fine.left_off.keys()
    # From the ship on, all is as in the story: nothing is held back for playing on.
    assert crossing.flags[460] and crossing.flags[459] is False
    assert "can't be finished" in crossing.missing[-1] and not crossing.left_off
    assert (
        stages[-1].flags[4] and stages[-1].flags[97] and stages[-1].flags[618] is False
    )
    assert read_story_stages("u8") == ()


def test_whose_story_has_stages(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The games' own, but not that of a game made with Exult."""
    _, config, flavor, save = _game("u7bg", workspace, monkeypatch)
    assert _sets(flavor, config, save)["global"].stages == read_story_stages("bg")
    own = replace(flavor, kind="exult-game")
    assert _sets(own, config, save)["global"].stages == ()


def test_a_mods_flags(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exult's names are only for those the mod uses as the game does."""
    _, config, base, save = _game("u7bg", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    patch.mkdir(parents=True)
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    monkeypatch.setattr("titan.u7.placed_list.list_mods", lambda game_id, config: [mod])
    flavor = _meta.Flavor(
        "u7bg", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "bg", "mod": "mymod"},
    )  # fmt: skip

    def names() -> dict[int, str]:
        entries = _sets(flavor, config, save)["global"].entries
        return {entry.index: entry.name for entry in entries}

    def towns() -> tuple[tuple[str, ...], dict[int, object]]:
        flags = _sets(flavor, config, save)["global"]
        numbers = [entry.index for entry in flags.entries]
        return flags.towns, {
            n: thing.details.get("town") for n in numbers for thing in flags.read(n)
        }

    in_game = _sets(base, config, save)["global"].towns
    assert in_game == flag_towns("bg")
    (patch / "usecode").write_bytes(_function(0x901, b"\x13\x43\x07\0\x25"))
    assert names() == {
        5: "Met Iolo", 6: "Set by Function 0900", 7: "Set by Function 0901", 9: "Flag 9",
    }  # fmt: skip
    # It tells another story: its own flags are first, then what is left of the game's.
    left = "From The Black Gate"
    assert towns() == (
        ("My Mod", left), {7: "My Mod", 9: "My Mod", 5: left, 6: left},
    )  # fmt: skip
    assert list(towns()[1]) == [7, 9, 5, 6]
    # What the game calls a flag is no name for what such a mod does with it.
    own_use = _function(0x902, b"\x42\5\0\x25")
    (patch / "usecode").write_bytes(own_use)
    assert names()[5] == "Checked by Function 0902" and towns()[1][5] == "My Mod"
    (patch / "usecode").write_bytes(_function(0x901, b"\x13\x43\x07\0\x25") + own_use)
    stages = [
        StoryStage("Met", "", {5: True}, {}),
        StoryStage("More", "", {5: True, 6: False}, {}),
    ]
    monkeypatch.setattr(
        "titan.u7.story_list.read_story_stages", lambda game: tuple(stages)
    )
    assert _sets(flavor, config, save)["global"].stages == tuple(stages)
    # With the game's story, the game's flags stay where they are.
    assert names()[5] == "Met Iolo"
    listed, of = towns()
    assert listed == ("My Mod", *in_game)
    assert (list(of)[0], of[7], of[5] in in_game) == (7, "My Mod", True)
    # Now it's somebody else's.
    others = _function(0x400, b"\x25") + _function(0x900, b"\x13\x43\7\0\x25")
    (patch / "usecode").write_bytes(others + _function(0x902, b"\x42\5\0\x25"))
    assert names()[5] == "Checked by Function 0902"
    assert _sets(flavor, config, save)["global"].stages == ()
    (thing,) = _sets(flavor, config, save)["global"].read(5)
    assert "about" not in thing.details
    (patch / "autonotes.txt").write_text("0x5:FOUND_KEY\n", encoding="utf-8")
    assert names()[5] == "Found Key"


def test_a_stage_in_a_mod() -> None:
    """A fix may do without a flag or two. A mod with another story gets no stage."""
    flags = {number: number != 3 for number in range(20)}
    stage = StoryStage("Met", "", flags, {30: "She still has it.", 31: "So does he."})
    there = {*flags, 30}
    assert _in_a_mod(stage, there, there) == replace(
        stage, left_off={30: "She still has it."}
    )
    without = _in_a_mod(stage, there - {3}, there - {3})
    assert without is not None and without.flags == dict.fromkeys(
        flags.keys() - {3}, True
    )
    assert _in_a_mod(stage, there - {3, 4}, there - {3, 4}) is None
    assert _in_a_mod(stage, there, there - {3}) is None


def test_scripts_with_flags_titan_has_no_names_for(tmp_path: Path) -> None:
    from titan.u8.flag_uses import flag_names

    path = tmp_path / "FUSECODE.FLX"
    path.write_bytes(_u8_usecode())
    uses = find_flag_uses(path)
    assert flag_names(uses)[11] == "devonHeardLurker"
    other = _u8_class((1, b"\x4e\x04\0\1\x4e\x0b\0\1\x7a"))
    path.write_bytes(state_flex([b"", bytes(4) + b"DEVON".ljust(13, b"\0"), other]))
    assert flag_names(find_flag_uses(path)) == {}


# -- saves ---------------------------------------------------------------------------------------

U7_GAME = {
    "map": "Main world", "game_time": "day 3, 07:45", "saved": "2011-10-10 21:30",
    "times_saved": 12, "expansion": "Forge of Virtue", "exult": "1.12",
}  # fmt: skip
U7_PARTS = (
    U7_GAME, "day 3, 07:45", (256, 256, 3), "0",
    ["Iolo", ("Notebook", ["Bread & butter"]), ("Key ring", ["Key 4", "Key 9"])],
)  # fmt: skip
CONTENTS: dict[str, tuple] = {
    # game: (details, note, place, map, what comes after)
    "u6": (
        {
            "map": "Surface", "game_time": "July 9, year 161, 14:05", "karma": 80,
            "avatar": "male", "wind": "NE",
        },
        "July 9, year 161, 14:05", (10, 20, 0), "surface", ["Iolo"],
    ),
    "md": (
        {"map": "Surface", "game_time": "1895-01-06, 08:00", "avatar": "male", "power_on": True},
        "1895-01-06, 08:00", (0, 0, 0), "surface", ["Avatar", "Spector", "Nellie Bly"],
    ),
    "se": (
        {"map": "Surface", "game_time": "month 1, day 1, 08:30"},
        "month 1, day 1, 08:30", (0, 0, 0), "surface", ["Avatar", "Triolo"],
    ),
    "u7bg": U7_PARTS,
    "u7si": U7_PARTS,
    "u8": (
        {"game_time": "25:07 hours since the start", "hunger": 9},
        "25:07 hours since the start", None, "", ["Av\N{LATIN SMALL LETTER E WITH ACUTE}"],
    ),
    "u9": (
        {"map": "Britannia", "game_time": "day 3, 06:25"}, "day 3, 06:25",
        (1, 2, 3), "region:9",
        ["Avatar", ("Diary", ["Hawkwind tells me all.", "Rest."])],
    ),
}  # fmt: skip


@pytest.mark.parametrize("game_id", GAMES)
def test_what_is_in_a_save(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor, save = _game(game_id, workspace, monkeypatch)
    [info] = _meta.list_placed(flavor, config, "saves")
    assert (info.key, info.title, info.path) == ("1", "A save", save)
    assert info.args == {"placed_map": "1", "numbers": ""} and info.noun == "part"
    assert info.notes[0] == save.name
    placed = info.open()
    [game] = placed.read(0)
    details, note, place, on_map, more = CONTENTS[game_id]
    if game_id == "u8":
        details["hunger"] = game.details["hunger"]
        more = [placed.entry(1).name]
    assert (game.name, game.role, dict(game.details)) == ("The game", "game", details)
    assert (game.note, game.place, game.map) == (note, place, on_map)
    parts = [placed.read(entry.index)[0] for entry in placed.entries[1:]]
    said = [
        (part.name, [text.name for text in part.contents]) if part.role == "text" else part.name
        for part in parts
    ]  # fmt: skip
    assert said == more
    assert {part.role for part in parts} <= {"person", "text"}


def test_the_picture_in_a_save(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, size in (("u7bg", (6, 4)), ("u9", (4, 2)), ("u6", None)):
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor, _ = _game(game_id, folder, monkeypatch)
        screen = _meta.list_placed(flavor, config, "saves")[0].open().screen
        if size is None:
            assert screen is None
            continue
        assert screen is not None and len(screen) == 1
        [frame] = screen.frames(0)
        assert frame.image.size == size
        if game_id == "u9":
            assert frame.image.convert("RGB").getpixel((3, 0)) == (3, 0, 0)


def test_when_notes_were_written(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for game_id, number, when, facts in (
        ("u7bg", 2, "day 2, 08:05", {"flag": 5}), ("u9", 2, "Day 1", {}),
    ):  # fmt: skip
        folder = workspace / game_id
        folder.mkdir()
        _, config, flavor, _ = _game(game_id, folder, monkeypatch)
        [notes] = _meta.list_placed(flavor, config, "saves")[0].open().read(number)
        first = notes.contents[0]
        assert (first.role, first.when, dict(first.details)) == ("text", when, facts)


def test_a_save_from_elsewhere(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor, save = _game("u9", workspace, monkeypatch)
    elsewhere = workspace / "kept.sav"
    elsewhere.write_bytes(save.read_bytes())
    [info] = _meta.list_placed(flavor, config, "saves", str(elsewhere))
    assert (info.key, info.title) == (str(elsewhere), "kept.sav")
    assert info.open().entry(0).note == "day 3, 06:25"
    # One that's gone doesn't stop the list, only its own contents.
    save.write_bytes(b"short")
    [damaged] = _meta.list_placed(flavor, config, "saves")
    with pytest.raises(InvalidDataError):
        damaged.open()


# -- the commands --------------------------------------------------------------------------------

COMMANDS = {"saves": ("saveset", "--parts"), "flags": ("flagset", "--flags")}


def test_every_game_with_saves_has_the_commands() -> None:
    assert {g.id for g in _meta.GAMES if _meta.has_placed(g.id, "flags")} == set(GAMES)
    assert {g.id for g in _meta.GAMES if g.saves} == {"akalabeth", *GAMES}
    assert _meta.has_placed("akalabeth", "saves")  # without any flags
    root = typer.main.get_command(app)
    for subject, (start, option) in COMMANDS.items():
        for game in _meta.GAMES:
            commands = root.commands[game.cli_group].commands
            path = _meta.placed_command(game.id, subject)
            assert (path is None) != (f"{start}-export" in commands), game.id
            if path is None:
                continue
            assert path == (game.cli_group, f"{start}-export")
            for name in ("list", "export"):
                params = {p.name: p for p in commands[f"{start}-{name}"].params}
                more = {"output"} if name == "export" else set()
                more |= {"game", "mod"} if game.game_option else set()
                more |= {"save"} if subject == "flags" else set()
                assert set(params) - {"help"} == {
                    "placed_map", "numbers", "output_format",
                } | more, (game.id, subject)  # fmt: skip
                assert params["numbers"].opts == [option]
                info = _meta.command_meta(game.cli_group, f"{start}-{name}")
                assert info is not None and info.subject == subject
                assert info.action == ("view" if name == "list" else name)
                kinds = (
                    {"save": "save"} if subject == "flags" else {"placed_map": "save"}
                )
                assert kinds.items() <= info.params.items()


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_it(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, lines' numbers in ``numbers``."""
    config_path, config, flavor, save = _game(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)
    infos = _meta.list_placed(flavor, config, "saves")
    infos += _meta.list_placed(flavor, config, "flags", str(save))
    for info in infos:
        found = info.open()
        line = found.entries[-1]
        path = _meta.placed_command(game_id, info.subject)
        command = [*path, info.args["placed_map"], *_options(game_id)]  # type: ignore[misc]
        if info.args.get("save"):
            command += ["--save", info.args["save"]]
        option = [COMMANDS[info.subject][1], f"{line.index}"]
        result = _run(config_path, *command, *option, "--format", "json")
        assert result.exit_code == 0, result.output
        said = json.loads(results.read_text(encoding="utf-8"))
        [file] = map(Path, said["outputs"])
        name = save.name if info.subject == "saves" else info.key
        assert file.name == f"{name}.json"
        rows = json.loads(file.read_text(encoding="utf-8"))
        assert rows == json.loads(json.dumps(list(thing_rows(found, [line.index]))))


def test_saves_and_flags_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor, save = _game("u7bg", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)

    def shown(*argv: str, code: int = 0) -> str:
        result = _run(config, "u7", *argv, "--game", "bg")
        assert result.exit_code == code, result.output
        return result.output

    assert f"A save; {save.name}; 20" in shown("saveset-list")
    for name in ("a save", save.name.upper(), str(save)):
        text = shown("saveset-list", name)
        assert "4 parts" in text and "  expansion: Forge of Virtue" in text
        assert "0  The game: day 3, 07:45 (Main world, 256, 256, 3)" in text
    assert "in Key ring: Key 4" in shown("saveset-list", "A save", "--parts", "3")
    assert "no save called" in shown("saveset-list", "nothing", code=2)

    flags = ("flagset-list", "global", "--save", str(save))
    text = shown(*flags)
    assert "3 flags, 2 on" in text and "      5  on     Met Iolo" in text
    text = shown(*flags, "--flags", "5")
    assert "5  on  Met Iolo" in text and "notebook I met my friend Iolo." in text
    assert "Iolo: turns it on; when told name; says Well met.; function 0400" in text
    lines = json.loads(shown(*flags, "--format", "json"))["lines"]
    assert lines[1] == {
        "index": 6, "name": "Set by Function 0900", "count": 2, "note": "", "place": None,
        "part_of": None, "value": 0, "map": "",
    }  # fmt: skip

    out = workspace / "flags.csv"
    shown("flagset-export", *flags[1:], "-o", str(out))
    with out.open(encoding="utf-8", newline="") as table:
        rows = list(csv.DictReader(table))
    assert [(row["name"], row["value"]) for row in rows if not row["in_row"]] == [
        ("Met Iolo", "1"), ("Set by Function 0900", "0"), ("Flag 9", "1"),
    ]  # fmt: skip

    monkeypatch.setattr("titan._placed_list.flavor_saves", lambda f, c=None: [])
    assert "no saves titan can find" in shown("saveset-list")
    assert json.loads(shown("saveset-list", "--format", "json")) == []


def test_flags_with_places_as_text(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor, _ = _game("u9", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_placed.flavor_for", lambda game, mod: flavor)
    result = _run(config, "u9", "flagset-list", "global", "--flags", "2")
    assert "2  -  Britain's shrine cleansed" in result.output
    assert (
        "lever: turns it on; trigger 2; map Britannia; at 4107, 21, 31" in result.output
    )
    result = _run(config, "u9", "flagset-list", "global")
    assert "2 flags\n" in result.output and "      2  -      Britain's" in result.output


@pytest.mark.parametrize(
    ("game_id", "gone", "left"),
    [
        ("u6", "CONVERSE.A", ["saves"]),
        ("md", "MARTIAN/TALK.LZC", ["saves"]),
        ("se", "SAVAGE/TALK.LZC", ["saves"]),
        ("u7bg", "STATIC/USECODE", ["saves"]),
        ("u8", "ENGLISH/USECODE/EUSECODE.FLX", ["saves"]),
        ("u9", "static/TRIGGERS.FLX", ["saves"]),
    ],
)
def test_what_is_listed_without_the_scripts(
    game_id: str, gone: str, left: list[str], workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _, config, flavor, _ = _game(game_id, workspace, monkeypatch)
    (workspace / "game" / gone).unlink()
    found = [i.subject for s in SUBJECTS for i in _meta.list_placed(flavor, config, s)]
    assert found == left


def test_damaged_scripts(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, config, flavor, _ = _game("u8", workspace, monkeypatch)
    path = workspace / "game" / "ENGLISH" / "USECODE" / "EUSECODE.FLX"
    names = bytes(4) + b"DEVON".ljust(13, b"\0")
    for code in (b"\x0d\xff\xff", b"\x99", b"\x4e\0"):
        path.write_bytes(state_flex([b"", names, _u8_class((0, code))]))
        with pytest.raises(InvalidDataError, match="DEVON"):
            _sets(flavor, config)
    path.write_bytes(state_flex([b""]))
    with pytest.raises(InvalidDataError, match="usecode"):
        _sets(flavor, config)
