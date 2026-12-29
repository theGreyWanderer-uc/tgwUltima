"""Martian Dreams actor decoding, checked against Nuvie's ActorManager.cpp.

MD uses status bit 0 for cold rather than U6's protection effect. The byte
Nuvie loads as magic at 0x12f1 has uncertain MD semantics and remains raw.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from titan.u6.actor import U6Actor, U6ActorLayout, U6Actors

__all__ = [
    "AVATAR_FACES",
    "MD_ACTOR_LAYOUT",
    "MartianActor",
    "martian_faces",
    "parse_martian_actors",
]

MD_ACTOR_LAYOUT = U6ActorLayout(
    base_appearance=0x16F1,
    talk_flags=0x18F1,
    movement_flags=0x1AF1,
    combat_mode=0x13F1,
    magic=0x12F1,
)

_OFFSET_GENDER = 0x1D27

AVATAR_FACES = (0, 1, 114, 115)
"""The portraits of the Avatar: as a woman and a man, then as a man and a woman with a hand to
the temple, for what one senses of a thing. The Conveyor and the Tower, who have the numbers of
the last two, are such things."""

_SHARED_FACES: dict[int, Optional[int]] = {
    **dict.fromkeys(range(10, 16), 43),
    21: 20,
    30: 24,
    70: 64,
    **dict.fromkeys((71, 72, 73, 74, 78), 20),
    **dict.fromkeys((75, 76, 77), 22),
    **{person: person - 38 for person in range(80, 88)},  # in their dreams
    94: 6,
    **dict.fromkeys((104, 119, 120), 103),
    105: 25,
    109: 2,
    **dict.fromkeys(AVATAR_FACES[2:]),
}
"""Who has another's portrait, or none, as the game's program and Nuvie's ``actor.lua`` have it."""

_FACES_BY_FLAG = {6: (1, 6, 22), 33: (2, 97, 33), 103: (2, 2, 103)}
"""Whose portrait goes by a flag of theirs: which flag, and the portrait while it is off and
on. Chsheket gets a human look, Prektesh awakens in another body, and Shartek passes for
Spector until unmasked (:mod:`titan.md.flag_notes`)."""


def martian_faces(objlist: bytes) -> dict[int, Optional[int]]:
    """Whose portrait in ``MDFACES.LZC`` isn't the one of their own number, and which it is;
    ``None`` for no portrait. The Avatar's goes by *objlist*, and so do those of some whose
    looks change."""
    woman = objlist[_OFFSET_GENDER : _OFFSET_GENDER + 1] == b"\1"
    flags = objlist[MD_ACTOR_LAYOUT.talk_flags :]
    return {
        **_SHARED_FACES,
        1: AVATAR_FACES[0 if woman else 1],
        **{
            person: faces[flags[person] >> bit & 1]
            for person, (bit, *faces) in _FACES_BY_FLAG.items()
        },
    }


@dataclass
class MartianActor(U6Actor):
    """One MD actor slot, with movement points, current worktype and MD status meanings."""

    movement_points: int
    worktype: int
    name: str = ""

    @property
    def is_cold(self) -> bool:
        """MD status bit 0 indicates cold exposure."""
        return bool(self.status_flags & 1)

    @property
    def is_protected(self) -> bool:
        """MD's cold bit must never be interpreted as Ultima VI protection."""
        return False

    @property
    def is_hypoxic(self) -> bool:
        """MD object flag 6 indicates hypoxia."""
        return bool(self.obj_flags & 0x40)

    @property
    def is_frenzied(self) -> bool:
        """MD object flag 7 indicates battle frenzy."""
        return bool(self.obj_flags & 0x80)


def parse_martian_actors(data: bytes) -> list[MartianActor]:
    """Read all 256 MD actor slots without applying U6 save-state offsets."""
    return [
        MartianActor(
            **asdict(actor),
            movement_points=data[0x15F1 + actor.actor_id],
            worktype=data[0x11F1 + actor.actor_id],
        )
        for actor in U6Actors.parse(data, layout=MD_ACTOR_LAYOUT)
    ]
