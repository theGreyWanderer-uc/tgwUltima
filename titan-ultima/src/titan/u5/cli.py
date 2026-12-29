"""Ultima V for DOS: ``titan u5``."""

from __future__ import annotations

__all__ = ["u5_app"]

import typer

from titan._cli_aliases import alias_group
from titan._cli_early import add_early_commands
from titan._cli_pictures import add_picture_commands

u5_app = typer.Typer(
    cls=alias_group({}),
    name="u5",
    help="Ultima V (DOS) — maps, tiles, pictures and fonts.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

add_early_commands(u5_app, "u5", hours=True)
add_picture_commands(u5_app, "u5")
