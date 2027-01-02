"""What the programs of Ultima VI and Martian Dreams make of their files, where the files
themselves don't say: the numbers here are those of the games, not of titan's own constants."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Callable

import pytest

from tests.engine_fixtures import ENGINE_GAMES, FIRST_TALK, engine_folder
from tests.md_fixtures import martian_library
from tests.test_archives import _library
from tests.test_palette_list import workspace as workspace
from tests.test_people import _configured
from tests.test_u6_flag_edit import _save
from titan import _meta
from titan.md.placed_list import hatches
from titan.md.references import MARTIAN_ACTIVITIES
from titan.se.references import SAVAGE_ACTIVITIES
from titan.u6.flag_edit import flag_writer, switch_game_flag
from titan.u6.gamestate import REQUIRED_SIZE, U6GameState
from titan.u6.look import U6ObjectNames
from titan.u6.object import U6Object
from titan.u6.picture_list import avatar_and_strangers, speaker_names
from titan.u6.placed_list import block_things
from titan.u6.schedule import ACTIVITY_NAMES

GARGISH, FACE = 0x1C4F, 0x1C72
APPEARANCE = 0x400
WISP, GUARD, GARGOYLE, DOG = 0x175, 0x17E, 0x16B, 0x16D


# -- the state of a game ---------------------------------------------------------------------


@pytest.mark.parametrize("on", [True, False])
def test_where_a_save_has_that_gargish_is_known(on: bool, tmp_path: Path) -> None:
    """In the two bytes after the powder keg's; a counter for finding ways is at 0x1C5F."""
    save = _save(tmp_path / "SAVEGAME")
    before = (bytes(range(1, 251)) * 30)[: REQUIRED_SIZE + 40]
    (save / "OBJLIST").write_bytes(before)
    copy = flag_writer(save, switch_game_flag).write({0x15: on}, "")
    after = (copy / "OBJLIST").read_bytes()
    assert after == before[:GARGISH] + bytes([on, 0]) + before[GARGISH + 2 :]


def test_what_the_state_says_of_gargish() -> None:
    state = bytearray(FACE + 1)
    for at, knows in ((0x1C5F, False), (GARGISH, True)):
        state[at] = 1
        assert U6GameState.parse(bytes(state)).player.knows_gargish == knows


# -- faces -----------------------------------------------------------------------------------


def test_who_has_a_portrait_of_another_number() -> None:
    objlist = bytearray(FACE + 1)
    for person, kind in {
        223: WISP,
        224: WISP,
        230: GUARD,
        240: GARGOYLE,
        250: DOG,
    }.items():
        struct.pack_into("<H", objlist, APPEARANCE + 2 * person, kind)
    faces = avatar_and_strangers(bytes(objlist))
    assert faces[1] is None  # nobody has chosen one yet
    assert (faces[201], faces[202]) == (191, 192)  # whose conversations those are
    # Shrines have none, nor has one who only looks like a wisp.
    assert [faces[person] for person in (192, 193, 200, 223)] == [None] * 4
    assert [faces[person] for person in (224, 230, 240, 250)] == [191, 192, 193, None]
    assert not faces.keys() & {0, 2, 130, 191}  # theirs are by their number
    for chosen, portrait in ((1, 194), (12, 205)):
        objlist[FACE] = chosen
        assert avatar_and_strangers(bytes(objlist))[1] == portrait
    assert avatar_and_strangers(bytes(objlist[:FACE]))[1] is None  # it ends before


