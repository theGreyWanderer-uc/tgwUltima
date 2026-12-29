"""What stands in Ultima V: Lazarus's regions (``titan._meta.list_placed`` provider).

The game makes things from templates, which have names but no numbers; the numbers here are
the templates' positions by name, and stay the same as long as the game's files do. Listed is
what one can see and what sets something off or brings creatures. Left out are the unseen
helpers of the game's designers, and people and monsters. Those have files of their own, in
which Lazarus also has its chests, crates and bookcases, and its traps and magic fields: they
are told apart by their models.

Places are in metres, in a region's own layout: only that of a whole layer, which takes long
to work out, would tell how regions lie to each other.
"""

from __future__ import annotations

__all__ = ["brought_by", "list_placed"]

import re
from pathlib import Path
from typing import Iterator, Mapping, Optional

from titan._meta import (
    Flavor,
    Installation,
    PlacedSetInfo,
    configured_install,
    flavor_config,
)
from titan._placed_list import map_sets, words
from titan.dungeon_siege.gas import GasSection, parse_gas
from titan.dungeon_siege.objects import is_thing_model
from titan.dungeon_siege.world import solve_layout
from titan.placed import Thing
from titan.u5laz.goods import Goods, Templates, picture_numbers
from titan.u5laz.map_list import list_maps
from titan.u5laz.maps import LazarusMap

_FILES = (
    "non_interactive",
    "interactive",
    "container",
    "inventory",
    "special",
    "generator",
    "elevator",
    "trap",
    "emitter",
    "actor",
)
_ALWAYS_EGGS = ("elevator", "trap", "actor")
"""Files whose unseen things set something off even where no trigger says so."""
_GIVES = "inventory:pcontent:all*:oneof*:"
_UNSEEN = {"", "<none>"}


def _plain(text: str) -> str:
    return text.replace("_", " ").strip()


def _calls(text: str) -> str:
    """``"mood change"`` for ``mood_change("dungeon", 2)``."""
    return _plain(text.partition("(")[0])


def _triggers(section: GasSection) -> Iterator[tuple[list[str], list[str]]]:
    """The conditions and actions of each trigger an object has of its own."""

    def walk(part: GasSection, path: str) -> Iterator[GasSection]:
        for child in part.children:
            here = f"{path}{child.header.lower()}:"
            if re.fullmatch(r"common:instance_triggers:[^:]*:", here):
                yield child
            else:
                yield from walk(child, here)

    for trigger in walk(section, ""):
        found: tuple[list[str], list[str]] = [], []
        for name, value in trigger.attributes:
            name = name.strip().lower()
            if name.startswith("condition"):
                found[0].append(value)
            elif name.startswith("action"):
                found[1].append(value)
        if found[1]:
            yield found


def brought_by(values: Mapping[str, str]) -> list[str]:
    """The templates of what a thing with *values* brings, each once."""
    said = values.get("mob_generator:mob_template_names", "") or next(
        (v for k, v in values.items() if k.endswith(":child_template_name")), ""
    )
    names = (name.strip().lower() for name in said.split(","))
    return list(dict.fromkeys(filter(None, names)))


