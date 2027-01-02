"""Savage Empire's commands for what its files say in full: people, the state of a save, and
the instructions of the conversations."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Iterator, Optional

import typer

from titan._meta import meta
from titan.errors import InstallNotFoundError, exit_code
from titan.se.actor import parse_savage_actors
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.gamestate import SavageGameState
from titan.se.references import read_savage_dialogue, savage_people
from titan.u6.converse import format_instructions
from titan.u6.object import U6WorldObjects

__all__ = ["add_inspection_commands"]

GameDir = Annotated[
    Optional[str],
    typer.Option("-g", "--game-dir", help="SAVAGE folder or the one it is in"),
]
Save = Annotated[
    Optional[str],
    typer.Option("--save", help="SAVEGAME folder to read (default: a new game)"),
]


def _directory(path: Optional[str]) -> Path:
    if not path:
        raise InstallNotFoundError(
            "Pass --game-dir or set [se.game] base in titan.toml"
        )
    return resolve_savage_directory(path)


def _objlist(folder: Path, save: Optional[str]) -> bytes:
    if save:
        return U6WorldObjects.from_savegame(Path(save).expanduser()).objlist_tail
    return U6WorldObjects.from_directory(folder, profile=SE_PROFILE).objlist_tail


def _write(text: str, output: Optional[str]) -> None:
    if output is None:
        typer.echo(text)
        return
    path = Path(output).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
    typer.echo(f"Saved: {path}")


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except (OSError, ValueError) as error:
        typer.echo(f"ERROR: Savage Empire: {error}", err=True)
        raise typer.Exit(exit_code(error)) from error


def add_inspection_commands(app: typer.Typer) -> None:
    @app.command("actor-list")
    @meta(
        subject="npcs",
        action="view",
        results=("json",),
        params={"output": "output-file", "savegame": "save"},
    )
    def actor_list_cmd(
        gamedir: GameDir = None,
        savegame: Save = None,
        actor: Annotated[
            Optional[int],
            typer.Option(
                "--actor", min=0, max=255, help="Only this one (default: all in use)"
            ),
        ] = None,
        output: Annotated[
            Optional[str],
            typer.Option("-o", "--output", help="JSON file (default: the screen)"),
        ] = None,
    ) -> None:
        """Show people and creatures: where they are, their strengths and flags."""
        with _errors():
            folder = _directory(gamedir)
            objlist = _objlist(folder, savegame)
            names = {}
            if (folder / "TALK.LZC").is_file():
                names = savage_people(read_savage_dialogue(folder))
            party = SavageGameState.parse(objlist).party
            names.update({member.actor_id: member.name for member in party})
            shown = []
            for one in parse_savage_actors(objlist):
                if one.actor_id != actor and (actor is not None or not one.is_active):
                    continue
                one.name = names.get(one.actor_id, "")
                fields = asdict(one)
                del fields["magic"]  # flags here, which are in talk_flags
                shown.append(fields)
            _write(json.dumps(shown, indent=2, ensure_ascii=False), output)

    @app.command("gamestate-dump")
    @meta(
        subject="saves",
        action="view",
        results=("json",),
        params={"output": "output-file", "savegame": "save"},
    )
    def gamestate_dump_cmd(
        gamedir: GameDir = None,
        savegame: Save = None,
        output: Annotated[
            Optional[str],
            typer.Option("-o", "--output", help="JSON file (default: the screen)"),
        ] = None,
    ) -> None:
        """Show the party, the clock and the rest of what a save says of the game."""
        with _errors():
            objlist = _objlist(_directory(gamedir), savegame)
            state = SavageGameState.parse(objlist)
            fields = {**asdict(state), "game_time": state.clock.text()}
            _write(json.dumps(fields, indent=2, ensure_ascii=False), output)

    @app.command("converse-dump")
    @meta(
        subject="conversations",
        action="view",
        results=("text",),
        params={"output": "output-file"},
        advanced=True,
    )
    def converse_dump_cmd(
        gamedir: GameDir = None,
        item: Annotated[
            Optional[int],
            typer.Option("--item", min=0, help="Only this entry of TALK.LZC"),
        ] = None,
        output: Annotated[
            Optional[str],
            typer.Option("-o", "--output", help="Text file (default: the screen)"),
        ] = None,
    ) -> None:
        """Show the instructions of the conversations in TALK.LZC."""
        with _errors():
            talks = read_savage_dialogue(_directory(gamedir))
            if item is not None:
                talks = [talk for talk in talks if talk.item == item]
                if not talks:
                    raise ValueError(f"TALK.LZC has no conversation {item}")
            _write(
                "\n\n".join(
                    f"TALK.LZC item {talk.item}: {talk.name}\n"
                    + format_instructions(talk.instructions)
                    for talk in talks
                ),
                output,
            )
