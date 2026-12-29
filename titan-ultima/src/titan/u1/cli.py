"""Ultima I for DOS: ``titan u1``."""

from __future__ import annotations

__all__ = ["u1_app"]

import typer

from titan._cli_aliases import alias_group
from titan._cli_early import add_early_commands
from titan._cli_pictures import add_picture_commands

u1_app = typer.Typer(
    cls=alias_group({}),
    name="u1",
    help="Ultima I (DOS) — maps, tiles and pictures.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

add_early_commands(u1_app, "u1")
add_picture_commands(u1_app, "u1")
