"""What is in a game's world: things on its maps, what is inside them, eggs and triggers,
people, what they do all day, and monsters; also what a save says of the game, its story
flags, what its kinds of things are, and the places on its maps.

Games store it in very different ways (Ultima VII's IFIX and IREG, Ultima VIII's FIXED.DAT
and NONFIXED.DAT, Ultima VI's object blocks, Underworld's level blocks). Here each is a list
of :class:`Thing`, and a :class:`PlacedSet` is one way to look at such a list:

==================  ===================================  ================================
:func:`by_kind`     World objects: a kind of thing        every place it is in, also inside
                    (``chest``), and how many there are   other things
:func:`containers`  Containers: each one                  what is in it
:func:`eggs`        Eggs & triggers: each one, also a     what it does
                    lever that sets something off
:func:`numbered`    NPCs: each person                     what they carry
:func:`numbered`    Schedules: each person               what they do, step by step
:func:`numbered`    Monsters: each kind of creature      what one may carry
:func:`numbered`    Saves: the game, then each of the    what they carry
                    party, then diaries and keys
:func:`numbered`    Flags: each flag, with what it is    where the game sets and checks it
                    set to
:func:`numbered`    Object types: each kind of thing,
                    with what is special about it
:func:`numbered`    Places & zones: each place on a map
==================  ===================================  ================================

A game's sets come from :func:`titan._meta.list_placed`; :func:`export_placed` writes one as a
table.
"""

from __future__ import annotations

__all__ = [
    "COLUMNS",
    "Detail",
    "FlagTalk",
    "FlagWriter",
    "PlacedEntry",
    "PlacedSet",
    "Reaction",
    "Said",
    "StoryStage",
    "Thing",
    "by_kind",
    "containers",
    "contents_text",
    "eggs",
    "export_placed",
    "numbered",
    "place_text",
    "thing_rows",
    "value_text",
    "walk",
]

import csv
import json
from collections import Counter
from dataclasses import KW_ONLY, dataclass, field, replace
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Iterable,
    Iterator,
    Literal,
    Mapping,
    Optional,
    Sequence,
    Union,
)

if TYPE_CHECKING:
    from titan.pictures import PictureSet

Detail = Union[str, int, float, bool]


@dataclass(frozen=True)
class Thing:
    """One thing on a map, or inside another one; also a person, a step of what someone does
    in a day, a kind of monster, a story flag, what a save says of its game, a kind of thing,
    and a place on a map."""

    kind: int
    """The game's number for what it is: its shape, object type or item number."""
    name: str = ""
    """What it's called; ``""`` when titan knows no name for it."""
    place: Optional[tuple[float, float, float]] = None
    """Where it is: x, y and height, in the game's own units (``PlacedSetInfo.units``). One
    inside another has the place of the outermost. ``None`` = nowhere on the map."""
    frame: Optional[int] = None
    """Which of its kind's pictures it shows."""
    _: KW_ONLY
    role: Literal[
        "",
        "container",
        "egg",
        "person",
        "step",
        "monster",
        "flag",
        "use",
        "game",
        "text",
        "type",
        "place",
    ] = ""
    """``"container"`` holds things (or could); ``"egg"`` is unseen and makes something
    happen; ``"person"`` is someone, with what they carry or with the ``"step"`` s of what
    they do; ``"monster"`` is a kind of creature; ``"flag"`` is something the game remembers,
    with a ``"use"`` for each place that sets or checks it; ``"game"`` is what a save says of
    the game as a whole; ``"text"`` is something written, with what it says as :attr:`name`, or
    as its :attr:`contents`; ``"type"`` is a kind of thing, with what holds for all of them;
    ``"place"`` is a town, a room or a zone. Anything without a role that has :attr:`contents` counts as a
    container."""
    note: str = ""
    """In a few words, what is worth knowing of this one: how many, what an egg does."""
    does: str = ""
    """In a few words, what something that isn't an egg sets off: a lever, a door with a
    trigger. It's among the eggs and triggers then."""
    details: Mapping[str, Detail] = field(default_factory=dict)
    """The rest that titan knows, by the words the game's formats use."""
    contents: tuple["Thing", ...] = ()
    """What is in it; for an egg, what it brings; for a person, what they carry or do; for a
    monster, what one may carry."""
    inside: str = ""
    """What it's in, from the outermost: ``"chest, bag"``. A :class:`PlacedSet` fills it."""
    picture: Optional[tuple[int, int]] = None
    """Its picture's number and frame in the game's picture set
    ``PlacedSetInfo.pictures``."""
    portrait: Optional[tuple[int, int]] = None
    """A person's face, or that of the one a flag is about: its number and frame in the
    picture set ``PlacedSetInfo.portraits``."""
    map: str = ""
    """The key of the map it's on (``MapInfo.key``), in a set whose things aren't all on one;
    :attr:`details` have the map's title then."""
    when: str = ""
    """When a step starts: ``"06:00"``, ``"day 2, 06:00"``; ``""`` = right after the one
    before."""
    value: Optional[int] = None
    """What a flag is set to, 0 = off; ``None`` = titan doesn't know."""

    @property
    def is_container(self) -> bool:
        return self.role == "container" or (not self.role and bool(self.contents))


