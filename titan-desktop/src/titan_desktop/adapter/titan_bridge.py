"""Ask titan what it knows: its version, its config file, and each game's install.

Only light titan modules are imported here (``titan._version``, ``titan._config``)
so the game picker can show status instantly; the heavy CLI tree loads elsewhere,
in the background.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from titan_desktop.adapter.titan_meta import path_kind
from titan_desktop.catalog import Game

CONTRACT = 59
"""The ``titan._meta.CONTRACT`` the desktop needs. Raise it when adopting a newer
entry in titan's ``reference/desktop-impact-log.md``; a dev titan carries it before
any release. Everything the contract covers is used directly, with no ``hasattr``."""


class TitanMissing(RuntimeError):
    """The running interpreter has no titan-ultima, or one older than ``CONTRACT``."""


class ConfigUnreadable(RuntimeError):
    """titan can't use its titan.toml at all: not TOML, or an entry of the wrong kind.
    Says which, and what to do about it, in titan's words."""

    def __init__(self, message: str, file: Path | None) -> None:
        super().__init__(message)
        self.file = file


def titan_contract() -> int:
    """The running titan's front-end contract; 0 for releases up to 0.8.0, which predate it."""
    try:
        from titan import _meta
    except ImportError:  # older than 0.8.0: no _meta at all
        return 0
    return int(getattr(_meta, "CONTRACT", 0))


def _titan():
    try:
        import titan._config as config
        from titan._version import TITAN_VERSION
    except ImportError as exc:  # pragma: no cover - env problem, surfaced in UI
        raise TitanMissing(
            "titan-ultima is not installed in this Python environment "
            f"({sys.executable}). Activate the 'titanDev' conda env."
        ) from exc
    have = titan_contract()
    if have < CONTRACT:
        raise TitanMissing(
            f"titan {TITAN_VERSION} is too old: it has front-end contract {have}, "
            f"titan-desktop needs {CONTRACT}. Run the desktop with a newer titan "
            "(the 'titanDev' env's editable build)."
        )
    return config


def titan_version() -> str:
    try:
        from titan._version import TITAN_VERSION
    except ImportError:
        return ""
    return TITAN_VERSION


def release_info() -> tuple[str, str]:
    """``(state, latest)`` for the running titan vs PyPI.

    *state* is ``"current"``, ``"outdated"`` or ``""`` (unknown); *latest* is the
    newest release, or ``""``. titan does the asking (``titan._version.latest_release``):
    one cached request a day, nothing when offline or ``TITAN_NO_UPDATE_CHECK`` is
    set. Slow on a cold cache (up to titan's 3 s timeout): call it off the UI thread.
    """
    from titan._version import TITAN_VERSION, is_newer, latest_release

    latest = latest_release()
    if latest is None:
        return "", ""
    return ("outdated" if is_newer(latest, TITAN_VERSION) else "current"), latest


def is_dev_build() -> bool:
    """titan runs from an editable install or a source tree, not a release wheel."""
    from titan._version import is_dev_build as titan_is_dev

    return titan_is_dev()


def titan_location() -> str:
    """Where titan is imported from -- tells a dev (editable) build from a release."""
    try:
        import titan
    except ImportError:
        return ""
    return str(Path(titan.__file__).parent)


@dataclass
class TitanConfig:
    path: Path | None  # the titan.toml titan resolved, or None
    data: dict = field(default_factory=dict)


def load_config(explicit: str | None = None) -> TitanConfig:
    """Load titan.toml with titan's path expansion.

    The desktop's working folder is wherever it was launched from, so it doesn't
    let a ``titan.toml`` there win, as the CLI does: an explicit path, else titan's
    user config, else titan's search order (only when there's no user config).
    Raises :class:`ConfigUnreadable` for a file titan can't use.
    """
    config = _titan()
    from titan.errors import ConfigFileError

    if explicit:
        path: Path | None = Path(explicit).expanduser()
    else:
        user = Path(config.user_config_path())
        path = user if user.is_file() else config.find_config()
    try:
        data = config.load_config(str(path) if path else None)
    except ConfigFileError as exc:
        raise ConfigUnreadable(f"{exc}\n{exc.hint}", path) from exc
    return TitanConfig(path=path if path and path.exists() else None, data=data)


@dataclass
class ConfigIssue:
    """titan's ``_config_health.ConfigIssue``, as the desktop shows it."""

    kind: str
    severity: str
    title: str
    message: str
    file: str
    fix: str
    fixable: bool
    key: str
    setup: bool = False  # setting the game up again puts it right
    game_id: str = ""  # titan's id of the game it is about, if any

    def to_qml(self) -> dict:
        return dict(self.__dict__)


def config_issues(explicit: str | None = None) -> list[ConfigIssue]:
    """titan's report on its config's drift (titan._config_health); changes nothing."""
    from titan._config_health import config_report

    return [
        ConfigIssue(
            i.kind,
            i.severity,
            i.title,
            i.message,
            str(i.file or ""),
            i.fix,
            i.fixable,
            i.key,
            setup=i.action == "setup",
            game_id=i.game_id,
        )
        for i in config_report(explicit)
    ]


