"""A game's story flags as the Flags page shows them: by town and person where titan knows
them, with what people say while one is off and once it is on (``titan.placed.FlagTalk``), and
what writes a copy of a save with others set (``titan.placed.FlagWriter``); and how far the story
can be brought with them (``titan.placed.StoryStage``)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from titan_desktop.adapter import placed as pl
from titan_desktop.adapter.screens import PlacedSet


@dataclass(frozen=True)
class Flag(pl.Line):
    town: str = ""
    person: str = ""  # the one it is about; "" = nobody, or titan can't tell
    portrait: str = ""  # "<number>/<frame>", or ""

    @property
    def section(self) -> str:
        """Whose heading in the list it is under; ``""`` = there are no headings."""
        return f"{self.town}\n{self.person}"


class Flags(pl.PlacedThings):
    """An opened set of flags: those of a town together, and in it those of a person."""

    entries: tuple[Flag, ...]

    def __init__(self, opened: Any) -> None:
        super().__init__(opened)
        self.towns: tuple[str, ...] = opened.towns
        self.stages: tuple[Any, ...] = (
            opened.stages
        )  # titan.placed.StoryStage, in the order of the story
        self.talk = (
            opened.talk
        )  # takes seconds; None = titan can't tell what people say
        self.grouped = any(flag.town or flag.person for flag in self.entries)
        self.valued = any(flag.value is not None for flag in self.entries)
        if self.grouped:
            towns = {town: n for n, town in enumerate(self.towns)}
            first: dict[str, int] = {}
            for flag in self.entries:
                first[flag.section] = min(
                    first.get(flag.section, flag.number), flag.number
                )
            self.entries = tuple(
                sorted(
                    self.entries,
                    key=lambda flag: (
                        towns.get(flag.town, len(towns)),
                        not flag.person,
                        first[flag.section],
                        flag.number,
                    ),
                )
            )
        self.by_number = {flag.number: flag for flag in self.entries}

    def _line(self, entry: Any, where: str, apart: bool) -> Flag:
        line, thing = super()._line(entry, where, apart), self.read(entry.index)[0]
        return Flag(
            **vars(line),
            town=str(thing.details.get("town", "")),
            person=str(thing.details.get("person", "")),
            portrait=face(thing.portrait),
        )

    @property
    def sections(self) -> dict[str, dict]:
        """The headings of the list by :attr:`Flag.section`: whose flags they are (``name``, ``""`` for
        nobody's), their ``portrait``, and the ``town``."""
        if not self.grouped:
            return {}
        return {
            flag.section: {
                "name": flag.person,
                "portrait": flag.portrait,
                "town": flag.town,
            }
            for flag in self.entries
        }


def face(portrait: tuple[int, int] | None) -> str:
    return "{}/{}".format(*portrait) if portrait else ""


def can_write(game_id: str) -> bool:
    """Whether titan can write a copy of the game's saves with flags changed."""
    from titan import _meta

    game = _meta.get_game(game_id)
    return game is not None and game.writes_flags


def open_set(item: PlacedSet) -> Flags:
    return Flags(item.open())


def preview(flags: Flags, flag: Flag, units: str) -> dict:
    """What the page shows of *flag*: what it is ``about``, its ``facts`` without what the page has
    a place of its own for, and the scripts that use it (``rows``, ``rowsTitle``)."""
    found = pl.preview(flags, flag, units)
    facts = {fact["name"]: fact["value"] for fact in found["facts"]}
    about = facts.pop("About", "")
    if flags.valued and facts.get("Now") in ("on", "off"):
        del facts["Now"]  # its switch, or the list, says so
    return {
        **found,
        "about": about,
        "portrait": flag.portrait,
        "facts": [{"name": name, "value": value} for name, value in facts.items()],
    }


def reactions(talk: Any, number: int) -> dict:
    """What people do with the flag *number* off and on (``titan.placed.Reaction``): ``lines``, what
    they say then (``who``, ``portrait``, ``note``, and as ``off`` and ``on`` what is said (``says``)
    and done (``does``)), and ``topics``, what one can ask them about only then (``who``, ``portrait``,
    ``note``, ``topics``, and whether that is with the flag ``on``)."""
    lines: list[dict] = []
    topics: dict[tuple[str, str, bool], dict] = {}
    for found in talk.reactions.get(number, ()) if talk else ():
        who = {
            "who": found.who,
            "portrait": face(found.portrait),
            "note": _circumstances(found),
        }
        if any(side.says or side.does for side in (found.off, found.on)):
            lines.append({**who, "off": _said(found.off), "on": _said(found.on)})
        for side, on in ((found.off, False), (found.on, True)):
            if side.topics:
                row = topics.setdefault(
                    (found.who, who["note"], on), {**who, "on": on, "topics": []}
                )
                row["topics"] += [
                    topic for topic in side.topics if topic not in row["topics"]
                ]
    return {
        "lines": lines,
        "topics": sorted(topics.values(), key=lambda row: not row["on"]),
    }


def _said(side: Any) -> dict:
    return {"says": side.says, "does": side.does[:1].upper() + side.does[1:]}


def _circumstances(reaction: Any) -> str:
    asked = f"asked about “{reaction.asked}”" if reaction.asked else ""
    when = f"if {reaction.when}" if reaction.when else ""
    return ", ".join(filter(None, [asked, when]))


def concerned(talk: Any, numbers: Iterable[int]) -> list[str]:
    """Who talks differently with the flags *numbers* switched."""
    return (
        list(
            dict.fromkeys(
                found.who
                for number in numbers
                for found in talk.reactions.get(number, ())
            )
        )
        if talk
        else []
    )


def brought_to(
    flags: Flags, changes: Mapping[int, bool], picked: Iterable[int], number: int
) -> tuple[dict[int, bool], tuple[int, ...]]:
    """What is switched once the story is brought to the stage *number*, when *changes* are and the
    stages *picked* have been chosen; and which are chosen then. An optional stage goes with any other;
    of the rest the last one counts, and what the one before it switched is taken back. What is on in the
    save stays on, unless the story itself turns it off."""
    picked = tuple(picked)
    chosen = tuple(
        sorted(
            {
                number,
                *(
                    n
                    for n in picked
                    if flags.stages[n].optional or flags.stages[number].optional
                ),
            }
        )
    )
    before = _flags_of(flags, picked)
    found = {n: on for n, on in changes.items() if n not in before}
    for n, on in _flags_of(flags, chosen).items():
        found.pop(n, None)
        if on != bool(flags.by_number[n].value):
            found[n] = on
    return found, chosen


def _flags_of(flags: Flags, picked: Iterable[int]) -> dict[int, bool]:
    return {
        n: on
        for stage in picked
        for n, on in flags.stages[stage].flags.items()
        if n in flags.by_number and flags.by_number[n].value is not None
    }


def stages(
    flags: Flags, changes: Mapping[int, bool], picked: Iterable[int]
) -> list[dict]:
    """The stages the story can be brought to: each one's ``title``, what has happened by then
    (``about``), whether one can play on from there (``playable``), whether the story goes on without it
    (``optional``), what is left off for one's own good (``leftOff``) and what flags don't bring
    (``missing``); and with *changes* switched, whether all its flags are so (``reached``) and how many
    choosing it would switch (``switches``)."""

    def now(number: int) -> bool:
        return changes.get(
            number, number in flags.by_number and bool(flags.by_number[number].value)
        )

    return [
        {
            "title": stage.title,
            "about": stage.about,
            "playable": stage.playable,
            "optional": stage.optional,
            "leftOff": [why for n, why in stage.left_off.items() if not now(n)],
            "missing": list(stage.missing),
            "reached": all(
                now(n) == on for n, on in _flags_of(flags, [number]).items()
            ),
            "switches": len(
                brought_to(flags, changes, picked, number)[0].items() ^ changes.items()
            ),
        }
        for number, stage in enumerate(flags.stages)
    ]


def copy_to_write(writer: Any) -> dict:
    """What the page asks before writing a copy of a save: the ``file`` it will be, a ``title`` to begin
    with, the ``longest`` one there can be (0 = saves of the game have none), what to know first
    (``caution``), and why there can't be a copy (``error``). Reads the save."""
    found = {
        "title": _changed(writer.title(), writer.longest_title),
        "longest": writer.longest_title,
        "caution": writer.caution,
        "file": "",
        "error": "",
    }
    try:
        return {**found, "file": writer.next_path().name}
    except ValueError as exc:
        return {**found, "error": str(exc)}


def _changed(title: str, longest: int) -> str:
    """A title that tells a copy from the save called *title*; ``""`` where there are no titles."""
    if not longest:
        return ""
    end = ", changed"
    return (
        title
        if title.endswith(end)
        else f"{title[: longest - len(end)].rstrip()}{end}"
        if title
        else "Changed"
    )


def write(writer: Any, changes: Mapping[int, bool], title: str) -> str:
    """Write a copy of the save with the flags in *changes* on or off; its path."""
    return str(writer.write(changes, title))
