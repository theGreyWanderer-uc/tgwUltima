"""What the games' lists of placed things and of people share.

Each game's ``placed_list`` module (a ``titan._meta.list_placed`` provider) says which maps a
flavor has and how to read what is on one, as :class:`titan.placed.Thing`; :func:`map_sets`
makes the three sets of a map from that.

Its ``people_list`` module does the same for people, their schedules and monsters. Those are
of the whole game rather than of one map: :func:`people_set` makes a set of them, and
:func:`step` a step of a schedule.

Its ``story_list`` module says what a save keeps besides: :func:`save_sets` makes a set of each
save, of the game's day and place and those who travel together, and :func:`flag_set` one of
the story flags, each a :func:`flag` with a thing from :class:`Uses` for every place that sets
or checks it.

Its ``type_list`` and ``place_list`` modules say what its kinds of things are and which places
its maps have: :func:`listed_set` makes the set of either, of what :func:`type_of`,
:func:`place_at` or :func:`area` makes.
"""

from __future__ import annotations

__all__ = [
    "PEOPLE",
    "VIEWS",
    "SaveState",
    "Uses",
    "area",
    "flag",
    "flag_set",
    "listed_set",
    "map_sets",
    "named_by",
    "people_set",
    "place_at",
    "quoted",
    "save_sets",
    "step",
    "steps_text",
    "titled",
    "type_of",
    "words",
]

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Callable,
    Iterable,
    Iterator,
    Mapping,
    Optional,
    Sequence,
)

from titan._meta import (
    Flavor,
    MapInfo,
    PlacedSetInfo,
    SaveInfo,
    flavor_saves,
    list_placed,
)
from titan._picture_list import listed_names
from titan.placed import (
    Detail,
    FlagTalk,
    FlagWriter,
    PlacedSet,
    StoryStage,
    Thing,
    by_kind,
    containers,
    eggs,
    numbered,
)

if TYPE_CHECKING:
    from titan.pictures import PictureSet

VIEWS: Mapping[str, tuple[str, Callable[[Iterable[Thing]], PlacedSet]]] = {
    "objects": ("object", by_kind),
    "containers": ("container", containers),
    "eggs": ("egg", eggs),
}
"""Subject -> what a line is called, and how its set is made of a map's things."""


PEOPLE: Mapping[str, tuple[str, str, str]] = {
    "npcs": ("people", "People", "person"),
    "schedules": ("people", "Schedules", "person"),
    "monsters": ("monsters", "Monsters", "monster"),
}
"""Subject -> the key and the title of its set, and what a line of it is called."""


def map_sets(
    key: str,
    title: str,
    path: Path,
    load: Callable[[], Iterable[Thing]],
    *notes: str,
    units: str = "tiles",
    pictures: str = "",
    saves: bool = False,
    subjects: Iterable[str] = tuple(VIEWS),
    nouns: Mapping[str, str] | None = None,
) -> list[PlacedSetInfo]:
    """The sets of the map *key*, whose things *load* reads. *saves*: whether the game's
    commands take a save. *nouns*: subject -> the game's own word for a line of it."""

    def opener(view: Callable[[Iterable[Thing]], PlacedSet]) -> Callable[[], PlacedSet]:
        return lambda: view(load())

    args = {"placed_map": key, "numbers": ""}
    if saves:
        args["save"] = ""
    return [
        PlacedSetInfo(
            key,
            title,
            path,
            opener(VIEWS[subject][1]),
            subject=subject,
            noun=(nouns or {}).get(subject, VIEWS[subject][0]),
            units=units,
            pictures=pictures,
            args=args,
            notes=(path.name, *filter(None, notes)),
        )
        for subject in subjects
    ]


def people_set(
    subject: str,
    path: Path,
    load: Callable[[], Iterable[tuple[int, Thing]]],
    *notes: str,
    key: str = "",
    title: str = "",
    units: str = "tiles",
    pictures: str = "",
    portraits: str = "",
    saves: bool = False,
) -> PlacedSetInfo:
    """The set of the game's people, schedules or monsters (*subject*), which *load* reads,
    each with its number. *key* and *title* are for a game with another set of the
    subject; people and their schedules go by the same."""
    usual_key, usual_title, noun = PEOPLE[subject]
    args = {"placed_map": key or usual_key, "numbers": ""}
    if saves:
        args["save"] = ""
    return PlacedSetInfo(
        key or usual_key,
        title or usual_title,
        path,
        lambda: numbered(load()),
        subject=subject,
        noun=noun,
        units=units,
        pictures=pictures,
        portraits=portraits,
        args=args,
        notes=(path.name, *filter(None, notes)),
    )