@dataclass(frozen=True)
class PlacedEntry:
    """One line of a :class:`PlacedSet`."""

    index: int
    """The number that chooses it: a kind's own number, else its position in the set."""
    name: str = ""
    count: int = 1
    """How many :class:`Thing` reading it gives (a kind's), or how many are inside (a
    container's, a person's)."""
    note: str = ""
    place: Optional[tuple[float, float, float]] = None
    """Where it is; ``None`` for a kind, whose things are in many places."""
    part_of: Optional[int] = None
    """The line of the container this one is in, when the set lists that too."""
    value: Optional[int] = None
    """What a flag is set to (:attr:`Thing.value`)."""


@dataclass(frozen=True)
class Said:
    """What follows in a conversation with a story flag off, or with it on."""

    says: str = ""
    """What is said first."""
    does: str = ""
    """In a few words, what happens besides."""
    topics: tuple[str, ...] = ()
    """What one can ask about from then on."""

    def __bool__(self) -> bool:
        return bool(self.says or self.does or self.topics)


@dataclass(frozen=True)
class Reaction:
    """A place in a conversation that a story flag changes."""

    who: str
    """Who it is with, as the conversations' list calls them."""
    talk: int
    """The number of the conversation (:attr:`titan.texts.TextEntry.index`)."""
    off: Said
    """What follows while the flag is off; nothing at all when that is false."""
    on: Said
    """What follows once it is on."""
    asked: str = ""
    """What the player has to ask about for it."""
    when: str = ""
    """What else has to be so, in words: ``"Left Trinsic is off"``."""
    portrait: Optional[tuple[int, int]] = None
    """The person's face, as :attr:`Thing.portrait`."""


@dataclass(frozen=True)
class FlagTalk:
    """What a game's conversations have to do with its story flags."""

    reactions: Mapping[int, tuple[Reaction, ...]]
    """By a flag's number, the places in conversations it changes."""
    jobs: Mapping[str, str]
    """By a person's name (:attr:`Reaction.who`), what they say first when asked about their
    job: a line to know them by."""


@dataclass(frozen=True)
class FlagWriter:
    """Writes copies of a save in which some story flags are set or cleared. The save itself
    is never changed."""

    save: Path
    title: Callable[[], str]
    """Reads what the save is called in the game's list; ``""`` where saves have no titles."""
    next_path: Callable[[], Path]
    """Where the next copy goes: the game's next free slot, or a folder beside the save for a
    game with one save. ``ValueError`` when all are taken."""
    write: Callable[[Mapping[int, bool], str], Path]
    """Writes one with flags set (true) or cleared (false), by number, and with a title.
    Returns where it is. ``ValueError`` says what is wrong with a flag or the title."""
    longest_title: int
    """How many letters a title can have; 0 = saves of this game have none, so pass ``""``."""
    then: str = ""
    """What to do in the game to play it, in a sentence."""
    caution: str = ""
    """What the player should know before trusting it, in a sentence or two."""


@dataclass(frozen=True)
class StoryStage:
    """How far a game's story can be, as its flags have it: a point to bring a save to."""

    title: str
    about: str
    """What has happened by then, in a sentence or two."""
    flags: Mapping[int, bool]
    """The flags the story has turned on by then, or off again, with those of the stages
    before. Nothing is said of any other flag."""
    left_off: Mapping[int, str]
    """The flags it has turned on as well, but which are better left as they are, and why:
    with them, somebody no longer hands over what one needs to go on."""
    missing: tuple[str, ...] = ()
    """What the flags alone don't bring, in sentences."""
    playable: bool = True
    """Whether one can play on from there; false = only to see what people say by then."""
    optional: bool = False
    """Whether the story goes on without it: the stages after it don't include it."""


