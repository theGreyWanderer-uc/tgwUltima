"""Who is in Ultima V: Lazarus, what they do all day, and its monsters
(``titan._meta.list_placed`` provider).

People are templates with a conversation or a schedule; the numbers are the templates'
positions by name, as in :mod:`titan.u5laz.placed_list`. A day is made of unseen things that stand
where somebody is to be from some time on: their templates say who, when and what for, in the
words of the game's makers, and the regions have them. Those who have no schedule stand in a
region themselves.

A place is only told by its region: working out the layout of all of them takes most of a
minute. The monsters are the hostile templates that stand in Lazarus's regions or are brought
by something there; Dungeon Siege has many more, which Lazarus never uses.
"""

from __future__ import annotations

__all__ = ["list_people"]

from collections import Counter, defaultdict
from functools import cached_property
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Optional, Sequence

from titan._meta import (
    Flavor,
    MapInfo,
    PlacedSetInfo,
    configured_install,
    flavor_config,
)
from titan._placed_list import people_set, step, steps_text, words
from titan.dungeon_siege.gas import GasSection, parse_gas
from titan.placed import Thing
from titan.u5laz.goods import Goods, Templates, number, picture_numbers
from titan.u5laz.map_list import list_maps
from titan.u5laz.maps import LazarusMap
from titan.u5laz.placed_list import brought_by

_STARTER = "local_schedule_starter:"
_FACE = "b_uvl_gui_por_"
_PLACED = ("actor", "special", "generator")
"""The files with people, with the steps of their days, and with what brings monsters."""


def _clock(text: str) -> str:
    """``"04:55"`` for ``0455``."""
    text = text.strip().zfill(4)
    return f"{text[:2]}:{text[2:]}"


class _People:
    def __init__(self, lazarus: LazarusMap, flavor: Flavor, config: dict) -> None:
        self.lazarus = lazarus
        self.templates = Templates(lazarus)
        self.goods = Goods(self.templates, picture_numbers(flavor, config, "items"))
        self.faces = picture_numbers(flavor, config, "portraits")
        self.regions = {
            info.args["region"]: info
            for info in list_maps(flavor, config)
            if info.args["region"]
        }

    @cached_property
    def there(self) -> list[tuple[MapInfo, str, GasSection]]:
        """What the regions have of people and of what brings them: region, file, object."""
        found = []
        root = self.lazarus.map.root
        for region, info in self.regions.items():
            for file in _PLACED:
                path = f"{root}regions/{region}/objects/{file}.gas"
                if path in self.lazarus.files:
                    items = parse_gas(self.lazarus.files.read(path)).children
                    found += [(info, file, item) for item in items]
        return found

    @cached_property
    def where(self) -> Mapping[str, list[MapInfo]]:
        """Template -> the regions it stands in, once for each time it does."""
        found: dict[str, list[MapInfo]] = defaultdict(list)
        for info, _, item in self.there:
            found[item.type.lower()].append(info)
        return found

    @cached_property
    def days(self) -> Mapping[str, list[Thing]]:
        """Person -> what they do, from midnight on."""
        found: dict[str, list[Thing]] = defaultdict(list)
        for template in self.templates.numbers:
            values = self.templates.get(template)
            start = values.get(_STARTER + "start_time")
            person = values.get(_STARTER + "npc_template_name", "").strip().lower()
            if start is None or not person:
                continue
            info = next(iter(self.where.get(template, ())), None)
            found[person].append(
                step(
                    self.templates.numbers[template],
                    values.get("extra_doc", "").strip() or "somewhere",
                    _clock(start),
                    details=words(
                        map=info.title if info else None,
                        until=_clock(values.get(_STARTER + "stop_time", start)),
                        sleeps=values.get(_STARTER + "is_sleep_schedule") == "true",
                        minds_the_shop=values.get(_STARTER + "is_shopkeeper") == "true",
                        template=template,
                    ),
                    map=info.key if info else "",
                )
            )
        for steps in found.values():
            steps.sort(key=lambda thing: thing.when)
        return found

    def everyone(self) -> Iterator[str]:
        """The templates of people who are anywhere."""
        for template in self.templates.numbers:
            if self.templates.is_person(template) and (
                template in self.where or template in self.days
            ):
                yield template

    def person(self, template: str, info: Optional[MapInfo], **more: object) -> Thing:
        values = self.templates.get(template)
        face = next((name for name in _faces(values) if name in self.faces), "")
        return Thing(
            self.templates.number(template),
            values.get("common:screen_name", "").strip() or template,
            role="person",
            portrait=(self.faces[face], 0) if face else None,
            map=info.key if info else "",
            **more,  # type: ignore[arg-type]
        )

    def people(self) -> Iterator[tuple[int, Thing]]:
        for template in self.everyone():
            values = self.templates.get(template)
            stands = self.where.get(template, ())
            days = self.days.get(template, ())
            info = next(iter(stands), None) or next(
                (self.by_key[day.map] for day in days if day.map), None
            )
            shop = values.get("britannia_actor:is_shopkeeper") == "true"
            guard = values.get("britannia_actor:is_guard") == "true"
            yield (
                self.templates.number(template),
                self.person(
                    template,
                    info,
                    note="shopkeeper" if shop else "guard" if guard else "",
                    details=words(
                        map=info.title if info else None,
                        **_strengths(values),
                        gold=number(values.get("inventory:gold")) or None,
                        belongs_to=values.get("britannia_actor:factions", "")
                        .replace("_", " ")
                        .replace(",", ", "),
                        cannot_die=values.get("aspect:is_invincible") == "true",
                        conversation=values.get("britannia_actor:convo_key_name"),
                        template=template,
                    ),
                    contents=tuple(self.goods.carried(template)),
                ),
            )

    @cached_property
    def by_key(self) -> Mapping[str, MapInfo]:
        return {info.key: info for info in self.regions.values()}

    def schedules(self) -> Iterator[tuple[int, Thing]]:
        for template in self.everyone():
            days = self.days.get(template)
            if not days:
                continue
            info = next((self.by_key[day.map] for day in days if day.map), None)
            yield (
                self.templates.number(template),
                self.person(
                    template,
                    info,
                    note=steps_text(days),
                    details=words(map=info.title if info else None, template=template),
                    contents=tuple(days),
                ),
            )

    def monsters(self) -> Iterator[tuple[int, Thing]]:
        stand: Counter[str] = Counter()
        brought: Counter[str] = Counter()
        regions: dict[str, dict[str, str]] = defaultdict(dict)
        for info, _, item in self.there:
            kind = item.type.lower()
            stand[kind] += 1
            regions[kind][info.key] = info.title
            for name in brought_by({**self.templates.get(kind), **item.flatten()}):
                brought[name] += 1
                regions[name][info.key] = info.title
        for template in self.templates.numbers:
            values = self.templates.get(template)
            if (
                values.get("actor:alignment") != "aa_evil"
                or template not in regions
                or template in self.days
                or values.get("britannia_actor:convo_key_name")
            ):
                continue
            strengths = _strengths(values)
            titles = list(regions[template].values())
            yield (
                self.templates.number(template),
                Thing(
                    self.templates.number(template),
                    self.templates.called(template),
                    role="monster",
                    note=", ".join(
                        f"{name} {strengths[name]}"
                        for name in ("health", "armour", "damage")
                        if strengths[name] is not None
                    ),
                    details=words(
                        **strengths,
                        experience=number(values.get("aspect:experience_value")),
                        standing_there=stand[template] or None,
                        brought_by=brought[template] or None,
                        regions=", ".join(titles[:6])
                        + (f", and {len(titles) - 6} more" if len(titles) > 6 else ""),
                        template=template,
                    ),
                    contents=(
                        *self.goods.carried(template),
                        *self.goods.made(template, "pcontent"),
                    ),
                ),
            )


