"""Which clips Ultima IX's creatures move with (``titan.u9.class_moves``)."""

from __future__ import annotations

import struct

import pytest

from titan.u9 import class_moves
from titan.u9.class_moves import clip_families, clip_uses, moves_table
from titan.u9.npc import (
    COMBAT_BEHAVIOR_NAMES,
    MOVEMENT_BEHAVIOR_NAMES,
    RECORD_SIZE,
    U9Npc,
    U9Npcs,
)

FAMILIES = {172: "humanoid", 174: "humanoid", 899: "gargoylewinged", 774: "wolf"}
FAMILIES |= {788: "wolf", 872: "zombie", 881: "leggy", 1070: "demon", 367: "ratgiant"}


def npc_record(moves: str, fights: str = "", woman: bool = False) -> bytes:
    record = bytearray(RECORD_SIZE)
    record[0x24] = woman
    fighting = COMBAT_BEHAVIOR_NAMES.index(fights) if fights else -1
    struct.pack_into("<i", record, 0x44, fighting)
    moving = MOVEMENT_BEHAVIOR_NAMES.index(moves) if moves else -1
    struct.pack_into("<i", record, 0xB0, moving)
    return bytes(record)


def _npc(moves: str, fights: str = "", woman: bool = False) -> U9Npc:
    [npc] = U9Npcs(npc_record(moves, fights, woman))
    return npc


def test_every_class_has_its_table() -> None:
    without = {name for name in MOVEMENT_BEHAVIOR_NAMES if not moves_table(_npc(name))}
    assert without == {"zombie", "blorple", "ship", "dart"}
    assert set(class_moves._TABLES) <= set(MOVEMENT_BEHAVIOR_NAMES)
    assert set(class_moves._ZOMBIES) <= set(COMBAT_BEHAVIOR_NAMES)
    assert set(class_moves._FIGHTS_WITH) <= set(COMBAT_BEHAVIOR_NAMES)
    for name in MOVEMENT_BEHAVIOR_NAMES:
        for way, row in (moves_table(_npc(name)) or {}).items():
            assert way in class_moves._WAYS
            assert len(row) <= 12 and all(clip == -1 or clip >= 172 for clip in row)
    assert moves_table(_npc("")) is None


def test_the_same_class_has_the_same_moves() -> None:
    wolf, dog = _npc("wolf", "wolf"), _npc("wolf", "dog")
    assert moves_table(wolf) is moves_table(dog)
    assert clip_uses(dog)[784] == "runs forward"


def test_women_walk_otherwise() -> None:
    man, woman = (clip_uses(_npc("npc", woman=woman)) for woman in (False, True))
    assert man[188] == woman[705] == "walks forward"
    assert 705 not in man and 188 not in woman
    assert man[179] == woman[179] == "walks back"
    # The Avatar walks the same way either way.
    assert moves_table(_npc("avatar", woman=True)) is moves_table(_npc("avatar"))


def test_zombies_go_by_how_they_fight() -> None:
    assert clip_uses(_npc("zombie", "zombie"))[872] == "walks forward"
    assert clip_uses(_npc("zombie", "zombie_legs"))[881] == "walks forward"
    assert moves_table(_npc("zombie", "wolf")) is None


def test_what_a_clip_is_for() -> None:
    fish = clip_uses(_npc("small_fish"))
    assert fish == {359: "swims forward under water"}  # one clip for everything
    assert clip_uses(_npc("butterfly")) == {237: "flies forward"}
    crusty = clip_uses(_npc("crusty"))
    assert (crusty[1028], crusty[1043]) == ("stands", "turns left")
    assert clip_uses(_npc("ship")) == {}


@pytest.mark.parametrize(
    ("moves", "fights", "families"),
    [
        ("wolf", "hellhound", {"wolf"}),
        ("npc", "guard", {"humanoid"}),
        ("winged_gargoyle", "winged_gargoyle", {"humanoid", "gargoylewinged"}),
        ("daemon", "daemon", {"humanoid", "demon"}),
        ("brute", "daemon", {"humanoid", "demon"}),
        ("zombie", "zombie_legs", {"leggy"}),
        ("ship", "pirate_ship", set()),
    ],
)
def test_the_families_of_a_class(moves: str, fights: str, families: set[str]) -> None:
    assert clip_families(_npc(moves, fights), FAMILIES) == families
