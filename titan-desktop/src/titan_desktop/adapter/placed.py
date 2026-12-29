"""The opened objects, containers or eggs of a map, the people, schedules, monsters, flags, kinds of
things or places of a game, or what is in a save (``titan.placed.PlacedSet``), and how the page says
them.

The page lists a set's lines (:class:`Line`). Beside the list is what the current one stands
for: facts about the one container, egg, person or flag, and rows (:class:`Rows`) with the places
of a kind of object, with what is in a container or carried by somebody, with what they do, with
the scripts that use a flag, or with the notes in a save. A kind of thing and a place have no rows,
which leaves room for a large picture.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from typing import Any, Sequence

from titan_desktop.adapter.flavors import Flavor
from titan_desktop.adapter.pictures import Pictures
from titan_desktop.adapter.screens import PictureSet, PlacedSet


@dataclass(frozen=True)
class Line:
    number: int
    name: str = ""
    count: int = 1  # how many there are of a kind, or are in a container
    note: str = ""
    search: str = (
        ""  # what the filter looks through: also what is deep inside a container or bag
    )
    value: int | None = (
        None  # what a flag holds, 0 = off; None: titan can't tell, or it's no flag
    )

    @property
    def value_text(self) -> str:
        """``"on"``, ``"off"`` or a number; ``""`` without one."""
        from titan.placed import value_text

        return value_text(self.value)


class PlacedThings:
    """An opened set."""

    def __init__(self, opened: Any) -> None:
        self.with_contents: bool = (
            opened.with_contents
        )  # a line is one container, egg, person..., not a kind
        self._opened = opened
        self.holding = any(
            entry.count for entry in opened.entries
        )  # titan knows what they have
        # What a save looked like, as a set of one picture.
        self.screen = (
            Pictures(PictureSet("screen", "Screenshot"), opened.screen)
            if opened.screen
            else None
        )
        # The key of the map the game was saved on.
        self.map = next(
            (
                thing.map
                for e in opened.entries[:1]
                for thing in self.read(e.index)[:1]
                if thing.role == "game"
            ),
            "",
        )
        where = (
            {
                e.index: _map(thing)
                for e in opened.entries
                for thing in self.read(e.index)[:1]
                if thing.role in ("person", "place")
            }
            if self.with_contents
            else {}
        )
        apart = (
            len(set(where.values())) > 1
        )  # they aren't all on one map, so it's worth saying
        self.entries = tuple(
            self._line(e, where.get(e.index, ""), apart) for e in opened.entries
        )

    def _line(self, entry: Any, where: str, apart: bool) -> Line:
        said, note = [entry.name, entry.note, where], entry.note
        if self.with_contents:
            thing = self.read(entry.index)[0]
            said += {inner.name for inner in _inside(thing).things}
            if (
                thing.role == "flag"
            ):  # what one says to somebody finds the flags it changes
                said += [
                    value
                    for about in (thing, *thing.contents)
                    for name, value in _details(about)
                    if name not in _NUMBERS
                ]
            if thing.role in ("type", "place"):
                said += _said(thing)
            if apart and not _is_day(thing):
                note = "  ·  ".join(filter(None, [note, where]))
        name = (
            "" if entry.name == f"#{entry.index}" else entry.name
        )  # titan's way of saying it has none
        return Line(entry.index, name, entry.count, note, " ".join(said), entry.value)

    def read(self, number: int) -> Sequence[Any]:
        return self._opened.read(number)


@dataclass(frozen=True)
class Rows:
    """The rows beside the list. Each is put into words when the window shows it: Ultima Online
    has hundreds of thousands of some things."""

    things: Sequence[Any] = ()
    depths: tuple[int, ...] | None = (
        None  # how deep inside each is; None: the places of a kind
    )
    home: str = ""  # the map of whose they are; steps on another one say which

    def __len__(self) -> int:
        return len(self.things)

    @property
    def pictured(self) -> bool:
        """Whether to keep room for pictures: the things of a kind all have one, or none."""
        return any(thing.picture for thing in islice(self.things, 100))

    def row(self, index: int) -> dict:
        """What a row shows: a ``title``, more ``text``, how far it's indented (``depth``), its
        ``picture`` (``"<number>/<frame>"``, or ``""``), and whether it takes as many lines as it
        needs (``wrap``)."""
        from titan.placed import place_text

        thing = self.things[index]
        by_place, name = self.depths is None, thing.name or f"#{thing.kind}"
        note = thing.note
        details = [
            (what, value)
            for what, value in _details(thing)
            if what != "Template" and not _is_said(what, value, note)
        ]
        if thing.role == "step":
            title = "  ".join(filter(None, [thing.when, name]))
            place = f"at {place_text(thing.place)}" if thing.place else ""
            where = " ".join(
                filter(
                    None,
                    [
                        place,
                        f"in {_map(thing)}"
                        if _map(thing) not in ("", self.home)
                        else "",
                    ],
                )
            )
            details = [
                (what, value)
                for what, value in details
                if what not in ("Map", "Sequence") and not (place and what == "Point")
            ]
            note = "" if thing.contents else note  # the steps in it follow
        elif thing.role == "text":  # a note goes by when it was written
            title, where, note = (
                (thing.when, thing.name, note) if thing.when else (thing.name, "", note)
            )
        else:
            title = place_text(thing.place) or "not on the map" if by_place else name
            where = f"in {thing.inside}" if by_place and thing.inside else ""
        if thing.role == "use":
            said = [note, thing.does, *_use(thing, details)]
        else:
            said = [where, note, thing.does, *map(_detail, details)]
        return {
            "title": title,
            "text": "  ·  ".join(filter(None, said)),
            "wrap": thing.role in ("use", "text"),
            "depth": 0 if self.depths is None else self.depths[index],
            "picture": _picture(thing),
        }


_NUMBERS = ("Function", "Trigger", "Others that run it", "Highest", "Map", "Event")
"""What titan says of a flag that nobody would look for."""


def _detail(detail: tuple[str, str]) -> str:
    name, value = detail
    return f"{name.lower()} {value}" if value != "yes" else name.lower()


def _use(thing: Any, details: list[tuple[str, str]]) -> list[str]:
    """What a script that uses a flag needs for it, says then, and where it is."""
    from titan.placed import place_text

    facts = dict(details)
    says, where = facts.pop("Says", ""), facts.pop("Map", "")
    place = f"at {place_text(thing.place)}" if thing.place else ""
    return [
        *map(_detail, facts.items()),
        f"“{says}”" if says else "",
        " ".join(filter(None, [place, f"in {where}" if where else ""])),
    ]


def _picture(thing: Any) -> str:
    return "{}/{}".format(*thing.picture) if thing.picture else ""


def _map(thing: Any) -> str:
    """The name of the map *thing* is on, where titan says it."""
    return str(thing.details.get("map", ""))


def _is_day(thing: Any) -> bool:
    """Whether what *thing* has is what somebody does."""
    return any(inner.role == "step" for inner in thing.contents)


def _is_said(name: str, value: str, note: str) -> bool:
    """Whether *note* says it already: ``"4, 25% of the time"``. That there's one of something
    goes without saying."""
    words = note.replace(",", " ").split()
    if name == "Chance":
        return value in words or value == "100%" and "always" in words
    return name == "Amount" and (value == "1" or note.startswith(value))


def _details(thing: Any) -> list[tuple[str, str]]:
    """What titan's formats say of *thing*, in words for people."""
    said = []
    for key, value in thing.details.items():
        name = key.removesuffix("_percent")
        if isinstance(value, bool):
            text = "yes" if value else "no"
        else:
            text = f"{value:g}" if isinstance(value, float) else str(value)
        said.append(
            (name.replace("_", " ").capitalize(), text if name == key else f"{text}%")
        )
    return said


