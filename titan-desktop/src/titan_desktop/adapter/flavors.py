"""titan's flavors (``titan._meta.list_flavors``): the ways a game can be worked on.

A flavor is an install, the engine whose state and saves it uses, and its content
(a mod, a client). titan builds the list; the desktop only shows it and acts on
the one picked:

* jobs run with :func:`write_config` as their ``titan.toml``, so every input
  titan fills from the configured install comes from the flavor;
* :attr:`Flavor.args` go to the options a command has (``--game``, ``--mod``);
* :func:`saves` feeds ``save`` parameters when titan can read them.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from titan_desktop.adapter.titan_bridge import gone_text


@dataclass(frozen=True)
class Flavor:
    """One titan flavor, plus the titan object it came from."""

    game_id: str
    key: str
    title: str
    kind: str  # "install", "engine", "mod", "exult-game", "client"
    engine: str
    parent: str
    args: dict[str, str]
    notes: tuple[str, ...]
    saves_readable: bool
    default: bool
    root: str  # the install folder, or ""
    source: str  # where the install was found ("Steam", ...), or ""
    problems: dict[str, str] = field(default_factory=dict)
    titan: Any = field(default=None, repr=False, compare=False)

    @property
    def overlays(self) -> bool:
        """Whether the flavor changes the user's titan.toml (jobs then need
        :func:`write_config`); the configured install's flavor doesn't."""
        return bool(self.titan is not None and self.titan.config)

    @property
    def ident(self) -> str:
        """Unique across a card's games: ``"u7si/mod:sifixes"``."""
        return f"{self.game_id}/{self.key}"

    def to_qml(self) -> dict:
        return {
            "id": self.ident,
            "gameId": self.game_id,
            "key": self.key,
            "title": self.title,
            "kind": self.kind,
            "engine": self.engine,
            "parent": f"{self.game_id}/{self.parent}" if self.parent else "",
            "notes": list(self.notes),
            "savesReadable": self.saves_readable,
            "default": self.default,
            "root": self.root,
            "source": self.source,
            "problems": len(self.problems.keys() - {"root"}),
            "gone": gone_text(self.problems),
        }


def _wrap(flavor: Any) -> Flavor:
    install = flavor.install
    source = install.source.label if install is not None and install.source else ""
    return Flavor(
        game_id=flavor.game_id,
        key=flavor.key,
        title=flavor.title,
        kind=flavor.kind,
        engine=flavor.engine,
        parent=flavor.parent,
        args=dict(flavor.args),
        notes=tuple(flavor.notes),
        saves_readable=flavor.saves_readable,
        default=flavor.default,
        root=str(install.root) if install is not None else "",
        source=source,
        problems=dict(install.problems) if install is not None else {},
        titan=flavor,
    )


def bare(game_id: str) -> Flavor | None:
    """What titan lists maps for in a game that needs no install; None for any other game."""
    from titan import _meta

    meta = _meta.get_game(game_id)
    return (
        _wrap(_meta.bare_flavor(game_id))
        if meta is not None and meta.config_section is None
        else None
    )


def list_flavors(titan_ids: Iterable[str], config: dict) -> list[Flavor]:
    """Every flavor of the given titan games, in titan's order, game by game."""
    from titan import _meta

    found: list[Flavor] = []
    for game_id in titan_ids:
        if _meta.get_game(game_id) is None:
            continue
        found.extend(_wrap(flavor) for flavor in _meta.list_flavors(game_id, config))
    return found


@dataclass(frozen=True)
class Unlisted:
    """One of a card's games that has no flavor: it needs no install, or titan knows of none."""

    game_id: str
    free: bool  # it needs no install
    folder: str = ""  # an install titan sees in a usual folder, for the user to confirm; "" = none


def list_unlisted(
    titan_ids: Iterable[str], found: Iterable[Flavor], config: dict
) -> list[Unlisted]:
    """The given titan games that have none of the flavors *found*. Looks in the usual folders,
    so call it off the UI thread."""
    from titan import _meta
    from titan.errors import TitanError

    listed = {flavor.game_id for flavor in found}
    games: list[Unlisted] = []
    for game_id in titan_ids:
        meta = _meta.get_game(game_id)
        if meta is None or game_id in listed:
            continue
        folder = ""
        if meta.config_section is not None:
            try:
                folder = next(
                    (
                        str(i.root)
                        for i in _meta.find_installs(game_id, config)
                        if i.valid
                    ),
                    "",
                )
            except (OSError, TitanError):
                pass  # an unreadable launcher record: the setup dialog says more
        games.append(Unlisted(game_id, meta.config_section is None, folder))
    return games


_INSTALLS = ("install", "client")  # flavors that are an install and nothing more


def same_flavor(flavor: Flavor, found: Iterable[Flavor]) -> Flavor | None:
    """*flavor* in a newer list from titan, or None when it's gone.

    An install's key changes when titan.toml starts or stops naming it (``steam:39190``
    becomes ``configured`` after ``titan setup``), so one that isn't listed by its key is
    looked for by its folder.
    """
    found = list(found)
    for other in found:
        if other.ident == flavor.ident:
            return other
    if flavor.kind not in _INSTALLS or not flavor.root:
        return None
    here = [
        other
        for other in found
        if other.game_id == flavor.game_id
        and other.kind in _INSTALLS
        and other.root
        and Path(other.root) == Path(flavor.root)
    ]
    return here[0] if len(here) == 1 else None


def config_section(flavor: Flavor) -> str:
    """The flavor's game's titan.toml section (``"u7si"``)."""
    from titan import _meta

    meta = _meta.get_game(flavor.game_id)
    return (meta.config_section if meta else None) or flavor.game_id


def flavor_config(flavor: Flavor, config: dict) -> dict:
    """The user's config with *flavor* laid over it (titan's ``flavor_config``)."""
    from titan import _meta

    return _meta.flavor_config(flavor.titan, config)


def write_config(flavor: Flavor, config: dict, folder: Path) -> Path:
    """Write the flavor's ``titan.toml`` into *folder* and return it.

    Named by its content, so a flavor reuses its file until the config changes.
    """
    import tomli_w

    text = tomli_w.dumps(_plain(flavor_config(flavor, config)))
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    path = folder / f"flavor-{digest}.toml"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    return path


def _plain(value: Any) -> Any:
    """TOML-writable copy: paths as text, mappings as dicts."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, Path):
        return value.as_posix()
    return value


@dataclass(frozen=True)
class SaveChoice:
    slot: str  # pass unchanged to a save parameter
    name: str
    file: str
    path: str = ""

    def to_qml(self) -> dict:
        return {
            "slot": self.slot,
            "name": self.name,
            "file": self.file,
            "path": self.path,
        }


def saves(flavor: Flavor, config: dict) -> list[SaveChoice]:
    """The flavor's saves for ``save`` parameters; ``[]`` when titan can't read them."""
    from titan import _meta

    if not flavor.saves_readable:
        return []
    return [
        SaveChoice(s.slot, s.name, Path(s.path).name, str(s.path))
        for s in _meta.flavor_saves(flavor.titan, config)
    ]
