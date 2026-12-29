"""What is in an Ultima VIII save, and the game's story flags (``titan._meta.list_placed``
provider).

The clock is among the processes in ``KERNEL.DAT``, how hungry the Avatar is in
``AVATAR.DAT``. The global flags are the bits of ``FLAG.DAT``, which only the usecode sets and
checks (:mod:`titan.u8.flag_uses`); a new game starts with all of them off.
"""

from __future__ import annotations

__all__ = ["list_story"]

from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import (
    SaveState,
    Uses,
    flag,
    flag_set,
    quoted,
    save_sets,
    titled,
    words,
)
from titan.placed import Thing
from titan.u8.flag_uses import find_flag_uses, flag_names
from titan.u8.flags import U8GlobalFlags
from titan.u8.native_state_report import describe_u8_kernel_state
from titan.u8.save_state import U8SaveSnapshot

_AVATAR = 1
_TICKS_PER_MINUTE = 450
"""An hour of the game is 27,000 ticks of its clock."""


def _state(path: Path) -> SaveState:
    save = U8SaveSnapshot.from_path(path)
    clocks = describe_u8_kernel_state(save.kernel)["game_clocks"] if save.kernel else []
    passed = ""
    if clocks:
        minutes = clocks[0]["ticks"] // _TICKS_PER_MINUTE
        passed = f"{minutes // 60}:{minutes % 60:02} hours since the start"
    avatar = save.avatar
    return SaveState(
        words(game_time=passed, hunger=avatar.hunger if avatar else None),
        passed,
    )


def _flags(usecode: Path, save: Optional[Path]) -> Iterator[tuple[int, Thing]]:
    """Each flag the scripts use, by its first bit, and bits set that they don't know."""
    now = U8GlobalFlags.from_file(save) if save else U8GlobalFlags.zero_default()
    found = find_flag_uses(usecode)
    names = flag_names(found)
    uses = Uses()
    widths: dict[int, int] = {}
    for used in found:
        widths[used.flag] = max(used.width, widths.get(used.flag, 0))
        does = {None: "sets it", 0: "turns it off"}
        if used.width == 1:
            does[1] = "turns it on"
        uses.add(
            used.flag,
            used.class_id,
            titled(used.class_name) or f"Class {used.class_id}",
            does.get(used.value, f"sets it to {used.value}") if used.sets else "",
            "" if used.sets else "checks it",
            when_told=quoted(used.when_told),
            says=quoted(used.says),
            event=used.event,
        )
    known = {first + bit for first, width in widths.items() for bit in range(width)}
    for bit in now.set_bit_indices():
        if bit not in known:
            widths[bit] = 1
    for number, width in sorted(widths.items()):
        name = names.get(number, "")
        yield (
            number,
            flag(
                number,
                now.get_value(number, width),
                uses.of(number),
                titled(name),
                symbol=name,
                highest=(1 << width) - 1 if width > 1 else None,
            ),
        )


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's saves, and the global flags."""
    install = install_of(flavor, config)
    fixed = install.resources.get("fixed") if install else None
    if install is None or fixed is None:
        return []
    found = save_sets(
        flavor,
        config,
        save,
        _state,
        avatar=_AVATAR,
        units="world units",
        pictures="objects",
    )
    usecode = install.resources.get("usecode")
    scripts = (
        [usecode]
        if usecode and usecode.is_file()
        else files(child(fixed.parent.parent, "usecode"), "?USECODE.FLX")
    )
    if scripts:
        path = save or scripts[0]
        note = f"Save {save.name}" if save else ""
        found.append(flag_set(path, lambda: _flags(scripts[0], save), note))
    return found