class PlacedSet:
    """Lines to choose from, and the things each stands for."""

    def __init__(
        self,
        entries: Iterable[PlacedEntry],
        read: Callable[[int], Sequence[Thing]],
        *,
        with_contents: bool = False,
        details: Optional[Sequence[str]] = None,
        screen: Optional["PictureSet"] = None,
        towns: Sequence[str] = (),
        talk: Optional[Callable[[], FlagTalk]] = None,
        stages: Sequence[StoryStage] = (),
    ) -> None:
        self.with_contents = with_contents
        """Whether what is in a line's things belongs to the line. A set of kinds lists it
        under its own kind instead."""
        self.details = details
        """The names all of its things' :attr:`Thing.details` have, when that's known without
        going through them."""
        self.screen = screen
        """The picture of the game a save keeps, as picture 0 of a set; ``None`` when there's
        none."""
        self.towns = tuple(towns)
        """The towns story flags belong to, in the order the story comes to them: the values
        of ``town`` in their :attr:`Thing.details`. Of a mod, first the mod's title, for the
        flags that are its own; and if it tells another story than the game, then only one
        more, for those that are left of the game's. Empty when titan doesn't know."""
        self.talk = talk
        """Reads what people say with each story flag off and on. Takes seconds; ``None``
        when titan can't tell."""
        self.stages = tuple(stages)
        """The stages of the story its flags can be brought to, in its order. Empty when titan
        doesn't know any."""
        self.entries: tuple[PlacedEntry, ...] = tuple(entries)
        self._by_index = {entry.index: entry for entry in self.entries}
        self._read = read

    def __len__(self) -> int:
        return len(self.entries)

    def __contains__(self, index: object) -> bool:
        return index in self._by_index

    def entry(self, index: int) -> PlacedEntry:
        """The line numbered *index*; ``IndexError`` when there is none."""
        try:
            return self._by_index[index]
        except KeyError:
            raise IndexError(f"there is no {index}") from None

    def read(self, index: int) -> Sequence[Thing]:
        """The things of line *index*: all of a kind, or the one container or egg."""
        self.entry(index)
        return self._read(index)


def _called(thing: Thing) -> str:
    return thing.name or f"#{thing.kind}"


def _within(holder: Thing) -> list[Thing]:
    """The contents of *holder*, saying what they're in and where that is. A step of what a
    person does has a place of its own, and so has what sets a flag."""
    name = _called(holder)
    inside = f"{holder.inside}, {name}" if holder.inside else name
    return [
        replace(
            t,
            inside=inside,
            place=t.place if t.role in ("step", "use") else holder.place,
        )
        for t in holder.contents
    ]


def walk(things: Iterable[Thing]) -> Iterator[Thing]:
    """*things* and all that is inside them, with :attr:`Thing.inside` and the place of the
    outermost filled in. What an egg brings isn't there yet, so it's left out."""
    stack = list(things)[::-1]
    while stack:
        thing = stack.pop()
        yield thing
        if thing.contents and thing.role != "egg":
            stack += reversed(_within(thing))


def by_kind(things: Iterable[Thing]) -> PlacedSet:
    """World objects: one line for each kind of thing, the kinds with a name first."""
    kinds: dict[int, list[Thing]] = {}
    for thing in walk(things):
        kinds.setdefault(thing.kind, []).append(thing)

    def line(kind: int) -> PlacedEntry:
        # Frames of one kind can be things of their own: all of Ultima VII's reagents are.
        names = [n for n, _ in Counter(t.name for t in kinds[kind]).most_common() if n]
        also = ", ".join(names[1:])
        name = names[0] if names else ""
        if also and kinds[kind][0].role == "egg":  # one shape for every sort of egg
            name, also = "egg", ", ".join(names)
        elif also:
            also = f"also {also}"
        return PlacedEntry(kind, name, len(kinds[kind]), also)

    lines = sorted(
        map(line, kinds), key=lambda e: (not e.name, e.name.casefold(), e.index)
    )
    return PlacedSet(lines, kinds.__getitem__)


def contents_text(things: Sequence[Thing], most: int = 6) -> str:
    """``"3 torch, gold, bag"``: what *things* are, the first *most* names of them."""
    names = Counter(map(_called, things))
    said = [f"{count} {name}" if count > 1 else name for name, count in names.items()]
    more = f", and {len(said) - most} more" if len(said) > most else ""
    return ", ".join(said[:most]) + more


def containers(things: Iterable[Thing]) -> PlacedSet:
    """Containers: a line for each, also for those inside others and the empty ones."""
    found: list[Thing] = []
    lines: list[PlacedEntry] = []
    # (thing, the line of the container it's in)
    stack: list[tuple[Thing, Optional[int]]] = [(t, None) for t in things][::-1]
    while stack:
        thing, holder = stack.pop()
        if thing.role == "egg":
            continue
        if thing.is_container:
            number = len(found)
            note = contents_text(thing.contents) or thing.note
            count = len(thing.contents)
            found.append(thing)
            lines.append(
                PlacedEntry(number, _called(thing), count, note, thing.place, holder)
            )
            stack += [(t, number) for t in reversed(_within(thing))]
    return PlacedSet(lines, lambda n: found[n : n + 1], with_contents=True)