def fix_config(keys: list[str], explicit: str | None = None) -> list[str]:
    """Let titan apply its fixes for the issues with these *keys*; what it did, in words."""
    from titan._config_health import config_report, fix_config as titan_fix

    wanted = set(keys)
    return titan_fix([i for i in config_report(explicit) if i.key in wanted], explicit)


def export_folder(group: str, command: str) -> str:
    """Where titan writes *command*'s output when none is given (titan's export folder),
    or the game's exports folder when that one doesn't exist yet."""
    config = _titan()
    folder = Path(config.export_dir(group, command))
    return str(folder if folder.is_dir() else Path(config.export_dir(group)))


def default_config_target() -> Path:
    """Where ``titan setup`` should write when titan has no config yet.

    titan's own user-level location, so titan finds it again from any working
    directory (``titan setup`` alone writes to the current directory).
    """
    return Path(_titan().user_config_path())


@dataclass
class ResourcePath:
    key: str
    path: str  # where titan looks; "" when titan has no path for it
    exists: bool  # present and usable
    kind: str = (
        ""  # titan's path kind ("install-file", "working-dir", ...); "" = unknown
    )
    required: bool = (
        True  # whether a problem here breaks the install (install files only)
    )
    state: str = "ok"  # "ok" | "not-found" | "not-extracted" | "invalid"
    detail: str = ""  # titan's problem text, as titan wrote it
    detected: bool = False  # titan found it in the install; titan.toml doesn't set it


# titan: only install files and folders must exist. Saves may not exist yet, and a
# working folder is created by a command. An unknown kind ("") counts as an install path.
_OPTIONAL_KINDS = frozenset({"save", "save-dir", "working-dir"})


@dataclass
class GameStatus:
    configured: bool
    needs_install: bool
    base: str = ""
    paths: list[ResourcePath] = field(default_factory=list)
    problem: str = (
        ""  # titan couldn't build the install at all (e.g. an unknown UO install)
    )
    complete: bool = (
        True  # False = the picker's quick read; titan hasn't been asked yet
    )
    found: bool = (
        False  # not configured, but titan finds an install itself (:func:`card_status`)
    )
    gone: str = ""  # configured, but the game isn't there: what's wrong with its folder
    guess: bool = (
        False  # neither, but titan sees one in a usual folder: to confirm, not to use
    )

    def to_qml(self) -> dict:
        return {
            "configured": self.configured,
            "needsInstall": self.needs_install,
            "base": self.base,
            "paths": [vars(p) for p in self.paths],
            "problem": self.problem,
            "gone": self.gone,
            "guess": self.guess,
            "missing": sum(1 for p in self.paths if p.required and not p.exists),
        }


def _state(problem: str) -> str:
    if not problem:
        return "ok"
    if problem == "NOT EXTRACTED":
        return "not-extracted"
    if problem.startswith("NOT FOUND"):
        return "not-found"
    return "invalid"


def gone_text(problems: Mapping[str, str]) -> str:
    """What's wrong with an install's folder when the game isn't there at all (titan's
    ``problems["root"]``), in words; ``""`` when it is."""
    problem = problems.get("root", "")
    if not problem:
        return ""
    return (
        "folder not found"
        if _state(problem) == "not-found"
        else "not the game's folder"
    )


def _sections(game: Game) -> list[tuple[str, str]]:
    """``(titan id, titan.toml section)`` for each titan game on the card."""
    from titan import _meta

    found = []
    for titan_id in game.titan_ids or ((game.titan_id,) if game.titan_id else ()):
        meta = _meta.get_game(titan_id)
        if meta is not None and meta.config_section:
            found.append((titan_id, meta.config_section))
    return found


def quick_status(game: Game, cfg: TitanConfig) -> GameStatus:
    """Instant first read for the picker: whether titan.toml names a base folder
    for any of the card's games.

    Loads no game module. :func:`game_status` replaces it with titan's own answer
    (the controller asks in the background), which also covers installs titan
    selects another way, such as UO's ``[uo.game] install``.
    """
    if game.config_section is None:
        return GameStatus(configured=True, needs_install=False)
    sections = [game.config_section, *(section for _, section in _sections(game))]
    for section in dict.fromkeys(sections):
        base = cfg.data.get(section, {}).get("game", {}).get("base") or ""
        if base:
            return GameStatus(
                configured=True, needs_install=True, base=str(base), complete=False
            )
    return GameStatus(configured=False, needs_install=True, complete=False)


def game_status(game: Game, cfg: TitanConfig) -> GameStatus:
    """The install titan's config selects for the card: its first configured game's
    that is there, else (all moved or deleted) the first configured one's.

    See :func:`install_status`. Loads the games' install modules (up to a few
    hundred ms cold), so the picker calls it off the UI thread.
    """
    if game.config_section is None or game.titan_id is None:
        return GameStatus(configured=True, needs_install=False)
    statuses = [
        install_status(titan_id, section, cfg.data)
        for titan_id, section in _sections(game)
    ]
    configured = [s for s in statuses if s.configured]
    there = [s for s in configured if not s.gone]
    return next(
        iter(there + configured + statuses),
        GameStatus(configured=False, needs_install=True),
    )