def _said(thing: Any) -> list[str]:
    """What is known of *thing* in words, to find it by: ``"solid, water"``, ``"Can be taken"``. A
    number in the filter means a line's own, so those of the details are left out."""
    return [
        name if value == "yes" else value
        for name, value in _details(thing)
        if value[:1].isalpha() and value != "no"
    ]


def _inside(thing: Any) -> Rows:
    """All that is in *thing*, each after what holds it."""
    things, depths = [], []
    stack = [(inner, 0) for inner in reversed(thing.contents)]
    while stack:
        inner, depth = stack.pop()
        things.append(inner)
        depths.append(depth)
        stack += [(more, depth + 1) for more in reversed(inner.contents)]
    return Rows(tuple(things), tuple(depths), _map(thing))


def open_set(item: PlacedSet) -> PlacedThings:
    """Read *item*'s map. Takes a second or two for the largest."""
    return PlacedThings(item.open())


def preview(placed: PlacedThings, line: Line, units: str) -> dict:
    """What the page shows of *line*: its ``rows`` and what those are (``rowsTitle``), its
    ``facts`` (``name``, ``value``), what it does or is (``note``), its ``picture`` and
    ``portrait``, whether the rows have pictures (``pictured``), the key of the ``map`` a
    person, a place or the game is on, whether the save's ``screen`` belongs to it, and whether
    its picture gets the room of the rows (``large``)."""
    from titan.placed import place_text

    things = placed.read(line.number)
    rows = Rows(things) if not placed.with_contents else _inside(things[0])
    found = {
        "number": line.number,
        "name": line.name,
        "note": line.note,
        "facts": [],
        "rows": rows,
        "pictured": rows.pictured,
        "rowsTitle": f"In {_many(len(things), 'place')} ({units})",
        "picture": _picture(things[0]) if len(things) else "",
        "portrait": "",
        "map": "",
        "screen": False,
        "large": False,
    }
    if not placed.with_contents:
        return found
    thing = things[0]
    if thing.role in ("person", "monster"):
        return {**found, **_somebody(thing, line, units, placed.holding)}
    if thing.role in ("flag", "game", "text"):
        return {**found, **_in_words(thing, line, units)}
    if thing.role in ("type", "place"):
        return {**found, **_known(thing, line, units)}
    facts = [
        (
            "Place",
            f"{place_text(thing.place)} ({units})" if thing.place else "not on the map",
        ),
        ("In", thing.inside),
        ("Kind", f"{thing.kind}"),
        ("Frame", "" if thing.frame is None else f"{thing.frame}"),
        *_details(thing),
    ]
    held = f"{'Brings' if thing.role == 'egg' else 'Holds'} {_many(len(rows), 'thing')}"
    return {
        **found,
        "note": "  ·  ".join(filter(None, [thing.does, thing.note])),
        "rowsTitle": held
        if len(rows)
        else "Nothing is in it"
        if thing.is_container
        else "",
        "facts": [{"name": name, "value": value} for name, value in facts if value],
    }


