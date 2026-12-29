"""``objectset-list``/``-export``, ``containerset-list``/``-export``,
``eggset-list``/``-export``, ``npcset-list``/``-export``, ``scheduleset-list``/``-export``,
``monsterset-list``/``-export``, ``saveset-list``/``-export``,
``flagset-list``/``-export``, ``typeset-list``/``-export`` and
``placeset-list``/``-export``: the same commands in every game's group.

A game's group adds them with :func:`add_placed_commands`; which maps the game has and what is
on them comes from its ``placed_list`` module, who is in it from its ``people_list``, what its
saves say and which flags it has from its ``story_list``, what its things are from its
``type_list`` and its places from its ``place_list`` (:func:`titan._meta.list_placed` asks them
all), and writing it from :mod:`titan.placed`.
"""

# No ``from __future__ import annotations``: the options' texts depend on what a command is
# about, and typer couldn't look up annotations that name a function's own variables.

__all__ = ["add_placed_commands", "find_save"]

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Iterable, Literal, Optional

import typer

from titan._cli_aliases import TextOrJson, without_options
from titan._cli_archives import flavor_for
from titan._config import DEFAULT_OUTPUT, export_output
from titan._meta import (
    PLACED_COMMANDS,
    Flavor,
    PlacedSetInfo,
    get_game,
    has_placed,
    list_placed,
    meta,
)
from titan.archives import parse_entries
from titan.errors import InstallNotFoundError
from titan.placed import (
    COLUMNS,
    PlacedSet,
    Reaction,
    export_placed,
    place_text,
    thing_rows,
    value_text,
)


@dataclass(frozen=True)
class _Kind:
    """The words of one subject's commands."""

    subject: str
    option: str
    """The option that takes lines' numbers."""
    things: str
    """What a map's set holds."""
    lists: str
    """What the list command shows of a map."""
    writes: str
    """What the export command writes."""
    sets: str = "maps"
    """What a game has several of."""
    each: str = "map"
    """What one of them is called."""
    saves: bool = True
    """Whether they can be as they are in a save, given with ``--save``."""

    @property
    def export(self) -> str:
        return PLACED_COMMANDS[self.subject]

    @property
    def list(self) -> str:
        return self.export.replace("-export", "-list")


_KINDS = (
    _Kind(
        "objects",
        "--objects",
        "objects",
        "the kinds of objects on one with how many there are, or where each of some kinds is",
        "where the objects of a map are, also those inside others: all kinds, or those",
    ),
    _Kind(
        "containers",
        "--containers",
        "containers",
        "the containers on one, or all that is in some of them",
        "a map's containers with all that is in them: all, or those",
    ),
    _Kind(
        "eggs",
        "--eggs",
        "eggs and triggers",
        "the eggs and triggers on one, or all that is known of some",
        "a map's eggs and triggers with what they do: all, or those",
    ),
    _Kind(
        "npcs",
        "--npcs",
        "people",
        "who is in one, or all that is known of some of them and what they carry",
        "a set of people with all that is known of them and what they carry: all, or those",
        sets="sets of people",
        each="set",
    ),
    _Kind(
        "schedules",
        "--npcs",
        "schedules",
        "whose days are in one, or what some of them do when and where",
        "what people do when and where: all of a set, or those",
        sets="sets of schedules",
        each="set",
    ),
    _Kind(
        "monsters",
        "--monsters",
        "monsters",
        "the monsters in one, or all that is known of some and what they may carry",
        "a set of monsters with all that is known of them and what they may carry: all, or "
        "those",
        sets="sets of monsters",
        each="set",
        saves=False,
    ),
    _Kind(
        "saves",
        "--parts",
        "saves",
        "the game's day, who is in the party and what else titan can say of one, or all of "
        "that for some of its lines",
        "what a save says of the game and its party, with what they carry: all lines, or those",
        sets="saves",
        each="save",
        saves=False,
    ),
    _Kind(
        "flags",
        "--flags",
        "flags",
        "what each flag in one is set to, or where the game sets and checks some of them "
        "and what people say with each off and on",
        "the flags of a set, with where the game sets and checks each: all, or those",
        sets="sets of story flags",
        each="set",
    ),
    _Kind(
        "types",
        "--types",
        "object types",
        "what kinds of things are in one, or all that is known of some",
        "a set of object types with all that is known of them: all, or those",
        sets="sets of object types",
        each="set",
        saves=False,
    ),
    _Kind(
        "places",
        "--places",
        "places",
        "the places in one, or all that is known of some",
        "a set of places with where they are and all that is known of them: all, or those",
        sets="sets of places",
        each="set",
        saves=False,
    ),
)