class _Region:
    def __init__(self, lazarus: LazarusMap, icons: Mapping[str, int]) -> None:
        self.lazarus = lazarus
        self.templates = Templates(lazarus)
        self.goods = Goods(self.templates, icons)

    def thing(
        self,
        item: GasSection,
        file: str,
        place: tuple[float, float, float],
    ) -> Optional[Thing]:
        template = item.type.lower()
        values: Mapping[str, str] = {**self.templates.get(template), **item.flatten()}
        if file == "actor" and (
            not is_thing_model(values.get("aspect:model", ""))
            or self.templates.is_person(template)
        ):
            return None
        seen = not (
            values.get("aspect:model", "").lower() in _UNSEEN
            or values.get("aspect:force_no_render", "").lower() == "true"
            or values.get("aspect:is_visible", "").lower() == "false"
        )
        said, conditions, actions = [], [], []
        for when, what in _triggers(item):
            conditions += when
            actions += what
            text = ", ".join(dict.fromkeys(map(_calls, what)))
            whens = ", ".join(dict.fromkeys(map(_calls, when)))
            said.append(f"{text} when {whens}" if whens else text)
        brought = brought_by(values)
        if brought:
            who = ", ".join(
                dict.fromkeys(
                    self.templates.get(name).get("common:screen_name") or name
                    for name in brought
                )
            )
            most = values.get("mob_generator:max_active_spawns", "")
            said.append(f"brings up to {most} {who}" if most > "1" else f"brings {who}")
        does = "; ".join(dict.fromkeys(said))
        if not (seen or does or file in _ALWAYS_EGGS):
            return None
        egg = not seen and (does or file in _ALWAYS_EGGS)
        chest = file == "container" or values.get("openable:is_chest") == "true"
        key = values.get("openable:key_template", "").strip().lower()
        gives = "" if chest else values.get(_GIVES + "il_main", "")
        note = values.get("common:dev_instance_text", "")
        if gives:
            low, high = (values.get(_GIVES + key, "") for key in ("min", "max"))
            many = low if low == high else f"{low}-{high}"
            what = self.templates.get(gives).get("common:screen_name") or gives
            note = f"gives {many} {what}"
        parts = ("delayed_pcontent", "pcontent") if chest else ()
        return Thing(
            self.templates.number(template),
            self.templates.called(template),
            place,
            role="egg" if egg else "container" if chest else "",
            note=(does or note) if egg else note,
            does="" if egg else does,
            details=words(
                id=item.name,
                locked=values.get("openable:locked") == "true",
                key=self.templates.get(key).get("common:screen_name") or key,
                trapped=values.get("openable:trapped") == "true",
                condition="; ".join(conditions),
                action="; ".join(actions),
                brings=brought,
            ),
            contents=tuple(
                held for part in parts for held in self.goods.made(template, part)
            ),
            picture=self.goods.item(template).picture,
        )

    def things(self, region: str) -> Iterator[Thing]:
        game_map = self.lazarus.map
        terrain = game_map.region(region)
        layout = solve_layout(game_map, [terrain])
        for file in _FILES:
            path = f"{game_map.root}regions/{region}/objects/{file}.gas"
            if path not in self.lazarus.files:
                continue
            for item in parse_gas(self.lazarus.files.read(path)).children:
                position = item.flatten().get("placement:position", "")
                try:
                    x, y, z, node = position.split(",")
                    matrix = layout.transforms[int(node, 0)]
                    east, up, south = (
                        matrix[:3, :3] @ (float(x), float(y), float(z)) + matrix[:3, 3]
                    )
                except (KeyError, ValueError):
                    continue  # no place, or on terrain the region doesn't have
                place = (
                    round(float(east), 1),
                    round(float(south), 1),
                    round(float(up), 1),
                )
                thing = self.thing(item, file, place)
                if thing is not None:
                    yield thing


def _things(
    install: Installation, flavor: Flavor, config: dict, region: str
) -> list[Thing]:
    icons = picture_numbers(flavor, config, "items")
    with LazarusMap(install) as lazarus:
        return list(_Region(lazarus, icons).things(region))


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """Every region."""
    install = configured_install("u5laz", flavor_config(flavor, config))
    path = install.resources.get("map") if install else None
    if install is None or path is None:
        return []
    found: list[PlacedSetInfo] = []
    for info in list_maps(flavor, config):
        region = info.args["region"]
        if region:
            found += map_sets(
                info.key,
                info.title,
                path,
                lambda region=region: _things(install, flavor, config, region),
                *info.notes,
                units="metres",
                pictures="items",
                nouns={"eggs": "trigger"},
            )
    return found
