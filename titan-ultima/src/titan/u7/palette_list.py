"""The palettes an Ultima VII flavor has (``titan._meta.list_palettes`` provider).

``PALETTES.FLX`` has a slot per kind of light (day, night, fog, ...). A mod's own
file, in its patch folder, replaces the slots it fills, as
:func:`titan.u7.palette_browser.layered_records` resolves them. Each palette comes with
Exult's colour cycling.
"""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes"]

from dataclasses import replace
from pathlib import Path
from typing import Optional

from titan._meta import (
    Flavor,
    PaletteCycle,
    PaletteInfo,
    configured_install,
    flavor_config,
    list_mods,
)
from titan._palettes import cycle_frames, listed
from titan.u7.palette_browser import Record, layered_records, read_records
from titan.u7.palette_cycle import DEFAULT_CYCLE_MS, apply_all_cycles
from titan.u7.palette_semantics import CYCLE_RANGES, palette_slot_name

PALETTE_COMMAND = ("u7", "palette-export")
CYCLING = tuple(PaletteCycle(c.start, c.length, c.name) for c in CYCLE_RANGES)
STEPS = 24
"""When ranges of 8, 4 and 3 colours are all back where they started."""


Layers = tuple[list[Record], list[Path]]
"""The palette slots, and the files they came from: the base game's, then a mod's."""


def _layers(flavor: Flavor, config: dict) -> Layers:
    install = configured_install(flavor.game_id, flavor_config(flavor, config))
    static = install.resources.get("static") if install else None
    patch = None
    if flavor.kind in ("mod", "exult-game"):
        key = flavor.args.get("mod", "")
        mod = next((m for m in list_mods(flavor.game_id, config) if m.key == key), None)
        if mod is not None:
            patch = mod.paths.get("patch")
            static = mod.paths.get("static", static)  # an Exult game's own STATIC
    try:
        return layered_records(static, patch)
    except (OSError, ValueError):
        return [], []


def _args(paths: list[Path]) -> dict[str, str]:
    """``palette-export`` parameters for every palette of *paths*."""
    base, *patch = paths
    patch_dir = str(patch[0].parent) if patch else ""
    return {"file": str(base), "patch_dir": patch_dir, "index": ""}


def _notes(record: Record, base: dict[int, Record]) -> tuple[str, ...]:
    notes = [f"Slot {record.index}"]
    if record.origin == "patch":
        original = base.get(record.index)
        if original is None or not original.raw:
            notes.append("Added by this mod")
        elif original.raw == record.raw:
            notes.append("Same as the base game's")
        else:
            notes.append("Changed by this mod")
    if len(record.raw) >= 1536:
        notes.append("Double palette: this is the first")
    return tuple(notes)


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    records, paths = _layers(flavor, config)
    if not paths:
        return []
    args = _args(paths)
    base = (
        {record.index: record for record in read_records(paths[0], "base")}
        if len(paths) > 1
        else {}
    )
    found = []
    for record in records:
        if not record.raw and not record.error:
            continue  # an empty slot
        name = palette_slot_name(record.index)
        title = (
            name.replace("_", " ").capitalize() if name else f"Palette {record.index}"
        )
        palette = listed(
            f"slot:{record.index}",
            title,
            lambda record=record: record.load().colors,  # type: ignore[misc]
            {**args, "index": str(record.index)},
            _notes(record, base),
            roles={255: "transparent in sprites, a colour in ground tiles"},
            cycles=CYCLING,
            frame_ms=DEFAULT_CYCLE_MS,
        )
        if not palette.error:
            steps = (apply_all_cycles(palette.colors, step) for step in range(STEPS))
            palette = replace(palette, frames=cycle_frames(palette.colors, steps))
        found.append(palette)
    return found


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    _records, paths = _layers(flavor, config)
    return _args(paths) if paths else None