def test_the_avatars_face(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """In the lists of people and of flags, once a save has one."""
    _, config, flavor = _configured("u6", workspace, monkeypatch)
    base = workspace / "game"
    talk = {0: b"\xff\1Avatar\xf1\xf2", 1: b"\xff\5Iolo\xf1\xf2"}
    (base / "CONVERSE.A").write_bytes(_library(talk, sized=False))
    face = b"\5" * 3584
    for name, there in (
        ("A", {0: face, 97: face}),
        ("B", {95: face}),
        ("Z", {2: face}),
    ):
        (base / f"PORTRAIT.{name}").write_bytes(_library(there, sized=False))
    save = base / "SAVEGAME"
    state = bytearray((save / "OBJLIST").read_bytes())
    state += bytes(FACE + 1 - len(state))
    struct.pack_into("<H", state, APPEARANCE + 2, 1)
    state[0xE00 + 1] = 30  # health
    state[0x17F1 + 1] = 1 << 4
    for chosen, portrait in ((0, None), (3, (196, 0))):
        state[FACE] = chosen
        (save / "OBJLIST").write_bytes(state)
        for subject, key, number in (("npcs", "people", 1), ("flags", "talk", 12)):
            sets = _meta.list_placed(flavor, config, subject, str(save))
            [info] = [info for info in sets if info.key == key]
            [found] = info.open().read(number)
            assert found.portrait == portrait, (subject, chosen)


def test_a_name_with_a_stop(tmp_path: Path) -> None:
    """A stop would end the name, so the files have a mark for it, and for a space."""
    people = {0: b"\xff\5Dr__Cat\xf1", 1: b"\xff\6Lord_British\xf1"}
    path = tmp_path / "CONVERSE.A"
    path.write_bytes(_library(people, sized=False))
    assert speaker_names([path])[6] == "Lord British"
    people[0] = b"\xff\5Dr_ Cat\xf1"
    path.write_bytes(_library(people, sized=False))
    assert speaker_names([path])[5] == "Dr. Cat"


# -- eggs ------------------------------------------------------------------------------------

EGG, ORC, SERPENT = 335, 1, 2


def _egg(
    chance: int,
    quality: int,
    *brings: tuple[int, int],
    hatches: Callable[[int], bool] = lambda quality: True,
) -> tuple[str, dict]:
    """What is said of an egg that brings *brings*, each a kind and how many."""
    names = {number: name for number, name in enumerate(("", "orc", "serpent"))}
    look = b"".join(
        struct.pack("<H", tile) + name.encode() + b"\0" for tile, name in names.items()
    )
    inside = [U6Object(8, 0, 0, 0, kind, 0, many, 0) for kind, many in brings]
    egg = U6Object(0, 7, 8, 0, EGG, 0, chance, quality, inside)
    basetile = (*range(3), *[2] * 1021)
    [thing] = block_things(
        [egg],
        U6ObjectNames.parse(look),
        basetile,
        lambda *_: None,
        alone=(SERPENT,),
        hatches=hatches,
    )
    assert (thing.role, thing.name) == ("egg", "egg")
    return thing.note, dict(thing.details)


@pytest.mark.parametrize(
    "chance, quality, note, details",
    [
        (75, 0, "up to 4 orc, 75% of the time", {}),  # as they always are
        (75, 12, "up to 4 orc, by day, 75% of the time",
         {"alignment": "evil", "only_by_day": True}),
        # All of them come only at exactly 100.
        (100, 21, "4 orc, by night", {"alignment": "neutral", "only_at_night": True}),
        (101, 3, "up to 4 orc", {"alignment": "good"}),
        # Ultima VI has none like these; for Martian Dreams' see the next test.
        (100, 35, "4 orc", {"quality": 35}),
        (100, 7, "4 orc", {"quality": 7}),
    ],
)  # fmt: skip
def test_what_an_egg_brings_and_when(
    chance: int, quality: int, note: str, details: dict
) -> None:
    said, found = _egg(chance, quality, (ORC, 4))
    assert said == note
    assert found.pop("chance_percent") == min(chance, 100)
    assert found == details


def test_an_egg_that_never_hatches() -> None:
    """Some of Martian Dreams' have a number that its program knows no time of day for."""
    assert _egg(100, 104, (ORC, 4), hatches=hatches) == (
        "never hatches (4 orc)",
        {"chance_percent": 100, "never_hatches": True, "quality": 104},
    )
    assert _egg(100, 12, (ORC, 4), hatches=hatches)[0] == "4 orc, by day"


def test_what_always_comes_alone() -> None:
    """The number is how long it is."""
    assert _egg(100, 0, (SERPENT, 9))[0] == "serpent"
    assert _egg(50, 0, (SERPENT, 9), (ORC, 1))[0] == "serpent and orc, 50% of the time"


# -- weights ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "game_id, light, heavy",
    [
        ("u6", (0x41, 0x48, 0x58), (0x40, 0x49)),
        ("md", (0x18, 0x4B, 0x14B), (0x41, 0x58)),
        ("se", (0x29, 0x4A, 0xBF), (0x18, 0x41)),
    ],
)  # fmt: skip
def test_ten_of_some_things_weigh_as_much_as_one(
    game_id: str,
    light: tuple[int, ...],
    heavy: tuple[int, ...],
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    folder = engine_folder(workspace / "game", game_id)
    weights = 0x1000
    flags = bytearray((folder / "TILEFLAG").read_bytes())
    # Every object needs tiles of its own to be listed.
    starts = struct.pack("<1024H", *range(512, 512 + 1024))
    (folder / "BASETILE").write_bytes(starts)
    for number in (*light, *heavy):
        flags[weights + number] = 5
    flags[weights + light[0]] = flags[weights + heavy[0]] = 0
    (folder / "TILEFLAG").write_bytes(flags)
    sets = _meta.list_placed(flavor, config, "types")
    [things] = [info.open() for info in sets if info.key == "objects"]

    def said(number: int) -> tuple[str, object, object]:
        [thing] = things.read(number)
        details = thing.details
        return thing.note, details.get("weight"), details.get("can_be_taken")

    assert said(light[1]) == said(light[2]) == ("0.05 stones", 0.05, True)
    assert said(heavy[1]) == ("0.5 stones", 0.5, True)
    # What weighs nothing can't be moved, but for one that is too light to weigh.
    assert said(light[0]) == ("", None, True)
    assert said(heavy[0]) == ("", None, None)


# -- conversations ---------------------------------------------------------------------------


def _if(*condition: int, then: bytes = b'"Aye."') -> bytes:
    return bytes([0xA1, *condition, 0xA7]) + then + b"\xa2"


VAR, SVAR, IS, OVER = 0xB2, 0xB3, 0x86, 0x81
SCRIPT = (
    b"\xff\5Iolo\xf1a bard.\xf2"
    + b'"Well met, $G."'
    + _if(0x17, VAR, 2, OVER)
    + _if(0x18, VAR, 2, OVER)
    + _if(0x11, VAR, 2, OVER)
    + _if(0x23, SVAR, 0x19, SVAR, IS)
    + _if(0x19, VAR, 2, OVER)
    + b"\xcd\6\xa7\xd3\x9b\xa7"
    + b"\xcd\6\xa7\xd3\x92\xa7"
    + b"\xb6"
)
SAID = {
    "u6": [
        '"Well met, [milord or milady]."',
        "if how many others of the party are near > 2",
        "if how many others are in the party > 2",
        "if the hour > 2",
        "if the answer is the player's name",
        "if the player's health > 2",
        "person 6 starts to attack the party",
        "person 6 starts to sit",
    ],
    "md": [
        '"Well met, [sir or madam]."',
        "if how many are in the party > 2",
        "if how many people are in sight > 2",
        "if the hour > 2",
        "if the answer is the player's name",
        "if the player's health > 2",
        "person 6 starts to load coal on the belt",
        "person 6 starts to stand still",
    ],
    "se": [
        '"Well met, [milord or milady]."',
        "if which of the eight this is > 2",
        "if how many others are in the party > 2",
        "if the hour > 2",
        "if the answer is the player's name",
        "person 6 starts to stand still",
    ],
}


@pytest.mark.parametrize("game_id", ENGINE_GAMES)
def test_what_the_numbers_of_a_conversation_are(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The games count the party differently, and have other activities."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    base = workspace / "game"
    if game_id == "u6":
        (base / "CONVERSE.A").write_bytes(_library({0: SCRIPT}, sized=False))
    else:
        talk = [*[None] * (5 - FIRST_TALK[game_id]), SCRIPT]
        path = engine_folder(base, game_id) / "TALK.LZC"
        path.write_bytes(martian_library(talk))
    [info] = _meta.list_texts(flavor, config, "conversations")
    first, *said = [line.text.strip() for line in info.open().read(5).lines]
    assert first == "You see a bard. " + SAID[game_id][0]
    assert [line for line in said if line in SAID[game_id]] == SAID[game_id][1:], said


def test_what_people_do_all_day() -> None:
    assert ACTIVITY_NAMES[0x92] == "sit" and MARTIAN_ACTIVITIES[0x92] == "stand still"
    assert SAVAGE_ACTIVITIES[0x92] == "stand still"
    assert ACTIVITY_NAMES[0x91] == MARTIAN_ACTIVITIES[0x91] == "sleep"
    assert SAVAGE_ACTIVITIES[0x91] == "sleep"
    assert not MARTIAN_ACTIVITIES.keys() & {0x8B, 0x93, 0x94, 0x97}  # only in Ultima VI