def _find(flavor: Flavor, kind: _Kind, name: str, save: Optional[str]) -> PlacedSetInfo:
    """The map or set called *name*, by its key or its title; a save also by its file."""
    maps = list_placed(flavor, subject=kind.subject, save=save)
    for info in maps:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    if kind.subject == "saves":
        for info in maps:
            if name.casefold() == info.path.name.casefold():
                return info
        if Path(name).expanduser().exists():
            return list_placed(flavor, subject=kind.subject, save=name)[0]
        if not maps:
            raise InstallNotFoundError("the game has no saves titan can find")
    if not maps:
        raise InstallNotFoundError(
            f"the files with the game's {kind.things} weren't found"
        )
    known = ", ".join(info.key for info in maps[:12])
    more = ", ..." if len(maps) > 12 else ""
    raise typer.BadParameter(f"no {kind.each} called {name!r} (there is {known}{more})")


def find_save(flavor: Flavor, name: str) -> Path:
    """The save called *name*: its path, its file's name or its title, as saveset-list
    shows them."""
    saves = next(kind for kind in _KINDS if kind.subject == "saves")
    return _find(flavor, saves, name, None).path


def _facts(info: PlacedSetInfo) -> dict[str, Any]:
    return {
        "key": info.key,
        "title": info.title,
        "units": info.units,
        "notes": list(info.notes),
    }


def _chosen(placed: PlacedSet, info: PlacedSetInfo, args: SimpleNamespace) -> list[int]:
    """The lines ``args.numbers`` names; all of them when it names none."""
    if args.numbers is None:
        return [entry.index for entry in placed.entries]
    option = args.kind.option
    try:
        indices = parse_entries(args.numbers)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint=option) from error
    there = [index for index in indices if index in placed]
    if not there:
        raise typer.BadParameter(
            f"{info.title}: there is no {info.noun} {args.numbers}", param_hint=option
        )
    return there


