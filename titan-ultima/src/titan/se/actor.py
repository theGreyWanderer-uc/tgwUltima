"""Savage Empire's people and creatures, in ``OBJLIST`` nearly as in Martian Dreams.

Each has sixteen flags for conversations, not eight: the second eight are where Ultima VI keeps
an actor's magic. Whose portrait is whose isn't in any file. Both are from the public project
``u6se-decompiled``; no code or text is from there.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from titan.u6.actor import NUM_ACTORS, U6Actor, U6ActorLayout, U6Actors

__all__ = [
    "CREATURE_TALKS",
    "SE_ACTOR_LAYOUT",
    "TALK_FLAGS",
    "SavageActor",
    "SharedTalk",
    "parse_savage_actors",
    "savage_faces",
]

SE_ACTOR_LAYOUT = U6ActorLayout(
    base_appearance=0x16F1,
    talk_flags=0x18F1,
    movement_flags=0x1AF1,
    combat_mode=0x13F1,
    magic=0x12F1,  # flags too, which SavageActor has with the others
)
TALK_FLAGS = (SE_ACTOR_LAYOUT.talk_flags, SE_ACTOR_LAYOUT.magic)
"""Where people's flags are: 0 to 7, and 8 to 15."""
_WORKTYPE, _MOVEMENT_POINTS = 0x11F1, 0x15F1
_AWAY = 6
"""The level of those who aren't in the world (yet)."""

_FIRST_VILLAGER, _LAST_VILLAGER = 0x40, 0x97
_FIRST_STRANGER = 0xC0
"""The first of those that eggs bring, whose numbers are used again and again."""


@dataclass(frozen=True)
class SharedTalk:
    """A conversation that many have, and the portrait they share."""

    item: int
    """Its number in ``TALK.LZC``."""
    face: int
    """The portrait's in ``FACES.LZC``."""


CREATURE_TALKS = {
    0x140: SharedTalk(0x49, 0x55),
    0x13C: SharedTalk(0x4A, 0x56),
    0x13D: SharedTalk(0x4B, 0x57),
    0x123: SharedTalk(0x4C, 0x58),
}
"""The conversations of those who come and go, by their objects."""


def savage_faces(objlist: bytes) -> dict[int, Optional[int]]:
    """Whose portrait in ``FACES.LZC`` isn't the one before their own number, and which it is;
    ``None`` for no portrait. Four people of a tribe have the same one."""
    faces: dict[int, Optional[int]] = dict.fromkeys(range(0x40, NUM_ACTORS))
    for person in range(_FIRST_VILLAGER, _LAST_VILLAGER + 1):
        faces[person] = (person - _FIRST_VILLAGER) // 4 + _FIRST_VILLAGER - 1
    for actor in U6Actors.parse(objlist, layout=SE_ACTOR_LAYOUT)[_FIRST_STRANGER:]:
        if actor.obj_n in CREATURE_TALKS:
            faces[actor.actor_id] = CREATURE_TALKS[actor.obj_n].face
    return faces


@dataclass
class SavageActor(U6Actor):
    """One person or creature. :attr:`talk_flags` has all sixteen."""

    movement_points: int
    worktype: int
    name: str = ""

    def has_talk_flag(self, index: int) -> bool:
        """Whether one of the flags 0 to 15 is on."""
        if not 0 <= index < 16:
            raise ValueError(f"talk flag index must be 0-15, got {index}")
        return bool(self.talk_flags >> index & 1)

    @property
    def is_away(self) -> bool:
        """Not in the world, or not yet: the story brings some of them."""
        return self.z == _AWAY


def parse_savage_actors(data: bytes) -> list[SavageActor]:
    """All 256 of an ``OBJLIST``."""
    found = []
    for actor in U6Actors.parse(data, layout=SE_ACTOR_LAYOUT):
        fields = asdict(actor)
        fields["talk_flags"] |= fields["magic"] << 8
        fields["magic"] = 0
        found.append(
            SavageActor(
                **fields,
                movement_points=data[_MOVEMENT_POINTS + actor.actor_id],
                worktype=data[_WORKTYPE + actor.actor_id],
            )
        )
    return found
