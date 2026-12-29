"""Ultima IV for DOS: ``titan u4``."""

from __future__ import annotations

__all__ = ["u4_app"]

import typer

from titan._cli_aliases import alias_group
from titan._cli_early import add_early_commands
from titan._cli_pictures import add_picture_commands

u4_app = typer.Typer(
    cls=alias_group({}),
    name="u4",
    help="Ultima IV (DOS) — maps, tiles, pictures and font.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

add_early_commands(u4_app, "u4")
add_picture_commands(u4_app, "u4")