def cmd_placed_list(args: SimpleNamespace) -> int:
    """List a game's maps or sets, what is in one, or all that is known of some of it."""
    kind = args.kind
    flavor = flavor_for(args.game_id, args.mod)
    if args.placed_map is None:
        maps = list_placed(flavor, subject=kind.subject, save=args.save)
        if args.json_output:
            print(json.dumps([_facts(info) for info in maps], indent=2))
            return 0
        if not maps and kind.subject == "saves":
            print("The game has no saves titan can find.")
            return 0
        width = max((len(info.key) for info in maps), default=3)
        print(f"{kind.each.capitalize():<{width}}  Is")
        for info in maps:
            print(f"{info.key:<{width}}  {'; '.join((info.title, *info.notes))}")
        return 0
    info = _find(flavor, kind, args.placed_map, args.save)
    placed = info.open()
    chosen = _chosen(placed, info, args)
    if args.numbers is not None:
        rows = list(thing_rows(placed, chosen))
        talk = placed.talk() if placed.talk else None
        if args.json_output:
            said = {}
            if talk:
                said["reactions"] = {
                    number: [
                        asdict(reaction) for reaction in talk.reactions.get(number, ())
                    ]
                    for number in chosen
                }
            print(json.dumps({**_facts(info), "things": rows, **said}, indent=2))
            return 0
        if kind.each == "map" or any(row["x"] is not None for row in rows):
            print(f"{info.title} \N{EM DASH} places in {info.units}")
        else:
            print(info.title)
        depth: dict[tuple[int, int], int] = {}
        for row, after in zip(rows, [*rows[1:], None]):
            if kind.subject != "schedules" or row["in_row"] is None:
                if kind.subject == "flags":
                    _print_flag(row)
                    if talk and (after is None or after["in_row"] is None):
                        _print_reactions(talk.reactions.get(row["entry"], ()))
                else:
                    _print_row(row, kind.each != "map")
                continue
            deep = depth.get((row["entry"], row["in_row"]), 0) + 1
            depth[row["entry"], row["row"]] = deep
            _print_step(row, deep)
        return 0
    if args.json_output:
        lines = [
            {
                "index": entry.index,
                "name": entry.name,
                "count": entry.count,
                "note": entry.note,
                "place": entry.place,
                "part_of": entry.part_of,
                **({"value": entry.value} if kind.subject == "flags" else {}),
                **({"map": _map_of(placed, entry.index)} if kind.each != "map" else {}),
            }
            for entry in placed.entries
        ]
        print(json.dumps({**_facts(info), "lines": lines}, indent=2))
        return 0
    noun = f"{info.noun}s" if len(placed) != 1 else info.noun
    if info.noun == "person" and len(placed) != 1:
        noun = "people"
    if kind.subject == "objects":
        total = sum(entry.count for entry in placed.entries)
        print(f"{info.title} \N{EM DASH} {total:,} objects of {len(placed):,} kinds")
        print(f"{'Kind':>7}  {'Count':>7}  Name")
        for entry in placed.entries:
            note = f"  ({entry.note})" if entry.note else ""
            print(f"{entry.index:>7}  {entry.count:>7}  {entry.name}{note}".rstrip())
        return 0
    if kind.subject == "flags":
        on = sum(1 for entry in placed.entries if entry.value)
        known = any(entry.value is not None for entry in placed.entries)
        said = f", {on:,} on" if known else ""
        print(f"{info.title} \N{EM DASH} {len(placed):,} {noun}{said}")
        print(f"{'Number':>7}  {'Now':<5}  Name")
        for entry in placed.entries:
            print(
                f"{entry.index:>7}  {value_text(entry.value) or '-':<5}  {entry.name}".rstrip()
            )
        return 0
    if kind.each != "map":
        print(f"{info.title} \N{EM DASH} {len(placed):,} {noun}")
        if kind.subject == "saves":
            for row in thing_rows(placed, [0]):
                for key, value in row.items():
                    if key not in COLUMNS and row["in_row"] is None:
                        print(f"  {key.replace('_', ' ')}: {value}")
        print(f"{'Number':>7}  Name")
        for entry in placed.entries:
            note = f": {entry.note}" if entry.note else ""
            where = ", ".join(
                filter(None, (_map_of(placed, entry.index), place_text(entry.place)))
            )
            print(
                f"{entry.index:>7}  {entry.name}{note}"
                + (f" ({where})" if where else "")
            )
        return 0
    print(f"{info.title} \N{EM DASH} {len(placed):,} {noun}, places in {info.units}")
    print(f"{'Number':>7}  {'Place':<20}  Name")
    for entry in placed.entries:
        place = place_text(entry.place) or "-"
        note = f": {entry.note}" if entry.note else ""
        print(f"{entry.index:>7}  {place:<20}  {entry.name}{note}")
    return 0


def _map_of(placed: PlacedSet, index: int) -> str:
    """What the map is called that somebody is on, if anything says so."""
    return next((str(t.details.get("map", "")) for t in placed.read(index)), "")


