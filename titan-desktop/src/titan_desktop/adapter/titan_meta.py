"""Ask titan which games and platforms it supports (``titan._meta``).

``titan._meta`` is plain data that loads without titan's command tree, so this
is cheap enough to call before the picker shows. It ships with every titan the
desktop supports (``titan_bridge.CONTRACT``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GameFacts:
    """What titan says about one game on one platform."""

    id: str  # titan's id, e.g. "u3nes"; equals config_section when there is one
    game: str  # groups platform versions, e.g. "u3"
    cli_group: str
    platform: str
    config_section: str | None
    game_option: str | None
    family: str = ""  # one card per family: titan's GameMeta.family, else game ("u7" for both parts)


def game_facts() -> tuple[GameFacts, ...]:
    """Every game titan supports.

    Empty when titan is missing or too old to have ``_meta``; every card then
    shows as unsupported, and ``titan_bridge`` tells the user why.
    """
    try:
        from titan import _meta
    except ImportError:
        return ()
    return tuple(
        GameFacts(
            id=m.id,
            game=m.game,
            cli_group=m.cli_group,
            platform=m.platform,
            config_section=m.config_section,
            game_option=m.game_option,
            family=m.family or m.game,
        )
        for m in _meta.GAMES
    )


@dataclass(frozen=True)
class SaveEntry:
    """One save titan found; pass ``slot`` back unchanged to a ``save`` parameter."""

    slot: str
    path: Path
    name: str  # in-game description, or ""
    modified: float


def list_saves(titan_id: str | None, config: dict) -> list[SaveEntry] | None:
    """Saves titan lists for one game, or ``None`` when titan has no save listing for it.

    ``[]`` means titan looked and found none.
    """
    from titan import _meta

    if not titan_id or not _meta.has_saves(titan_id):
        return None
    return [
        SaveEntry(slot=s.slot, path=Path(s.path), name=s.name, modified=s.modified)
        for s in _meta.list_saves(titan_id, config)
    ]


def path_kind(config_section: str, key: str) -> str | None:
    """What titan says a ``[<section>.paths]`` key names, or ``None`` if unknown.

    ``"install-file"``/``"install-dir"`` must exist; ``"working-dir"`` is extracted
    data in titan's data folder, so missing is normal; ``"save"``/``"save-dir"``
    are saves.
    """
    from titan import _meta

    return _meta.path_kind(config_section, key)