def _set_up(section: str, data: dict) -> bool:
    """titan.toml itself sets the game up (titan also takes U7 from Exult's settings)."""
    table = data.get(section, {})
    return bool(table.get("game") or table.get("paths"))


def card_status(game: Game, cfg: TitanConfig) -> GameStatus:
    """:func:`game_status`, and for a game titan.toml doesn't set up, whether titan finds
    an install by itself: *found* (Steam and the other launchers, Exult, ``[search]
    folders``) or only a *guess* (a usual folder that has the game).

    A found game opens and works as it is: titan lists the install among its flavors. A
    guess has to be confirmed (:func:`setup_parts`). Reads the launchers' records, so call
    it off the UI thread.
    """
    from titan import _meta
    from titan.errors import TitanError

    status = game_status(game, cfg)
    sections = _sections(game)
    if (
        status.configured
        and sections
        and not any(_set_up(s, cfg.data) for _, s in sections)
    ):
        status.configured, status.found = False, True
    if not status.configured and not status.found:
        try:
            status.found = any(_meta.known_installs(i, cfg.data) for i, _ in sections)
            status.guess = not status.found and any(
                install.valid
                for i, _ in sections
                for install in _meta.find_installs(i, cfg.data)
            )
        except (OSError, TitanError):
            pass  # an unreadable launcher record: the card says "not configured"
    return status


def refresh_installs() -> None:
    """Have titan read the launchers' records again, to notice a new game."""
    from titan import _meta

    _meta.refresh_installs()


def setup_parts(game: Game, cfg: TitanConfig) -> list[dict]:
    """For each titan game on the card: the folder titan.toml names (``current``), and the
    other installs titan finds (``used``: the one it works with now although titan.toml
    doesn't name it, from Exult's settings). Checks the usual folders too, so call it off
    the UI thread."""
    from titan import _meta

    parts = []
    for titan_id, section in _sections(game):
        status = install_status(titan_id, section, cfg.data)
        current = (
            status.base if status.configured and _set_up(section, cfg.data) else ""
        )
        options = [
            {
                "root": str(install.root),
                "source": install.source.label if install.source else "",
                "used": status.configured
                and not current
                and install.root == Path(status.base),
            }
            for install in _meta.find_installs(titan_id, cfg.data)
            if install.valid
            and (status.gone or not current or install.root != Path(current))
        ]
        parts.append(
            {
                "gameId": titan_id,
                "title": game.part_title(titan_id),
                "current": current,
                "gone": status.gone,
                "problem": status.problem,
                "options": options,
            }
        )
    return parts


def use_install(titan_id: str, folder: str, target: Path) -> tuple[bool, str]:
    """Have titan make the install in *folder* the one *target* (a titan.toml) selects.

    ``(True, the install's folder)``, or ``(False, why not)`` with nothing changed.
    """
    from titan import _meta
    from titan.errors import TitanError

    try:
        install = _meta.inspect_install(titan_id, Path(folder))
        if install is None:
            return False, f"titan doesn't find the game in {folder}"
        if not install.valid:
            missing = ", ".join(
                f"{key} ({text.lower()})" for key, text in install.problems.items()
            )
            return False, f"The game in {install.root} isn't complete: {missing}"
        _meta.configure_install(install, target)
    except (OSError, TitanError) as exc:
        return False, str(exc)
    return True, str(install.root)


def install_status(titan_id: str, section: str, data: dict) -> GameStatus:
    """The install *data* (a loaded titan.toml) selects for one titan game, as
    titan sees it.

    Asks ``titan._meta.configured_install``: titan resolves ``[<game>.paths]``, adds
    what it detects in the install, applies the game's own rules and reports what's
    wrong. A flavor's status is this with the flavor's config
    (:func:`titan_desktop.adapter.flavors.flavor_config`).
    """
    from titan import _meta
    from titan.errors import TitanError

    try:
        install = _meta.configured_install(titan_id, data)
    except TitanError as exc:
        return GameStatus(configured=False, needs_install=True, problem=str(exc))
    if install is None:
        return GameStatus(configured=False, needs_install=True)

    configured_paths = data.get(section, {}).get("paths", {})
    keys = list(install.resources) + [
        k for k in install.problems if k not in install.resources and k != "root"
    ]
    resources = []
    for key in keys:
        kind = path_kind(section, key) or ""
        problem = install.problems.get(key, "")
        path = install.resources.get(key)
        if path is None and isinstance(configured_paths.get(key), str):
            # titan drops a missing path from resources; show where it looked.
            path = _titan().resolve_config_path(configured_paths[key], install.root)
        resources.append(
            ResourcePath(
                key,
                str(path) if path else "",
                exists=path is not None and not problem,
                kind=kind,
                required=kind not in _OPTIONAL_KINDS,
                state=_state(problem),
                detail=problem,
                detected=key not in install.configured,
            )
        )
    return GameStatus(
        configured=True,
        needs_install=True,
        base=str(install.root),
        paths=resources,
        gone=gone_text(install.problems),
    )