def _somebody(thing: Any, line: Line, units: str, holding: bool) -> dict:
    """What a person or monster adds to a preview. *holding*: titan knows what they have."""
    from titan.placed import place_text

    rows, day = _inside(thing), _is_day(thing)
    facts = [
        (
            "Place",
            f"{place_text(thing.place)} ({units})"
            if thing.place
            else ""
            if day or thing.map or thing.role == "monster"
            else "not on any map",
        ),
        ("Kind", "" if thing.kind == line.number else f"{thing.kind}"),
        ("Frame", "" if thing.frame is None else f"{thing.frame}"),
    ]
    details = _details(thing)
    where = [detail for detail in details if detail[0] == "Map"]
    facts = where + facts + [detail for detail in details if detail not in where]
    if day:
        title = f"Does {_many(sum(not step.contents for step in rows.things), 'thing')}"
    elif len(rows):
        title = f"{'May have' if thing.role == 'monster' else 'Carries'} {_many(len(rows), 'thing')}"
    else:
        title = "Carries nothing" if holding and thing.role == "person" else ""
    return {
        "note": thing.note,
        "rowsTitle": title,
        "map": thing.map,
        "portrait": "{}/{}".format(*thing.portrait) if thing.portrait else "",
        "facts": [{"name": name, "value": value} for name, value in facts if value],
    }


def _known(thing: Any, line: Line, units: str) -> dict:
    """What a kind of thing or a place adds to a preview."""
    from titan.placed import place_text

    details = _details(thing)
    where = [detail for detail in details if detail[0] == "Map"]
    facts = (
        [("Number", str(line.number))]
        if thing.role == "type"
        else [
            *where,
            ("Place", f"{place_text(thing.place)} ({units})" if thing.place else ""),
        ]
    )
    facts += [detail for detail in details if detail not in where]
    return {
        "note": thing.note,
        "rowsTitle": "",
        "map": thing.map,
        "large": True,
        "facts": [{"name": name, "value": value} for name, value in facts if value],
    }


def _in_words(thing: Any, line: Line, units: str) -> dict:
    """What a flag, a save's game or its notes add to a preview."""
    from titan.placed import place_text

    facts, title, note = _details(thing), "", thing.note
    if thing.role == "flag":
        facts.insert(0, ("Now", line.value_text or "not known without a save"))
        title = (
            f"{_many(len(thing.contents), 'use')} in the game's scripts"
            if thing.contents
            else ""
        )
    elif thing.role == "text":
        title = _many(len(thing.contents), "entry", "entries")
    else:
        note = ""  # the time, which is among the facts
        if thing.place:
            at = (
                next((i for i, (name, _value) in enumerate(facts) if name == "Map"), -1)
                + 1
            )
            facts.insert(at, ("Place", f"{place_text(thing.place)} ({units})"))
    return {
        "note": note,
        "rowsTitle": title,
        "map": thing.map,
        "screen": thing.role == "game",
        "facts": [{"name": name, "value": value} for name, value in facts if value],
    }


def _many(count: int, noun: str, nouns: str = "") -> str:
    return f"1 {noun}" if count == 1 else f"{count:,} {nouns or noun + 's'}"


def pictures(flavor: Flavor, config: dict, key: str) -> Pictures | None:
    """The flavor's set of sprites *key*, or of tiles or gumps, each in its own colours; ``None`` when
    it isn't there."""
    from titan import _meta

    for subject in ("sprites", "tiles", "gumps"):
        for found in _meta.list_pictures(flavor.titan, config, subject):
            if found.key == key:
                return Pictures(
                    PictureSet(found.key, found.title), found.open(), subject
                )
    return None
