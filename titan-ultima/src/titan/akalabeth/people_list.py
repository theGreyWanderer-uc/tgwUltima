"""The monsters of Akalabeth (``titan._meta.list_placed`` provider). Of people it has only
Lord British.

How strong they are is in the code of the program, not in a table of it. These facts are from
the public project ``u0-decompiled``; no code or text is from there. Where they wait comes from
the lucky number (:mod:`titan.akalabeth.land`).
"""

from __future__ import annotations

__all__ = ["list_people"]

from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import people_set, words
from titan.akalabeth.land import LAST_LEVEL, MONSTERS, first_level, make_level
from titan.akalabeth.maps import where_from
from titan.akalabeth.picture_list import CREATURES
from titan.placed import Thing

_SPECIAL = {
    2: "one attack in ten steals a thing instead",
    6: "hangs from the ceiling",
    7: "one attack in ten takes half the food instead",
    8: "looks like a chest and never moves",
}


def _monsters(lucky: int) -> Iterator[tuple[int, Thing]]:
    levels = [make_level(lucky, number) for number in range(1, LAST_LEVEL + 1)]
    for monster, name in enumerate(MONSTERS, 1):
        first = first_level(monster)
        where = [
            f"level {level.number} at {x}, {y}"
            for level in levels
            if monster in level.monsters
            for x, y in [level.monsters[monster]]
        ]
        yield (
            monster,
            Thing(
                monster,
                name,
                role="monster",
                note=f"from level {first} on",
                details=words(
                    first_level=first,
                    hit_points=f"{2 * monster} + 2 x level + level of play",
                    damage=f"0 to {monster - 1} + level" if monster > 1 else "level",
                    gold_for_it=f"{monster} + level",
                    special=_SPECIAL.get(monster),
                    waits="; ".join(where),
                ),
                picture=(monster, 0),
            ),
        )


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's monsters, one of each kind on a level at most."""
    install = install_of(flavor, config)
    program = file_in(install.root, "AK.EXE") if install else None
    if install is None or program is None:
        return []
    lucky, note = where_from(install.root, save)
    return [
        people_set(
            "monsters",
            program,
            lambda: _monsters(lucky),
            note,
            units="squares",
            pictures=CREATURES,
        )
    ]