def _faces(values: Mapping[str, str]) -> Iterator[str]:
    """The names somebody's portrait in a conversation may have."""
    yield values.get("britannia_actor:guard_portrait", "").strip().lower()
    yield _FACE + values.get("britannia_actor:convo_key_name", "").strip().lower()
    icon = values.get("actor:portrait_icon", "").strip().lower()
    yield _FACE + icon.removeprefix("b_uvl_gui_").removeprefix("b_u6p_g_ig_icon_")


def _strengths(values: Mapping[str, str]) -> dict[str, object]:
    low, high = (
        number(values.get(f"attack:damage_{key}")) or 0 for key in ("min", "max")
    )
    return {
        "health": number(values.get("aspect:max_life")),
        "armour": number(values.get("defend:defense")),
        "damage": (f"{low}" if low == high else f"{low} to {high}") if high else None,
        "level": number(values.get("britannia_actor:level")),
        **{
            name: number(values.get(f"britannia_actor:{name}"))
            for name in ("strength", "dexterity", "intelligence")
        },
    }


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = configured_install("u5laz", flavor_config(flavor, config))
    path = install.resources.get("map") if install else None
    if install is None or path is None:
        return []

    def load(what: str) -> Sequence[tuple[int, Thing]]:
        with LazarusMap(install) as lazarus:
            found: Iterable[tuple[int, Thing]] = getattr(
                _People(lazarus, flavor, config), what
            )()
            return list(found)

    return [
        people_set(
            subject,
            path,
            lambda what=what: load(what),
            units="metres",
            pictures="items",
            portraits="" if subject == "monsters" else "portraits",
        )
        for subject, what in (
            ("npcs", "people"),
            ("schedules", "schedules"),
            ("monsters", "monsters"),
        )
    ]
