"""Root object for QML (context property ``app``): the game picker, a game's flavors
and the open workspace.

Opening a card asks titan for its flavors (``adapter/flavors.py``). One flavor opens
its workspace straight away; several show the flavor picker first.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QSettings,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices, QGuiApplication, QImageReader

from titan_desktop import __version__, catalog, paths, platform
from titan_desktop.adapter import commands as cmds
from titan_desktop.adapter import flavors as fl
from titan_desktop.adapter import titan_bridge as tb
from titan_desktop.adapter.sounds import playing
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.jobs import python_executable
from titan_desktop.backend.models import DictListModel
from titan_desktop.backend.player import SoundPlayer
from titan_desktop.backend.workspace import Workspace

_GAME_ROLES = [
    "id",
    "title",
    "subtitle",
    "glyph",
    "year",
    "accent",
    "blurb",
    "configured",
    "found",
    "guess",
    "gone",
    "needsInstall",
    "supported",
]
_FLAVOR_ROLES = [
    "id",
    "gameId",
    "key",
    "title",
    "kind",
    "engine",
    "parent",
    "notes",
    "savesReadable",
    "default",
    "root",
    "source",
    "problems",
    "gone",
    "part",
    "depth",
    "offer",
]

_FREE = tb.GameStatus(
    configured=True, needs_install=False
)  # of a game that needs no install


class AppController(QObject):
    titanChanged = Signal()
    releaseChanged = Signal()
    workspaceChanged = Signal()
    pickingChanged = Signal()
    advancedChanged = Signal()
    configIssuesChanged = Signal()
    setupChanged = Signal()
    message = Signal(str)

    RECHECK_SECONDS = (
        10  # coming back to the window looks for games again, at most this often
    )

    def __init__(
        self, explicit_config: str | None = None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        if explicit_config:  # titan's commands run in another folder
            explicit_config = str(Path(explicit_config).expanduser().absolute())
        self._explicit_config = explicit_config
        self._cfg = tb.TitanConfig(None)
        # The file in use, kept while it can't be read or is gone, to notice when it's back.
        self._config_file = Path(explicit_config) if explicit_config else None
        self._seen: dict[
            Path, tuple[int, int] | None
        ] = {}  # watched config files, as last read
        self._error = ""
        self._error_file: Path | None = (
            None  # the config file it's about, to open it from there
        )
        self._workspace: Workspace | None = None
        self._groups: set[str] | None = (
            None  # titan's CLI groups, once its command tree loads
        )
        self._statuses: dict[
            str, tb.GameStatus
        ] = {}  # titan's install answers, per game id
        self._status_generation = 0
        self._checking = False  # a status pass is on its way
        self._checked = 0.0  # when the last one ended (time.monotonic)
        self._config_issues: list[
            tb.ConfigIssue
        ] = []  # titan's drift report on its config
        self._fixing_config = False
        self._games = DictListModel(_GAME_ROLES, self)
        self._setup_game: catalog.Game | None = (
            None  # the card whose setup dialog is open
        )
        self._setup_parts: list[dict] = []  # titan's answer for it (tb.setup_parts)
        self._setup_busy = False
        self._setup_error = ""
        self._setup_only = ""  # the game it was opened for; "" = all of the card's
        self._setup_generation = 0
        self._picking: catalog.Game | None = None  # the card whose flavors are shown
        self._flavor_list: list[fl.Flavor] = []
        self._unlisted: list[fl.Unlisted] = []  # the card's games that have no flavor
        self._flavors = DictListModel(_FLAVOR_ROLES, self)
        self._flavors_loading = False
        self._flavor_generation = 0
        self._settings = QSettings(
            str(paths.state_root() / "settings.ini"), QSettings.Format.IniFormat
        )
        self.settings = self._settings  # shared with app.py (window state)
        self.player = SoundPlayer(
            self._settings, self
        )  # one sound at a time, in every game

        self._watcher = QFileSystemWatcher(self)
        self._reload_timer = QTimer(self, singleShot=True, interval=400)
        self._reload_timer.timeout.connect(self._config_touched)
        self._watcher.fileChanged.connect(lambda _p: self._reload_timer.start())
        self._watcher.directoryChanged.connect(lambda _p: self._reload_timer.start())

        self._tree_started = False
        self.reloadConfig()
        if self._error:  # no status pass to wait for
            self._start_tree()
        # Ask titan whether a newer titan is on PyPI (cached a day; may wait on the network).
        self._release: tuple[str, str] = ("", "")
        if not self._error:
            run_in_background(tb.release_info, self._on_release, lambda _e: None)

    # -- titan config ----------------------------------------------------
    @Slot()
    def reloadConfigNow(self) -> None:
        """The Reload button (F5): reload, look for games again, and say what titan knows now."""
        self._reload_and_report("Reloaded titan's config")

    def _config_touched(self) -> None:
        """Something changed in a config file's folder (watched because a file that is replaced
        or created there isn't watched itself yet): reload if it was the config file."""
        if any(self._stamp(p) != seen for p, seen in self._seen.items()):
            self._reload_and_report("titan's config changed")
        else:
            self._watch()

    @staticmethod
    def _stamp(path: Path) -> tuple[int, int] | None:
        """Tells one version of a file from the next; None = no such file."""
        try:
            stat = path.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def _reload_and_report(self, what: str) -> None:
        self.reloadConfig()
        if self._error:
            self.message.emit(f"{what}, but titan reported a problem")
        elif self._cfg.path is None:
            self.message.emit(f"{what}: titan still has no config")
        else:
            rows = [self._games.get(i) for i in range(self._games.count)]
            configured = sum(
                1
                for r in rows
                if r["needsInstall"] and r["configured"] and not r["gone"]
            )
            total = sum(1 for r in rows if r["needsInstall"])
            self.message.emit(
                f"{what}: {configured} of {total} games configured ({self._cfg.path})"
            )

    @Slot()
    def reloadConfig(self) -> None:
        # Before reading them, so that a change made while titan reads isn't missed.
        self._seen = {p: self._stamp(p) for p in self._seen}
        self._error_file = None
        before = self._cfg
        try:
            self._cfg = tb.load_config(self._explicit_config)
            self._error = ""
        except tb.TitanMissing as exc:
            self._cfg, self._error = tb.TitanConfig(None), str(exc)
        except tb.ConfigUnreadable as exc:
            self._cfg, self._error, self._error_file = (
                tb.TitanConfig(None),
                str(exc),
                exc.file,
            )
        except Exception as exc:  # noqa: BLE001 - a broken titan.toml must not stop the UI
            self._cfg, self._error = (
                tb.TitanConfig(None),
                f"titan could not read its config: {exc}",
            )

        self._ask_titan_for_statuses(again=bool(self._statuses) and self._cfg == before)
        self._rebuild_games()
        self._watch()
        self._follow_config()
        self.titanChanged.emit()

    def _follow_config(self) -> None:
        """Bring what's open up to the config just loaded: the flavor list, and through it an
        open game (:meth:`_follow_flavors`)."""
        ws = self._workspace
        if ws is None:
            if self._picking is not None:
                self._load_flavors(self._picking)
        elif (
            not self._error
        ):  # titan can't read it (half saved, a typo): the game stays as it was
            game = catalog.get(ws.game["id"])
            if not ws.needs_install:
                ws.follow(None, _FREE, self.configPath or None, self._cfg.data)
            if game.config_section is not None:
                self._picking = (
                    game  # not set yet when it was opened without a usable config
                )
                self._load_flavors(game)

    def _on_release(self, info: tuple[str, str]) -> None:
        self._release = info
        self.releaseChanged.emit()

    def _start_tree(self) -> None:
        """Warm titan's CLI tree while the user looks at the picker, so opening a game is
        instant; it also says which games this titan build supports (release and dev differ).

        Started once the first status pass ends, not beside it: the two at once (titan's
        CLI import and its store detection) starved the UI thread for over a second, so a
        maximized window first showed its cards at the default size."""
        if not self._tree_started:
            self._tree_started = True
            run_in_background(cmds.load_tree, self._on_tree, lambda _e: None)

    def _on_tree(self, tree: dict) -> None:
        self._groups = set(tree)
        self._rebuild_games()

    def _supported(self, game: catalog.Game) -> bool:
        """titan has a CLI group for the game. Until the tree loads, trust the catalog."""
        return game.cli_group is not None and (
            self._groups is None or game.cli_group in self._groups
        )

    def _rebuild_games(self) -> None:
        rows = []
        for game in catalog.GAMES:
            status = self._card_status(game)
            rows.append(
                {k: v for k, v in game.to_qml().items() if k in _GAME_ROLES}
                | {
                    "configured": status.configured,
                    "found": status.found,
                    "guess": status.guess,
                    "gone": bool(status.gone),
                    "needsInstall": status.needs_install,
                    "supported": self._supported(game),
                }
            )
        if (
            rows != self._games.items()
        ):  # else the cards would be built anew for nothing
            self._games.set_items(rows)

    def _card_status(self, game: catalog.Game) -> tb.GameStatus:
        """titan's answer once the background pass has it; the quick read until then."""
        if self._error:
            return tb.GameStatus(
                configured=False, needs_install=game.config_section is not None
            )
        return self._statuses.get(game.id) or tb.quick_status(game, self._cfg)

    def _status(
        self, game: catalog.Game, flavor: fl.Flavor | None = None
    ) -> tb.GameStatus:
        """The install a workspace shows: its flavor's, else the card's."""
        if self._error:
            return tb.GameStatus(
                configured=False, needs_install=game.config_section is not None
            )
        if flavor is not None:
            return tb.install_status(
                flavor.game_id,
                fl.config_section(flavor),
                fl.flavor_config(flavor, self._cfg.data),
            )
        return self._statuses.get(game.id) or tb.game_status(game, self._cfg)

    @Slot()
    def windowActivated(self) -> None:
        """The window is in front again: a game may have been installed, moved or removed
        meanwhile. Only the picker shows that, so an open game isn't disturbed."""
        if (
            self._workspace is None
            and not self._picking
            and not self._checking
            and not self._error
            and time.monotonic() - self._checked > self.RECHECK_SECONDS
        ):
            self._ask_titan_for_statuses(again=True)

    def _ask_titan_for_statuses(self, again: bool = False) -> None:
        """Ask titan about every game's install off the UI thread, then redraw the cards. One
        it can't answer for says so and leaves the others alone. *again*: the config is the
        same, so the cards stay as they are until the answer, which says what is new."""
        before = self._statuses if again else {}
        if not again:
            self._statuses = {}
        if self._error:
            self._checking = False
            return
        self._checking = True
        self._status_generation += 1
        generation, cfg = self._status_generation, self._cfg

        explicit = self._explicit_config

        def ask() -> tuple[dict[str, tb.GameStatus], list[tb.ConfigIssue], list[str]]:
            statuses, issues, failed = {}, [], []
            tb.refresh_installs()
            for game in catalog.GAMES:
                if not game.config_section:
                    continue
                try:
                    statuses[game.id] = tb.card_status(game, cfg)
                except Exception as exc:  # noqa: BLE001 - one game must not hide the others
                    statuses[game.id] = tb.GameStatus(
                        configured=False, needs_install=True, problem=str(exc)
                    )
                    failed.append(f"titan could not check {game.title}: {exc}")
            # In the same pass, not beside it: two titan jobs at once starve the UI thread.
            try:
                issues = tb.config_issues(explicit)
            except Exception as exc:  # noqa: BLE001 - a report that fails must not hide the cards
                failed.append(f"titan could not check its config: {exc}")
            return statuses, issues, failed

        def done(
            result: tuple[dict[str, tb.GameStatus], list[tb.ConfigIssue], list[str]],
        ) -> None:
            if generation == self._status_generation:  # not overtaken by a reload
                self._statuses, self._config_issues, failed = result
                self._checking, self._checked = False, time.monotonic()
                self._rebuild_games()
                self.configIssuesChanged.emit()
                news = failed or self._newly_found(before)
                if news:
                    self.message.emit("; ".join(news))
            self._start_tree()

        def no_answer(error: str) -> None:
            if generation == self._status_generation:
                self._checking, self._checked = False, time.monotonic()
            self.message.emit(
                f"titan could not check the games: {error.partition(chr(10))[0]}"
            )
            self._start_tree()

        run_in_background(ask, done, no_answer)

    def _newly_found(self, before: dict[str, tb.GameStatus]) -> list[str]:
        """What to say about games titan has only now found."""

        def there(status: tb.GameStatus | None) -> bool:
            return (
                status is not None
                and not status.gone
                and (status.configured or status.found or status.guess)
            )

        return [
            f"titan found {catalog.get(i).title}"
            for i, status in self._statuses.items()
            if i in before and there(status) and not there(before[i])
        ]

    def _watch(self) -> None:
        """Pick up `titan setup` / hand edits to titan.toml without a restart."""
        if old := self._watcher.files() + self._watcher.directories():
            self._watcher.removePaths(old)
        self._config_file = self._cfg.path or self._config_file
        try:
            targets = {self._config_target()}  # where setup saves
        except tb.TitanMissing:  # no usable titan: nothing of titan's to watch
            return
        if self._config_file is not None:
            targets.add(self._config_file)
        self._seen = {
            p: self._seen[p] if p in self._seen else self._stamp(p) for p in targets
        }
        for p in {q for target in targets for q in (target, target.parent)}:
            if p.exists():
                self._watcher.addPath(str(p))

    # -- properties ------------------------------------------------------
    @Property(QObject, constant=True)
    def games(self) -> DictListModel:
        return self._games

    @Property(str, constant=True)
    def appVersion(self) -> str:
        return __version__

    @Property(str, notify=titanChanged)
    def titanVersion(self) -> str:
        return tb.titan_version()

    @Property(str, notify=titanChanged)
    def titanLocation(self) -> str:
        return tb.titan_location()

    @Property(bool, notify=titanChanged)
    def titanIsDevBuild(self) -> bool:
        # A missing or too-old titan may lack the check; one that can't read its config has it.
        return (not self._error or self._error_file is not None) and tb.is_dev_build()

    @Property(str, notify=releaseChanged)
    def titanReleaseState(self) -> str:
        """``"current"``, ``"outdated"`` or ``""`` until/unless titan knows PyPI's latest."""
        return self._release[0]

    @Property(str, notify=releaseChanged)
    def titanLatestRelease(self) -> str:
        return self._release[1]

    @Property(str, constant=True)
    def pythonEnv(self) -> str:
        return Path(sys.prefix).name

    # -- config drift (titan._config_health) ------------------------------
    def _ignored_issue_keys(self) -> set[str]:
        value = self._settings.value("configIssues/ignored", [])
        return set(value if isinstance(value, list) else [value] if value else [])

    @Property("QVariantList", notify=configIssuesChanged)
    def configIssues(self) -> list:
        """titan's report on its config, minus what was ignored here. Each issue's key
        includes the file's time where an edit should bring it back."""
        ignored = self._ignored_issue_keys()
        return [i.to_qml() for i in self._config_issues if i.key not in ignored]

    @Property("QVariantMap", notify=configIssuesChanged)
    def issueGame(self) -> dict:
        """The card whose setup would put the report right, when it's about just one."""
        cards = {catalog.card_of(i["game_id"]) for i in self.configIssues if i["setup"]}
        card = cards.pop() if len(cards) == 1 else None
        return card.to_qml() if card is not None else {}

    @Property(bool, notify=configIssuesChanged)
    def fixingConfig(self) -> bool:
        return self._fixing_config

    @Slot()
    def fixConfig(self) -> None:
        """Let titan fix what it can (it renames or backs up; it never deletes), then reload."""
        keys = [i["key"] for i in self.configIssues if i["fixable"]]
        if not keys or self._fixing_config:
            return
        self._fixing_config = True
        self.configIssuesChanged.emit()
        explicit = self._explicit_config

        def finished(lines: list[str] | None, error: str = "") -> None:
            self._fixing_config = False
            self.message.emit(
                error or ("; ".join(lines) if lines else "titan had nothing to fix")
            )
            self.reloadConfig()  # also asks titan for a fresh report

        run_in_background(
            lambda: tb.fix_config(keys, explicit),
            finished,
            lambda e: finished(None, f"titan couldn't fix its config: {e}"),
        )

    @Slot()
    def ignoreConfigIssues(self) -> None:
        """Stop showing the current issues (until their files change)."""
        keys = self._ignored_issue_keys() | {i["key"] for i in self.configIssues}
        self._settings.setValue("configIssues/ignored", sorted(keys))
        self.configIssuesChanged.emit()

    @Property(str, notify=titanChanged)
    def configPath(self) -> str:
        return str(self._cfg.path) if self._cfg.path else ""

    @Property(str, notify=titanChanged)
    def error(self) -> str:
        return self._error

    @Property(str, notify=titanChanged)
    def errorFile(self) -> str:
        """The config file ``error`` is about, when titan can't read it."""
        return str(self._error_file or "")

    @Property(int, constant=True)
    def lastGameIndex(self) -> int:
        last = catalog.canonical_id(str(self._settings.value("lastGame", "u8")))
        return max(0, self._games.indexOf("id", last))

    @Property(QObject, notify=workspaceChanged)
    def workspace(self) -> Workspace | None:
        return self._workspace

    @Property(bool, notify=pickingChanged)
    def picking(self) -> bool:
        """The flavor picker is showing (a card with several flavors was opened)."""
        return self._picking is not None and self._workspace is None

    @Property("QVariantMap", notify=pickingChanged)
    def pickingGame(self) -> dict:
        return self._picking.to_qml() if self._picking else {}

    @Property(QObject, constant=True)
    def flavors(self) -> DictListModel:
        return self._flavors

    @Property(bool, notify=pickingChanged)
    def flavorsLoading(self) -> bool:
        return self._flavors_loading

    @Property(bool, notify=advancedChanged)
    def advanced(self) -> bool:
        """Show titan's raw command list, search and free-text arguments (off: forms)."""
        return str(self._settings.value("advanced", "false")).lower() == "true"

    @Slot(bool)
    def setAdvanced(self, on: bool) -> None:
        if on != self.advanced:
            self._settings.setValue("advanced", "true" if on else "false")
            if self._workspace is not None:
                self._workspace.set_advanced(on)
            self.advancedChanged.emit()

    @Property(str, notify=pickingChanged)
    def lastFlavor(self) -> str:
        if self._picking is None:
            return ""
        return str(self._settings.value(f"lastFlavor/{self._picking.id}", ""))

    # -- actions ---------------------------------------------------------
    @Slot(str)
    def openGame(self, game_id: str) -> None:
        """Open a card: what there is to choose first (:meth:`_load_flavors`), unless it needs no install."""
        game = catalog.get(game_id)
        if not self._supported(game):
            self.message.emit(f"titan doesn't support {game.title} yet")
            return
        self._close_workspace()
        self._settings.setValue("lastGame", game.id)
        if game.config_section is None or self._error:
            self._picking = None
            self._flavor_list, self._unlisted = [], []
            self._flavors.set_items([])
            self._open_workspace(game, None)
            return
        self._picking = game
        self._flavor_list, self._unlisted = [], []
        self._flavors.set_items([])
        self._load_flavors(game)

    def _load_flavors(self, game: catalog.Game) -> None:
        """Ask titan for the card's flavors off the UI thread. The picker shows when there are
        several, and when one of the card's other games could be opened too: one that needs no
        install, or one titan sees in a usual folder and the user has to confirm."""
        self._flavor_generation += 1
        generation, data = self._flavor_generation, self._cfg.data
        self._flavors_loading = True
        self.pickingChanged.emit()

        def ask() -> tuple[list[fl.Flavor], list[fl.Unlisted]]:
            found = fl.list_flavors(game.titan_ids, data)
            return found, fl.list_unlisted(game.titan_ids, found, data) if len(
                game.titan_ids
            ) > 1 else []

        def done(answer: tuple[list[fl.Flavor], list[fl.Unlisted]]) -> None:
            if generation != self._flavor_generation or self._picking is not game:
                return
            found, others = answer
            if (
                found
            ):  # a game titan sees nowhere is no choice beside those that are there
                others = [o for o in others if o.free or o.folder]
            choice = len(found) > 1 or any(o.free or found for o in others)
            self._flavors_loading = False
            self._flavor_list, self._unlisted = found, others if choice else []
            rows = [self._flavor_row(game, f, found) for f in found]
            rows += [self._unlisted_row(game, other) for other in self._unlisted]
            order = {titan_id: n for n, titan_id in enumerate(game.titan_ids)}
            self._flavors.set_items(
                sorted(rows, key=lambda row: order.get(row["gameId"], len(order)))
            )
            if self._workspace is not None:
                if self._workspace.needs_install:
                    self._follow_flavors(game, found)
            elif not choice:
                # Nothing to choose: open the only flavor (or the card, unconfigured).
                self._open_workspace(game, found[0] if found else None)
            self.pickingChanged.emit()

        def failed(_error: str) -> None:
            if generation == self._flavor_generation:
                self._flavors_loading = False
                self.message.emit("titan could not list this game's flavors")
                if self._workspace is None:  # an open game stays as it was
                    self._open_workspace(game, None)

        run_in_background(ask, done, failed)

    def _follow_flavors(self, game: catalog.Game, found: list[fl.Flavor]) -> None:
        """titan's config changed under an open game: go on with its flavor as titan lists it
        now. When it's gone, or titan has only just learned of the game, open what there is."""
        ws = self._workspace
        assert ws is not None
        old = ws.flavor_object
        name = f"{game.title} · {ws.heading}" if ws.heading else game.title
        flavor = fl.same_flavor(old, found) if old is not None else None
        if flavor is not None or (old is None and not found):
            ws.follow(
                flavor,
                self._status(game, flavor),
                self.configPath or None,
                self._cfg.data,
            )
        elif ws.job.running:  # closing it would cancel the run
            self.message.emit(
                f"titan no longer finds {name}; it stays open for the run in progress"
                if old is not None
                else f"titan knows {game.title} now; open it again to use its install"
            )
        elif old is None and len(found) == 1:
            self._open_workspace(game, found[0])
            self.message.emit(f"titan knows {game.title} now")
        else:
            self._close_workspace()
            if not found:
                self._picking = None  # nothing to choose from: back to the games
            self.message.emit(
                f"titan no longer finds {name}, so it was closed"
                if old is not None
                else f"titan knows {game.title} now: choose what to work on"
            )

    @staticmethod
    def _flavor_row(
        game: catalog.Game, flavor: fl.Flavor, found: list[fl.Flavor]
    ) -> dict:
        idents = {f.ident for f in found}
        row = flavor.to_qml()
        row["part"] = game.part_title(flavor.game_id) if game.parts else ""
        row["depth"] = 1 if row["parent"] in idents else 0
        row["offer"] = ""
        return row

    @staticmethod
    def _unlisted_row(game: catalog.Game, other: fl.Unlisted) -> dict:
        """A line of the picker for a game without a flavor. ``offer`` is what opening it does:
        ``"free"``, its workspace, or ``"setup"``, the setup dialog."""
        title, note = (
            ("No install needed", dict(game.free).get(other.game_id, ""))
            if other.free
            else (
                "Not set up yet",
                "titan sees it in a usual folder: confirm that it's the right one"
                if other.folder
                else "titan doesn't find it by itself: choose its folder",
            )
        )
        return dict.fromkeys(_FLAVOR_ROLES, "") | {
            "id": other.game_id,
            "gameId": other.game_id,
            "key": other.game_id,
            "title": title,
            "notes": [note] if note else [],
            "savesReadable": False,
            "default": False,
            "root": other.folder,
            "problems": 0,
            "part": game.part_title(other.game_id),
            "depth": 0,
            "offer": "free" if other.free else "setup",
        }

    @Slot(str)
    def openFlavor(self, ident: str) -> None:
        """Open a line of the picker by its ``id``."""
        game = self._picking
        other = next((o for o in self._unlisted if o.game_id == ident), None)
        if game is not None and other is not None:
            if other.free:
                self._settings.setValue(f"lastFlavor/{game.id}", ident)
                self._open_workspace(game, None, part=ident)
            else:
                self.openSetup(ident)
                self._setup_only = ident
            return
        flavor = next((f for f in self._flavor_list if f.ident == ident), None)
        if game is None or flavor is None:
            return
        self._settings.setValue(f"lastFlavor/{game.id}", ident)
        self._open_workspace(game, flavor)

    def _open_workspace(
        self, game: catalog.Game, flavor: fl.Flavor | None, part: str = ""
    ) -> None:
        self._close_workspace()
        self._workspace = Workspace(
            game,
            _FREE if part else self._status(game, flavor),
            self.configPath or None,
            self,
            flavor=flavor,
            config_data=self._cfg.data,
            advanced=self.advanced,
            player=self.player,
            part=part,
        )
        self._workspace.message.connect(self.message)
        self.workspaceChanged.emit()
        self.pickingChanged.emit()

    def _close_workspace(self) -> None:
        if self._workspace is not None:
            ws, self._workspace = self._workspace, None
            self.workspaceChanged.emit()
            ws.close()
            ws.deleteLater()

    def close(self) -> None:
        """The app ends."""
        self._close_workspace()
        self.player.close()  # before its files go
        playing.clear()

    @Slot()
    def closeGame(self) -> None:
        """Back: from a workspace to its card's flavors when it has several, else to
        the games."""
        had_choice = self._workspace is not None and self._flavors.count > 1
        self._close_workspace()
        if not had_choice:
            self._picking = None
        self.pickingChanged.emit()
        self.windowActivated()  # the picker may be showing again

    @Slot()
    def closeFlavors(self) -> None:
        """Back from the flavor picker to the games."""
        self._close_workspace()
        self._picking = None
        self.pickingChanged.emit()
        self.windowActivated()

    # -- setting one game up (titan._meta.configure_install) ----------------
    @Property("QVariantMap", notify=setupChanged)
    def setupGame(self) -> dict:
        """The card whose setup dialog is open; empty when none is."""
        return self._setup_game.to_qml() if self._setup_game else {}

    @Property("QVariantList", notify=setupChanged)
    def setupParts(self) -> list:
        """Each titan game on it: the folder in use and the other installs titan finds."""
        return self._setup_parts

    @Property(bool, notify=setupChanged)
    def setupBusy(self) -> bool:
        return self._setup_busy

    @Property(str, notify=setupChanged)
    def setupError(self) -> str:
        return self._setup_error

    @Property(str, notify=setupChanged)
    def setupTarget(self) -> str:
        """The titan.toml a choice is saved in."""
        return str(self._config_target()) if self._setup_game else ""

    @Property(bool, notify=setupChanged)
    def setupTargetExists(self) -> bool:
        return self._setup_game is not None and self._config_target().is_file()

    def _config_target(self) -> Path:
        """The titan.toml to save in: the one in use, else the one asked for with ``-c``
        (which may not exist yet; never the user's own instead), else titan's user config."""
        if self._cfg.path is None and self._explicit_config:
            return Path(self._explicit_config).expanduser()
        return self._cfg.path or tb.default_config_target()

    @Slot(str)
    def openSetup(self, game_id: str) -> None:
        """Choose the folder of one card's game(s). *game_id* may be titan's (``"u5laz"``)."""
        game = catalog.card_of(game_id) or catalog.get(game_id)
        if self._error or game.config_section is None or not self._supported(game):
            return
        self._setup_game, self._setup_parts, self._setup_error, self._setup_only = (
            game,
            [],
            "",
            "",
        )
        self._load_setup()

    @Slot()
    def closeSetup(self) -> None:
        self._setup_generation += 1  # an answer still on its way doesn't count
        self._setup_game, self._setup_parts = None, []
        self._setup_busy, self._setup_error = False, ""
        self.setupChanged.emit()

    def _load_setup(self) -> None:
        self._setup_generation += 1
        generation, game, cfg = self._setup_generation, self._setup_game, self._cfg
        self._setup_busy = True
        self.setupChanged.emit()

        def done(parts: list[dict], error: str = "") -> None:
            if generation == self._setup_generation:
                self._setup_parts, self._setup_busy = parts, False
                self._setup_error = error
                self.setupChanged.emit()

        run_in_background(
            lambda: tb.setup_parts(game, cfg),
            done,
            lambda e: done(
                [], f"titan could not look for the game: {e.partition(chr(10))[0]}"
            ),
        )

    @Slot(str, str)
    def useInstall(self, titan_id: str, folder: str) -> None:
        """Save *folder* as the game's install, then reload. The dialog closes once every
        part has one, or the one it was opened for; what's wrong with a folder shows in it."""
        game = self._setup_game
        if game is None or self._setup_busy:
            return
        self._setup_generation += 1
        generation, target = self._setup_generation, self._config_target()
        self._setup_busy, self._setup_error = True, ""
        self.setupChanged.emit()

        def done(result: tuple[bool, str]) -> None:
            ok, text = result
            if ok:
                name = (
                    f"{game.title}: {game.part_title(titan_id)}"
                    if len(game.titan_ids) > 1
                    else game.title
                )
                self.reloadConfig()
                self.message.emit(f"{name} is set up: {text}")
            if generation != self._setup_generation:
                return  # the dialog was closed meanwhile
            self._setup_busy = False
            if not ok:
                self._setup_error = text
                self.setupChanged.emit()
            elif titan_id == self._setup_only or all(
                p["gameId"] == titan_id or (p["current"] and not p["gone"])
                for p in self._setup_parts
            ):
                self.closeSetup()
            else:
                self._load_setup()

        run_in_background(
            lambda: tb.use_install(titan_id, folder, target),
            done,
            lambda e: done((False, e.partition(chr(10))[0])),
        )

    @Slot()
    def runTitanSetup(self) -> None:
        """titan's own interactive setup, in a terminal. The watcher reloads when it saves."""
        target = self._config_target()
        target.parent.mkdir(parents=True, exist_ok=True)
        self._watch()
        ok = platform.open_in_terminal(
            python_executable(),
            ["-m", "titan", "--config", str(target), "setup"],
            str(target.parent),
        )
        self.message.emit(
            f"titan setup opened; it will save to {target}"
            if ok
            else "Could not open a terminal. Run `titan setup` yourself."
        )

    @Slot(str, result=QUrl)
    def fileUrl(self, path: str) -> QUrl:
        """A local file as a URL (for an Image's source)."""
        return QUrl.fromLocalFile(path) if path else QUrl()

    @Slot(str, result="QVariantMap")
    def imageInfo(self, path: str) -> dict:
        """A rendered image's real size, read from its header only (instant at any size),
        and whether showing it would pass Qt's decode limit (``app.py`` raises it to 4 GB;
        a PNG decodes at full size before any scaling)."""
        reader = QImageReader(path) if path else None
        size = reader.size() if reader is not None else None
        if size is None or not size.isValid():
            return {
                "known": False,
                "width": 0,
                "height": 0,
                "megabytes": 0,
                "tooLarge": False,
                "limitMegabytes": QImageReader.allocationLimit(),
            }
        megabytes = size.width() * size.height() * 4 / (1024 * 1024)
        limit = QImageReader.allocationLimit()
        return {
            "known": True,
            "width": size.width(),
            "height": size.height(),
            "megabytes": round(megabytes),
            "limitMegabytes": limit,
            "tooLarge": bool(limit) and megabytes > limit,
        }

    @Slot(QUrl, result=str)
    def localPath(self, url: QUrl) -> str:
        """A file dialog's ``file:`` URL as a path for a form field."""
        return url.toLocalFile()

    @Slot(str, result=QUrl)
    def folderUrl(self, path: str) -> QUrl:
        """A folder (or a file's folder) as a URL a dialog can open in; empty for none."""
        if not path:
            return QUrl()
        p = Path(path)
        folder = p if p.is_dir() else p.parent
        return QUrl.fromLocalFile(str(folder)) if folder.is_dir() else QUrl()

    @Slot(str)
    def copyText(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.message.emit(f"Copied {text}")

    @Slot(str)
    def openFile(self, path: str) -> None:
        """Open a file (or folder) with its default application."""
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str)
    def openPath(self, path: str) -> None:
        p = Path(path)
        if not p.exists() and not p.suffix:
            p.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p if p.is_dir() else p.parent)))
