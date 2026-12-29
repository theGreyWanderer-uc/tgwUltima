"""What people, monsters and chests have in Ultima V: Lazarus.

A template's ``[inventory]`` says it in four places: what is worn (``[equipment]``) and carried
(``[other]``), what is made up when a monster dies (``[pcontent]``) and when a chest is opened
(``[delayed_pcontent]``). The last two are trees: all of a group, or one of it, some of the
time. Names like ``#armor/1-20`` stand for any such thing.
"""

from __future__ import annotations

__all__ = ["Goods", "Templates", "number", "picture_numbers"]

from typing import Iterator, Mapping, Optional

from titan._meta import Flavor, list_pictures
from titan._placed_list import words
from titan.dungeon_siege.gas import GasSection
from titan.dungeon_siege.objects import TemplateSet
from titan.placed import Thing
from titan.u5laz.maps import LazarusMap

_SLOTS = ("il_", "es_")
"""How the slots of an inventory start: a list of things, or a place to wear one."""


def number(text: Optional[str]) -> int | float | None:
    """What *text* says, whole if it is, or ``None``."""
    try:
        value = float(text or "")
    except ValueError:
        return None
    return int(value) if value.is_integer() else value


def picture_numbers(flavor: Flavor, config: dict, key: str) -> dict[str, int]:
    """Name -> number of each picture of the set *key*; empty when the install has none."""
    for info in list_pictures(flavor, config, "sprites"):
        if info.key == key:
            return {picture.name: picture.index for picture in info.open().pictures}
    return {}


def _range(low: str, high: str) -> str:
    return low if low == high or not high else f"{low} to {high}"


class Templates:
    """The templates, with a number for each."""

    def __init__(self, lazarus: LazarusMap) -> None:
        self.set = TemplateSet(lazarus.files)
        self.get = self.set.get
        self.numbers = {name: n for n, name in enumerate(sorted(self.set))}

    def number(self, template: str) -> int:
        return self.numbers.get(template, len(self.numbers))

    def called(self, template: str) -> str:
        """``"Barrel (cask_glb_ale)"``: many templates share a name on the screen."""
        screen = self.get(template).get("common:screen_name", "").strip()
        return f"{screen} ({template})" if screen else template

    def is_person(self, template: str) -> bool:
        """Whether it is somebody one can talk to, or whose day the game knows."""
        values = self.get(template)
        return bool(
            values.get("britannia_actor:convo_key_name")
            or values.get("schedule:npc_storage_template_name")
        )


class Goods:
    """What templates have, as things. *icons*: a picture's name -> its number."""

    def __init__(self, templates: Templates, icons: Mapping[str, int]) -> None:
        self.templates = templates
        self.icons = icons

    def item(self, template: str, note: str = "", **details: object) -> Thing:
        """One thing somebody has."""
        name = template.strip().lower()
        any_of = name.startswith("#")
        values = {} if any_of else self.templates.get(name)
        icon = values.get("gui:inventory_icon", "").strip().lower()
        return Thing(
            self.templates.number(name),
            values.get("common:screen_name", "").strip()
            or (f"any {name[1:]}" if any_of else name),
            note=note,
            details=words(**details, template=None if any_of else name),
            picture=(self.icons[icon], 0) if icon in self.icons else None,
        )

    def carried(self, template: str) -> Iterator[Thing]:
        """What is worn, and then what else somebody has with them."""
        for part, worn in (("equipment", True), ("other", False)):
            section = self.templates.set.inventory(template, part)
            for key, value in section.attributes if section else ():
                key = key.strip().lower()
                if key.startswith(_SLOTS) and value.strip():
                    slot = key[3:].replace("_", " ")
                    yield self.item(
                        value, readied=slot if worn else None, spell="spell" in slot
                    )

    def made(self, template: str, part: str) -> Iterator[Thing]:
        """What is made up for a dead monster (``"pcontent"``) or an opened chest
        (``"delayed_pcontent"``)."""
        section = self.templates.set.inventory(template, part)
        for group in section.children if section else ():
            yield from self._group(group, 1)

    def _group(self, group: GasSection, chance: float) -> Iterator[Thing]:
        kind = group.header.strip().lower().rstrip("*0123456789")
        said = number(group.get("chance"))
        chance *= 1 if said is None else said
        percent = None if chance == 1 else number(f"{chance * 100:.1f}")
        often = "" if percent is None else f"{percent:g}% of the time"
        many = _range(group.get("min"), group.get("max"))
        if kind == "gold":
            yield Thing(
                self.templates.number("gold"),
                "gold",
                note=", ".join(filter(None, (many, often))),
                details=words(amount=many, chance_percent=percent),
            )
        slots = [v for k, v in group.attributes if k.strip().lower().startswith(_SLOTS)]
        choices = len(slots) + len(group.children)
        one = f"one of {choices}" if kind == "oneof" and choices > 1 else ""
        for value in filter(str.strip, slots):
            yield self.item(
                value,
                ", ".join(filter(None, (one, often))),
                chance_percent=percent,
                amount=many if many not in ("", "1") else None,
            )
        for child in group.children:
            yield from self._group(child, chance)