def listed_set(
    subject: str,
    key: str,
    title: str,
    path: Path,
    load: Callable[[], Iterable[Thing]],
    *notes: str,
    noun: str = "",
    units: str = "tiles",
    pictures: str = "",
) -> PlacedSetInfo:
    """A set of the game's kinds of things (*subject* ``"types"``) or of its places
    (``"places"``), which *load* reads, each with its number as :attr:`Thing.kind`."""
    return PlacedSetInfo(
        key,
        title,
        path,
        lambda: numbered((thing.kind, thing) for thing in load()),
        subject=subject,
        noun=noun or {"types": "type", "places": "place"}[subject],
        units=units,
        pictures=pictures,
        args={"placed_map": key, "numbers": ""},
        notes=(path.name, *filter(None, notes)),
    )


def type_of(
    number: int,
    name: str,
    *said: str,
    picture: Optional[tuple[int, int]] = None,
    **details: object,
) -> Thing:
    """The kind of thing *number*: in a few words what is special about it, and the rest that
    holds for all of them."""
    return Thing(
        number,
        name,
        role="type",
        note=", ".join(filter(None, said)),
        details=words(**details),
        picture=picture,
    )


def place_at(
    number: int,
    name: str,
    place: Optional[tuple[float, float, float]] = None,
    info: Optional[MapInfo] = None,
    note: str = "",
    picture: Optional[tuple[int, int]] = None,
    **details: object,
) -> Thing:
    """The place *number*, whose middle is at *place* on the map *info*."""
    return Thing(
        number,
        name,
        place,
        role="place",
        note=note,
        details=words(map=info.title if info else None, **details),
        picture=picture,
        map=info.key if info else "",
    )


