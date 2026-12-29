"""Ultima II for DOS: ``titan u2``."""

from __future__ import annotations

__all__ = ["u2_app"]

import typer

from titan._cli_aliases import alias_group
from titan._cli_early import add_early_commands
from titan._cli_pictures import add_picture_commands

u2_app = typer.Typer(
    cls=alias_group({}),
    name="u2",
    help="Ultima II (DOS) — maps, tiles and pictures.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

add_early_commands(u2_app, "u2", graphics=("cga",))
add_picture_commands(u2_app, "u2")