def _print_row(row: dict[str, Any], somebody: bool) -> None:
    """One thing of :func:`titan.placed.thing_rows` as text: *somebody* with what they carry,
    or something on a map."""
    name = row["name"] or f"#{row['kind']}"
    frame = "" if row["frame"] is None else f" (frame {row['frame']})"
    said = "; ".join(filter(None, (row["note"], row["does"])))
    note = f": {said}" if said else ""
    if row["in_row"] is not None:
        print(f"  in {row['inside']}: {name}{frame}{note}")
        return
    place = None if row["x"] is None else (row["x"], row["y"], row["z"])
    held = f" in {row['inside']}" if row["inside"] else ""
    if somebody:
        at = f" ({place_text(place)})" if place else ""
        print(f"{name}{note}{at}")
    else:
        print(f"{place_text(place) or '-':<20}  {name}{frame}{held}{note}")
    more = {k: v for k, v in row.items() if k not in COLUMNS}
    if more:
        print("    " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in more.items()))


def _print_flag(row: dict[str, Any]) -> None:
    """A flag, or a place that sets or checks it."""
    more = {k: v for k, v in row.items() if k not in (*COLUMNS, "value")}
    if row["in_row"] is None:
        name = f"  {row['name']}" if row["name"] else ""
        print(f"{row['entry']}  {value_text(row.get('value')) or '-'}{name}")
        said = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in more.items())
    else:
        place = None if row["x"] is None else (row["x"], row["y"], row["z"])
        said = "; ".join(
            filter(
                None,
                (
                    row["does"],
                    row["note"],
                    *(f"{k.replace('_', ' ')} {v}" for k, v in more.items()),
                    f"at {place_text(place)}" if place else "",
                ),
            )
        )
        said = f"{row['name']}: {said}" if said else row["name"]
    if said:
        print(f"    {said}")


def _print_reactions(reactions: Iterable[Reaction]) -> None:
    """What people say with a flag off, and on."""
    for reaction in reactions:
        asked = f', asked about "{reaction.asked}"' if reaction.asked else ""
        when = f", if {reaction.when}" if reaction.when else ""
        print(f"    {reaction.who}{asked}{when}:")
        for name, side in (("off", reaction.off), ("on", reaction.on)):
            topics = ", ".join(side.topics)
            said = [side.says or side.does, f"[topics: {topics}]" if topics else ""]
            print(f"        {name:<4} {' '.join(filter(None, said)) or '-'}")


def _print_step(row: dict[str, Any], deep: int) -> None:
    """What somebody does from some time on, or for a while."""
    place = None if row["x"] is None else (row["x"], row["y"], row["z"])
    more = {k: v for k, v in row.items() if k not in (*COLUMNS, "when", "map")}
    said = [
        *filter(None, (str(row.get("map", "")), place_text(place))),
        *(f"{k.replace('_', ' ')} {v}" for k, v in more.items()),
    ]
    when = f"{row['when']}  " if row.get("when") else ""
    print(
        "  " * deep + f"{when}{row['name']}" + (f" ({', '.join(said)})" if said else "")
    )


def cmd_placed_export(args: SimpleNamespace) -> int:
    """Write what is on a map, in a set of people, monsters or flags, or in a save, as a
    table."""
    kind = args.kind
    flavor = flavor_for(args.game_id, args.mod)
    info = _find(flavor, kind, args.placed_map, args.save)
    placed = info.open()
    chosen = _chosen(placed, info, args)
    game = get_game(args.game_id)
    # A mod's maps, and each of Ultima VII's two games', have a folder of their own.
    own = [flavor.args[name] for name in ("game", "mod") if flavor.args.get(name)]
    if args.save:
        own.append(re.sub(r"[^\w.-]+", "_", Path(args.save).name))
    folder = "/".join((kind.export, *own))
    # A save's key is its slot, a number in some games, or its path.
    name = info.path.name if kind.subject == "saves" else info.key
    stem = re.sub(r"[^\w.-]+", "_", name)
    extension = "json" if args.json_output else "csv"
    path = Path(
        export_output(
            args.output,
            game.cli_group if game else args.game_id,
            folder,
            f"{stem}.{extension}",
        )
    )
    count = export_placed(placed, path, chosen, json_format=args.json_output)
    things = ("row" if kind.each != "map" else "thing") + ("" if count == 1 else "s")
    of = "of" if kind.each != "map" else "on"
    print(f"Exported {count:,} {things} {of} {info.title} -> {path}")
    return 0