def eggs(things: Iterable[Thing]) -> PlacedSet:
    """Eggs & triggers: a line for each, also for things that set something off."""
    found = [thing for thing in walk(things) if thing.role == "egg" or thing.does]
    lines = [
        PlacedEntry(
            number,
            _called(thing),
            len(thing.contents),
            thing.does or thing.note,
            thing.place,
        )
        for number, thing in enumerate(found)
    ]
    return PlacedSet(lines, lambda n: found[n : n + 1], with_contents=True)


def numbered(
    things: Iterable[tuple[int, Thing]],
    screen: Optional["PictureSet"] = None,
    towns: Sequence[str] = (),
    talk: Optional[Callable[[], FlagTalk]] = None,
    stages: Sequence[StoryStage] = (),
) -> PlacedSet:
    """NPCs, Schedules, Monsters, Saves, Flags, Object types and Places & zones: a line for
    each of *things*, by the number that comes with it. The rest as in :class:`PlacedSet`."""
    found = dict(things)
    lines = [
        PlacedEntry(
            number,
            _called(thing),
            len(thing.contents),
            thing.note,
            thing.place,
            value=thing.value,
        )
        for number, thing in found.items()
    ]
    return PlacedSet(
        lines,
        lambda number: [found[number]],
        with_contents=True,
        screen=screen,
        towns=towns,
        talk=talk,
        stages=stages,
    )


def place_text(place: Optional[tuple[float, float, float]]) -> str:
    """``"1040, 2203, 2"``; ``""`` for something that is nowhere."""
    return "" if place is None else ", ".join(f"{value:g}" for value in place)


def value_text(value: Optional[int]) -> str:
    """``"off"``, ``"on"`` or ``"3"``: what a flag is set to, ``""`` when that isn't known."""
    if value is None:
        return ""
    return {0: "off", 1: "on"}.get(value, str(value))


COLUMNS = (
    "entry",
    "row",
    "in_row",
    "kind",
    "name",
    "frame",
    "x",
    "y",
    "z",
    "inside",
    "note",
    "does",
)
"""What :func:`thing_rows` says of every thing; ``when``, in schedules, ``value``, of flags, and
:attr:`Thing.details` come after them."""


def thing_rows(placed: PlacedSet, indices: Iterable[int]) -> Iterator[dict[str, Any]]:
    """A row for each thing of the lines *indices*. In a set of containers or eggs, what is in
    each comes right after it, with the row of what holds it as ``in_row``; a container inside
    a chosen one isn't said twice."""
    chosen = list(dict.fromkeys(indices))
    there = set(chosen)
    row = 0
    for index in chosen:
        holder = placed.entry(index).part_of
        while holder is not None and holder not in there:
            holder = placed.entry(holder).part_of
        if holder is not None:
            continue
        stack: list[tuple[Thing, Optional[int]]] = [
            (t, None) for t in placed.read(index)
        ]
        stack.reverse()
        while stack:
            thing, in_row = stack.pop()
            x, y, z = thing.place or (None, None, None)
            yield {
                "entry": index,
                "row": row,
                "in_row": in_row,
                "kind": thing.kind,
                "name": thing.name,
                "frame": thing.frame,
                "x": x,
                "y": y,
                "z": z,
                "inside": thing.inside,
                "note": thing.note,
                "does": thing.does,
                **({"when": thing.when} if thing.when else {}),
                **({"value": thing.value} if thing.value is not None else {}),
                **{k: v for k, v in thing.details.items() if k not in COLUMNS},
            }
            if placed.with_contents:
                stack += [(t, row) for t in reversed(_within(thing))]
            row += 1


def export_placed(
    placed: PlacedSet,
    path: Path,
    indices: Optional[Iterable[int]] = None,
    *,
    json_format: bool = False,
) -> int:
    """Write the things of the lines *indices* (default: all) to *path* as a table, CSV or
    JSON. Returns how many things it has."""
    chosen = (
        [entry.index for entry in placed.entries] if indices is None else list(indices)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    if json_format:
        with open(path, "w", encoding="utf-8") as file:
            file.write("[")
            for row in thing_rows(placed, chosen):
                file.write(",\n " if count else "\n ")
                file.write(json.dumps(row, ensure_ascii=False))
                count += 1
            file.write("\n]\n")
        return count
    # A spreadsheet needs all of its columns at the top.
    more = dict.fromkeys(placed.details or ())
    if placed.details is None:
        for row in thing_rows(placed, chosen):
            more.update(dict.fromkeys(row))
    with open(path, "w", encoding="utf-8", newline="") as file:
        table = csv.DictWriter(file, list(dict.fromkeys((*COLUMNS, *more))))
        table.writeheader()
        for row in thing_rows(placed, chosen):
            table.writerow(row)
            count += 1
    return count
