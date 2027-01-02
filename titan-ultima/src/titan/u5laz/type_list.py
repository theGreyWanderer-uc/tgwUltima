"""What the things of Ultima V: Lazarus are (a ``titan._meta.list_placed`` provider).

They're the templates its objects are made from. Lazarus has its own, some in place of Dungeon
Siege's, and as it runs in that game, the others of that game are there too. Templates for people and monsters are left out
(:mod:`titan.u5laz.people_list` has those), and so are those without a name on the screen, those
that others are only made from, and Dungeon Siege's copies of its own for playing it a second
or third time.
"""

from __future__ import annotations

__all__ = ["list_types"]

from pathlib import Path
from typing import Iterator, Mapping, Optional

from titan._meta import (
    Flavor,
    PlacedSetInfo,
    configured_install,
    flavor_config,
)
from titan._placed_list import listed_set, type_of
from titan.placed import Thing
from titan.u5laz.goods import Templates, number, picture_numbers
from titan.u5laz.maps import LazarusMap

_FOLDERS = ("lazarus", "britannia", "regular")
"""Below ``world/contentdb/templates``. Dungeon Siege's are in the last, with those of
Lazarus that go in their place."""
_SETS = (("objects", "Objects"), ("dungeon-siege", "Objects of Dungeon Siege"))


def _whole(text: Optional[str]) -> int | float | None:
    """*text* as a number, unless it is none or 0."""
    return number(text) or None


def _range(values: Mapping[str, str], key: str) -> str:
    low, high = (number(values.get(f"{key}_{end}")) for end in ("min", "max"))
    return (
        "" if not high else f"{high:g}" if low == high else f"{low or 0:g} to {high:g}"
    )


def _said(text: str) -> str:
    """A description as it's read: without the marks for new lines, and without the weight,
    which has a line of its own."""
    lines = (line.strip() for line in text.replace("\\n", "\n").splitlines())
    return " ".join(line for line in lines if line and not line.startswith("Weight:"))


def _type(
    count: int, name: str, values: Mapping[str, str], icon: Optional[int]
) -> Thing:
    circle = number(values.get("spell:spell_circle"))
    damage = _range(values, "attack:damage")
    protection = _whole(values.get("defend:defense"))
    slot = values.get("gui:equip_slot", "").lower().removeprefix("es_")
    holds = not slot and any(key.startswith("inventory:") for key in values)
    model = values.get("aspect:model", "")
    return type_of(
        count,
        values["common:screen_name"].strip(),
        f"spell of circle {circle}" if circle else "",
        f"weapon, {damage} damage" if damage and slot else "",
        f"armour, {protection:g} protection" if protection else "",
        "container" if holds else "",
        "trap" if "trapped:trap" in values and not holds else "",
        picture=None if icon is None else (icon, 0),
        template=name,
        description=_said(values.get("common:description", "")),
        incantation=values.get("spell:incantation", "").strip("'\" "),
        circle=circle,
        mana=_whole(values.get("magic:mana_cost")),
        damage=damage,
        range=_whole(values.get("attack:attack_range")),
        both_hands=values.get("attack:is_two_handed", "").lower() == "true",
        protection=protection,
        worn=slot.replace("_", " ") if slot not in ("", "none") else "",
        needs=values.get("gui:equip_requirements", "")
        .replace(":", " ")
        .replace(",", ", "),
        weight=_whole(values.get("pb_item:weight")),
        price=_whole(values.get("pb_item:default_price"))
        or _whole(values.get("aspect:gold_value")),
        life=_whole(values.get("aspect:max_life")),
        trapped="trapped:trap" in values,
        model=model if model != "<none>" else "",
        category=values.get("category_name", ""),
    )


def _types(flavor: Flavor, config: dict, own: bool) -> Iterator[Thing]:
    """Lazarus's things if *own*, else Dungeon Siege's."""
    install = configured_install("u5laz", flavor_config(flavor, config))
    assert install is not None
    icons = picture_numbers(flavor, config, "items")
    with LazarusMap(install) as lazarus:
        templates = Templates(lazarus)
        for name, count in templates.numbers.items():
            values = templates.get(name)
            file = templates.set.file(name)
            path = file.split("/")
            if (
                path[3] in _FOLDERS
                and lazarus.is_own(file) is own
                and path[4] not in ("actors", "dev")
                and values.get("common:screen_name", "").strip()
                and "actor:alignment" not in values
                and templates.set.own(name).get("is_meta_group", "").lower() != "true"
            ):
                icon = values.get("gui:inventory_icon", "").strip().lower()
                yield _type(count, name, values, icons.get(icon))


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = configured_install("u5laz", flavor_config(flavor, config))
    path = install.resources.get("map") if install else None
    if path is None:
        return []
    return [
        listed_set(
            "types",
            key,
            title,
            path,
            lambda own=own: _types(flavor, config, own),  # type: ignore[misc]
            pictures="items",
        )
        for (key, title), own in zip(_SETS, (True, False))
    ]