def add_placed_commands(app: typer.Typer, *game_ids: str) -> None:
    """Add the commands for what is on the maps of *app*'s group, for its people and monsters,
    for its saves and flags, and for its kinds of things and its places: one game, or Ultima
    VII's two, told apart with ``--game``."""
    game = get_game(game_ids[0])
    kinds = [kind for kind in _KINDS if has_placed(game_ids[0], kind.subject)]
    assert game is not None and kinds, f"{game_ids[0]} lists nothing on its maps"
    for kind in kinds:
        _add(app, kind, game_ids, bool(game.saves) and kind.saves)


def _add(
    app: typer.Typer, kind: _Kind, game_ids: tuple[str, ...], has_saves: bool
) -> None:
    argument = typer.Argument(
        metavar=kind.each.upper(), help=f"The {kind.each}, as {kind.list} names it"
    )
    ListMap = Annotated[Optional[str], argument]
    ExportMap = Annotated[str, argument]
    Numbers = Annotated[
        Optional[str],
        typer.Option(kind.option, help="Their numbers, e.g. 3,7-9 (default: all)"),
    ]
    Save = Annotated[
        Optional[str],
        typer.Option(
            "--save", help="As it is in this save (default: as a new game starts)"
        ),
    ]
    Output = Annotated[
        TextOrJson,
        typer.Option("--format", help="Output format: text (default) or json"),
    ]
    Table = Annotated[
        Literal["csv", "json"],
        typer.Option("--format", help="A table for spreadsheets (csv), or json"),
    ]
    File = Annotated[
        Optional[str],
        typer.Option("-o", "--output", help="Output file" + DEFAULT_OUTPUT),
    ]
    Game = Annotated[
        Literal["bg", "si"],
        typer.Option("--game", help="Black Gate (bg) or Serpent Isle (si)"),
    ]
    Mod = Annotated[
        Optional[str], typer.Option("--mod", help="Mod or Exult game to use (see mods)")
    ]
    two = len(game_ids) > 1
    more = {"mod": "mod"} if two else {}
    if kind.subject == "saves":
        more["placed_map"] = "save"
    left_out = set() if two else {"game", "mod"}
    if has_saves:
        more["save"] = "save"
    else:
        left_out.add("save")

    def game_id(game: str) -> str:
        return f"u7{game}" if two else game_ids[0]

    def list_cmd(
        placed_map: ListMap = None,
        numbers: Numbers = None,
        save: Save = None,
        game: Game = "bg",
        mod: Mod = None,
        output_format: Output = TextOrJson.text,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            placed_map=placed_map,
            numbers=numbers,
            save=save,
            json_output=output_format is TextOrJson.json,
        )
        raise SystemExit(cmd_placed_list(args))

    def export_cmd(
        placed_map: ExportMap,
        numbers: Numbers = None,
        save: Save = None,
        game: Game = "bg",
        mod: Mod = None,
        output_format: Table = "csv",
        output: File = None,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            placed_map=placed_map,
            numbers=numbers,
            save=save,
            json_output=output_format == "json",
            output=output,
        )
        raise SystemExit(cmd_placed_export(args))

    app.command(kind.list, help=f"List the game's {kind.sets}, {kind.lists}.")(
        meta(
            subject=kind.subject,
            action="view",
            results=("text", "json"),
            params={"output_format": "format", **more},
        )(without_options(list_cmd, left_out))
    )
    app.command(
        kind.export,
        help=f"Export {kind.writes} {kind.option} names.",
    )(
        meta(
            subject=kind.subject,
            action="export",
            results=("table",),
            params={"output": "output-file", "output_format": "format", **more},
        )(without_options(export_cmd, left_out))
    )
