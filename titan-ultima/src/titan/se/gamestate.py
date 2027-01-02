"""The party, the clock and the rest of what a Savage Empire ``OBJLIST`` says of the game.

The block at its end is Ultima VI's, and much of it does nothing here (moons, karma). Where
things are is from the public project ``u6se-decompiled``; no code or text is from there.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from titan.errors import InvalidDataError
from titan.u6.gamestate import U6PartyMember

__all__ = ["SE_STATE_REQUIRED_SIZE", "SavageClock", "SavageGameState"]

SE_STATE_REQUIRED_SIZE = 0x1D73
_NAMES, _NAME_SIZE, _PARTY, _PARTY_SIZE = 0xF00, 14, 0xFE0, 0xFF0
_MOST = 16
_CLOCK = 0x1CF3
_ACTIVE, _DRINKS, _SOLO, _PORTRAIT = 0x1CFB, 0x1D17, 0x1D6A, 0x1D72
_NOBODY = 0xFF


@dataclass(frozen=True)
class SavageClock:
    """The time of the game: twelve months of 28 days."""

    minute: int
    hour: int
    day: int
    month: int
    year: int
    """Counts from 0. A new game has a year that means nothing until the first talk, which sets
    the date to the first day."""

    def text(self) -> str:
        """``"month 1, day 12, 08:00"``."""
        when = f"month {self.month}, day {self.day}, {self.hour:02}:{self.minute:02}"
        return f"year {self.year}, {when}" if 0 < self.year < 100 else when


@dataclass
class SavageGameState:
    """What titan knows of a save's state."""

    party: list[U6PartyMember]
    clock: SavageClock
    active_party_index: int
    """Who of the party leads."""
    solo_party_index: int | None
    """Who of the party goes alone; ``None`` when all go together."""
    drinks: int
    """How drunk the party is."""
    has_character: bool
    """Whether a character was created: not in the save the game comes with."""

    @classmethod
    def parse(cls, data: bytes) -> SavageGameState:
        """Read the ``OBJLIST`` of a save, or a new game's."""
        if len(data) < SE_STATE_REQUIRED_SIZE:
            raise InvalidDataError(
                f"Savage Empire OBJLIST too short: {len(data)} bytes, need"
                f" {SE_STATE_REQUIRED_SIZE}"
            )
        count = data[_PARTY_SIZE]
        if count > _MOST:
            raise InvalidDataError(f"Invalid Savage Empire party size: {count}")
        party = []
        for index in range(count):
            at = _NAMES + index * _NAME_SIZE
            name = data[at : at + _NAME_SIZE].split(b"\0", 1)[0].decode("latin-1")
            party.append(U6PartyMember(name=name, actor_id=data[_PARTY + index]))
        solo = data[_SOLO]
        return cls(
            party=party,
            clock=SavageClock(*struct.unpack_from("<4BH", data, _CLOCK)),
            active_party_index=data[_ACTIVE],
            solo_party_index=None if solo == _NOBODY else solo,
            drinks=data[_DRINKS],
            has_character=bool(data[_PORTRAIT]),
        )