def area(
    number: int,
    name: str,
    boxes: Sequence[Sequence[float]],
    info: Optional[MapInfo] = None,
    note: str = "",
    *,
    middle: Optional[tuple[float, float]] = None,
    height: float = 0,
    **details: object,
) -> Thing:
    """The place *number*, which covers *boxes* on the map *info*, each ``(x0, y0, x1, y1)``
    with both corners in it. Without a *middle*, that of its largest box is given."""
    if boxes:
        x0, y0, x1, y1 = max(boxes, key=lambda b: (b[2] - b[0] + 1) * (b[3] - b[1] + 1))
        middle = middle or ((x0 + x1) // 2, (y0 + y1) // 2)
    return place_at(
        number,
        name,
        (*middle, height) if middle else None,
        info,
        note,
        covers="; ".join("{:g}, {:g} to {:g}, {:g}".format(*box) for box in boxes),
        **details,
    )


def step(
    kind: int,
    name: str,
    when: str = "",
    place: Optional[tuple[float, float, float]] = None,
    **more: object,
) -> Thing:
    """Something a person does from *when* on, at *place*."""
    return Thing(kind, name, place, role="step", when=when, **more)  # type: ignore[arg-type]


def steps_text(steps: Iterable[Thing], most: int = 6) -> str:
    """``"sleep, eat, work"``: what someone does in *steps*, each thing once."""
    said = list(dict.fromkeys(thing.name for thing in steps))
    return ", ".join(said[:most]) + (", ..." if len(said) > most else "")


def words(**facts: object) -> dict[str, str | int | float | bool]:
    """The :attr:`Thing.details` of those *facts* that say something: ``None``, ``False`` and
    empty texts are left out, lists become texts, and ``2.0`` is ``2``."""
    said: dict[str, str | int | float | bool] = {}
    for name, value in facts.items():
        if isinstance(value, (list, tuple)):
            value = ", ".join(map(str, value))
        if value is None or value is False or value == "":
            continue
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        assert isinstance(value, (str, int, float)), name
        said[name] = value
    return said


@dataclass(frozen=True)
class SaveState:
    """What a save says, besides who the people in it are."""

    details: Mapping[str, Detail]
    """The game's day and time, and what else holds for the game as a whole."""
    note: str = ""
    """The most telling of it, in a few words: ``"day 3, 14:20"``."""
    more: Sequence[Thing] = ()
    """What else is worth a line: a diary, the keys on a ring."""
    screen: Optional["PictureSet"] = field(default=None, compare=False)


def save_sets(
    flavor: Flavor,
    config: dict,
    save: Optional[Path],
    read: Callable[[Path], SaveState],
    *,
    avatar: int,
    units: str = "tiles",
    pictures: str = "",
    portraits: str = "",
) -> list[PlacedSetInfo]:
    """A set for each of *flavor*'s saves, or for *save*: the game as *read* has it, the
    Avatar and who else is in the party, and more. *avatar* is their number among the game's
    people."""
    saves = flavor_saves(flavor, config)
    if save is not None:
        there = [info for info in saves if info.path == save]
        saves = there or [SaveInfo(str(save), save, "", save.stat().st_mtime)]

    def load(info: SaveInfo) -> PlacedSet:
        state = read(info.path)
        party = []
        for listed in list_placed(flavor, config, "npcs", str(info.path)):
            people = listed.open()
            for entry in people.entries:
                for person in people.read(entry.index):
                    if entry.index == avatar or person.details.get("in_party"):
                        party.append((entry.index != avatar, entry.index, person))
        party.sort(key=lambda found: found[:2])
        first = party[0][2] if party else Thing(0)
        game = Thing(
            0,
            "The game",
            first.place,
            role="game",
            note=state.note,
            details=words(map=first.details.get("map"), **state.details),
            map=first.map,
        )
        lines = [game, *(person for *_, person in party), *state.more]
        return numbered(enumerate(lines), state.screen)

    return [
        PlacedSetInfo(
            info.slot,
            info.name or info.path.name,
            info.path,
            lambda info=info: load(info),
            subject="saves",
            noun="part",
            units=units,
            pictures=pictures,
            portraits=portraits,
            args={"placed_map": info.slot, "numbers": ""},
            notes=(
                *([info.path.name] if info.name else []),
                f"{datetime.fromtimestamp(info.modified):%Y-%m-%d %H:%M}",
            ),
        )
        for info in saves
    ]


def flag_set(
    path: Path,
    load: Callable[[], Iterable[tuple[int, Thing]]],
    note: str = "",
    *,
    key: str = "global",
    title: str = "Global flags",
    units: str = "tiles",
    portraits: str = "",
    towns: Callable[[], Sequence[str]] = tuple,
    talk: Optional[Callable[[], FlagTalk]] = None,
    stages: Callable[[], Sequence[StoryStage]] = tuple,
    writer: Optional[FlagWriter] = None,
) -> PlacedSetInfo:
    """A set of the game's story flags, which *load* reads, each with its number. *note* says
    which save's they are; without one, the name of the file does. *talk* is
    :class:`titan.placed.PlacedSet`'s, and so is what *towns* and *stages* give as the set is
    opened."""
    return PlacedSetInfo(
        key,
        title,
        path,
        lambda: numbered(load(), towns=towns(), talk=talk, stages=stages()),
        subject="flags",
        noun="flag",
        units=units,
        portraits=portraits,
        writer=writer,
        args={"placed_map": key, "numbers": "", "save": ""},
        notes=(note or path.name,),
    )


def flag(
    number: int,
    value: Optional[int],
    uses: Sequence[Thing] = (),
    name: str = "",
    portrait: Optional[tuple[int, int]] = None,
    **details: object,
) -> Thing:
    """The flag *number*. One without a *name* goes by who sets it, or else by who checks it.
    *portrait* is the face of the one it is about."""
    name = name or named_by(uses)
    if not uses:
        details = {**details, "used": "by none of the game's scripts"}
    return Thing(
        number,
        name or f"Flag {number}",
        role="flag",
        details=words(**details),
        contents=tuple(uses),
        portrait=portrait,
        value=value,
    )


def named_by(uses: Sequence[Thing]) -> str:
    """What to call a flag without a name: by who sets it, or else by who checks it."""
    if not uses:
        return ""
    sets = [thing.name for thing in uses if thing.does]
    who = listed_names(sets or (thing.name for thing in uses), shown=2)
    return f"{'Set' if sets else 'Checked'} by {who}"


class Uses:
    """The places in a game's scripts that set flags or check them."""

    def __init__(self) -> None:
        self._found: dict[int, dict[tuple, Thing]] = {}

    def add(
        self,
        number: int,
        kind: int,
        name: str,
        sets: str = "",
        checks: str = "",
        place: Optional[tuple[int, int, int]] = None,
        on_map: str = "",
        **details: object,
    ) -> None:
        """Somebody, or something, *sets* the flag *number* or *checks* it, said in a few
        words (``"turns it on"``): *name*, with the game's number for it, and *place* on the
        map with the key *on_map* when it's in just one. What does the same under the same
        circumstances is there once, as it was first found."""
        there = self._found.setdefault(number, {})
        said = words(**details)
        key = (kind, name, sets, checks, *list(said.items())[:1])
        if key not in there:
            there[key] = Thing(
                kind,
                name,
                place,
                role="use",
                note=checks,
                does=sets,
                details=said,
                map=on_map,
            )

    def of(self, number: int) -> tuple[Thing, ...]:
        """Where the flag *number* is set, then where it's checked."""
        found = self._found.get(number, {}).values()
        return tuple(sorted(found, key=lambda thing: not thing.does))

    def __iter__(self) -> Iterator[int]:
        return iter(sorted(self._found))


def quoted(text: str, most: int = 100) -> str:
    """The start of what somebody says in *text*, on one line."""
    line = " ".join(text.replace("*", " ").replace("@", "").split()).strip('"&')
    if len(line) <= most:
        return line
    return line[:most].rsplit(" ", 1)[0].rstrip(" ,.;:") + "..."


_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
_SMALL_WORDS = frozenset(
    "a about and at by for from in is of on or the to with".split()
)


def titled(symbol: str) -> str:
    """A script's name for something, to read: ``MET_IOLO`` -> ``"Met Iolo"``,
    ``devonHeardLurker`` -> ``"Devon Heard Lurker"``."""
    parts = _WORD.findall(symbol.replace("\N{APOSTROPHE}", ""))
    return " ".join(
        part.lower() if at and part.lower() in _SMALL_WORDS else part.capitalize()
        for at, part in enumerate(parts)
    )
