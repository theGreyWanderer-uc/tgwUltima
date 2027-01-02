"""The workspace: one layout for every game, filled from titan's own command tree.

A workspace works on one *flavor* (``adapter/flavors.py``): its jobs run with the
flavor's ``titan.toml`` and get the flavor's ``--game`` / ``--mod``, so every input
titan fills from the configured install comes from the flavor.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop import paths, platform
from titan_desktop.adapter import commands as cmds
from titan_desktop.adapter import flags as fg
from titan_desktop.adapter import flavors as fl
from titan_desktop.adapter import screens as sc
from titan_desktop.adapter.session import GameSession
from titan_desktop.adapter import titan_bridge as tb
from titan_desktop.adapter.titan_bridge import GameStatus
from titan_desktop.backend.archives import ArchiveScreen
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.figures import AnimationScreen, ModelScreen
from titan_desktop.backend.flags import FlagsScreen
from titan_desktop.backend.jobs import JobRunner, python_executable, split_args
from titan_desktop.backend.models import DictListModel
from titan_desktop.backend.pictures import FontScreen, PictureScreen
from titan_desktop.backend.placed import PlacedScreen, PlacedView
from titan_desktop.backend.player import SoundPlayer
from titan_desktop.backend.screens import PaletteScreen, Screen
from titan_desktop.backend.sounds import SoundScreen
from titan_desktop.backend.texts import TextScreen
from titan_desktop.catalog import Game

OVERVIEW = ("overview", "Overview")
# titan's subjects whose pages have a screen of their own (MapsPage.qml, PalettesPage.qml, ...).
MAPS, PALETTES, ARCHIVES = "maps", "palettes", "archives"
SPRITES, TILES, GUMPS, SCENES = (
    "sprites",
    "tiles",
    "gumps",
    "scenes",
)  # pictures, all shown by PicturesPage.qml
FONTS = "fonts"  # and so are the characters of fonts
MODELS, ANIMATIONS = "models", "animations"  # both shown by FiguresPage.qml
SOUNDS, MUSIC = "sounds", "music"  # both shown by SoundsPage.qml
OBJECTS, CONTAINERS, EGGS = (
    "objects",
    "containers",
    "eggs",
)  # what is on a map, all shown by PlacedPage.qml
NPCS, SCHEDULES, MONSTERS = (
    "npcs",
    "schedules",
    "monsters",
)  # and so are who is in the game and what they do
SAVES = "saves"  # and what is in a save
FLAGS = "flags"  # what the story remembers, shown by FlagsPage.qml
TYPES, PLACES = (
    "types",
    "places",
)  # and what is known of each kind of thing, and of the places on the maps
CONVERSATIONS, BOOKS, TEXT, SCRIPTS = (
    "conversations",
    "books",
    "text",
    "scripts",
)  # all shown by TextsPage.qml
ALL = ("all", "All commands")

# What a form says about an input it leaves empty, by titan's parameter kind.
_FILLED_KINDS = frozenset({"install-file", "install-dir", "working-dir", "palette"})
# Which browse dialog a path input gets, by titan's parameter kind.
_BROWSE = {
    "input-file": "open-file",
    "install-file": "open-file",
    "palette": "open-file",
    "recipe": "open-file",
    "save": "open-file",
    "output-file": "save-file",
    "input-dir": "folder",
    "install-dir": "folder",
    "output-dir": "folder",
    "working-dir": "folder",
}


def _nest(fields: list[dict], command, first: tuple[str, ...] = ()) -> list[dict]:
    """Each option followed by the options titan groups under it (offered first with it),
    the options titan offers *first* leading, in its order. A child whose parent isn't on
    the form stands on its own."""
    by_name = {f["name"]: f for f in fields}
    rank = {name: i for i, name in enumerate(first)}
    ordered = []
    # titan's first options, then the rest, then the paths a switch overrides.
    for f in sorted(
        fields,
        key=lambda f: (rank.get(f["name"], len(rank)), f["widget"] == "override"),
    ):
        if f["parent"]:
            continue
        ordered.append(f)
        for child in command.children_of(f["name"]):
            if child in by_name:
                by_name[child]["primary"] = f["primary"]
                ordered.append(by_name[child])
    for f in fields:
        if f not in ordered:
            f["parent"] = f["showWhen"] = ""
            ordered.append(f)
    for f in ordered:
        # A value option with options of its own opens as one switch: its pane holds it
        # and them (a flag is its own switch already).
        kids = [c for c in command.children_of(f["name"]) if c in by_name]
        f["switched"] = f["widget"] != "flag" and not f["parent"] and bool(kids)
    return ordered


class Workspace(QObject):
    statusChanged = Signal()
    flavorChanged = Signal()
    loadingChanged = Signal()
    pageChanged = Signal()  # another page, or its other half (its screen, its commands)
    queryChanged = Signal()
    selectedChanged = Signal()  # another command: its form starts empty
    fieldsChanged = (
        Signal()
    )  # the form's fields: another command or map, or the saves came in
    fill = Signal(
        str, str
    )  # a value for the form: a parameter's name, and what it is to be
    errorChanged = Signal()
    savesChanged = Signal()
    jobItemChanged = Signal()
    pageLeft = (
        Signal()
    )  # the page, its item or the command changed: pages collapse titan's output
    message = Signal(str)  # transient status-bar text

    def __init__(
        self,
        game: Game,
        status: GameStatus,
        config_path: str | None,
        parent: QObject | None = None,
        *,
        flavor: fl.Flavor | None = None,
        config_data: dict | None = None,
        advanced: bool = False,
        player: SoundPlayer | None = None,
        part: str = "",
    ) -> None:
        """*part*: the titan game it is on when that has no flavor (it needs no install)."""
        super().__init__(parent)
        self._advanced = advanced  # titan's advanced commands are shown too
        game_id = flavor.game_id if flavor is not None else part
        if game_id:
            game = game.for_part(game_id)
        self._game = game
        self._flavor = flavor
        self._bare = (
            fl.bare(part) if flavor is None else None
        )  # its screens' lists, with no flavor to show
        self._config_data = dict(config_data or {})
        self._saves: list[dict] = []
        self._reading = 0  # which read of the saves counts: the latest
        self._maps = Screen(
            MAPS,
            "map",
            sc.map_command(game_id),
            sc.maps,
            self,
            options=sc.map_options(game_id),
        )
        self._palettes = PaletteScreen(
            PALETTES, "palette", sc.palette_command(game_id), sc.palettes, self
        )
        self._archives = ArchiveScreen(
            ARCHIVES, "archive", sc.archive_command(game_id), sc.archives, self
        )
        self._sprites, self._tiles, self._gumps, self._scenes = pictures = [
            PictureScreen(
                subject,
                "set",
                sc.picture_command(game_id, subject),
                lambda flavor, config, subject=subject: sc.pictures(
                    flavor, config, subject
                ),
                self,
            )
            for subject in (SPRITES, TILES, GUMPS, SCENES)
        ]
        self._fonts = FontScreen(
            FONTS,
            "font",
            sc.picture_command(game_id, FONTS),
            lambda flavor, config: sc.pictures(flavor, config, FONTS),
            self,
        )
        self._models = ModelScreen(
            MODELS, "set", sc.model_command(game_id), sc.models, self
        )
        self._own_player = SoundPlayer(parent=self) if player is None else None
        self._animations = AnimationScreen(
            ANIMATIONS,
            "set",
            sc.animation_command(game_id),
            sc.animations,
            self,
            player=player or self._own_player,
        )
        self._sounds, self._music = sounds = [
            SoundScreen(
                subject,
                "set",
                sc.sound_command(game_id, subject),
                lambda flavor, config, subject=subject: sc.sounds(
                    flavor, config, subject
                ),
                self,
                player=player or self._own_player,
            )
            for subject in (SOUNDS, MUSIC)
        ]
        self.pageChanged.connect(self._quieten)
        self._placed_view = PlacedView(self)
        (
            self._objects,
            self._containers,
            self._eggs,
            self._npcs,
            self._schedules,
            self._monsters,
            self._saved,
            self._types,
            self._places,
        ) = placed = [
            PlacedScreen(
                subject, sc.placed_command(game_id, subject), self._placed_view, self
            )
            for subject in (
                OBJECTS,
                CONTAINERS,
                EGGS,
                NPCS,
                SCHEDULES,
                MONSTERS,
                SAVES,
                TYPES,
                PLACES,
            )
        ]
        self._flags = FlagsScreen(
            sc.placed_command(game_id, FLAGS),
            self._placed_view,
            self,
            writes=fg.can_write(game_id),
        )
        self._flags.written.connect(self._go_on_in)
        self._conversations, self._books, self._text, self._scripts = texts = [
            TextScreen(subject, sc.text_command(game_id, subject), self)
            for subject in (CONVERSATIONS, BOOKS, TEXT, SCRIPTS)
        ]
        self._screens = {
            s.page: s
            for s in (
                self._maps,
                self._palettes,
                self._archives,
                *pictures,
                self._fonts,
                self._models,
                self._animations,
                *sounds,
                *placed,
                self._flags,
                *texts,
            )
        }
        for screen in self._screens.values():
            screen.leaving.connect(self._leave_page)
            screen.itemChanged.connect(
                self.fieldsChanged
            )  # what's set in the form stays
            screen.message.connect(self.message)
        self._job_screen = self._job_item = ""  # what the current or last run works on
        self._status = status
        self._config_path = config_path
        self._session = GameSession(game, paths.cache_root())
        self._all: list[cmds.Command] = []
        self._loading = True
        self._error = ""
        self._page = OVERVIEW[0]
        self._on_screen = (
            True  # a page with a screen of its own shows that, not its commands
        )
        self._query = ""
        self._selected: cmds.Command | None = None
        self._output_dir = paths.output_dir(game.id)

        self._pages = DictListModel(["id", "label", "term", "section", "count"], self)
        self._commands = DictListModel(
            ["group", "name", "summary", "actionLabel"], self
        )
        self._job = JobRunner(self)
        self._job.finished.connect(
            lambda _code: self.message.emit(self._job.outcome.get("title", ""))
        )

        self._pages.set_items([self._page_row(*OVERVIEW)])
        run_in_background(
            lambda: cmds.commands_for(game), self._on_tree, self._on_tree_error
        )
        self._read_lists()

    def _read_lists(self) -> None:
        """Read the flavor's saves and each screen's list again; answers still on their way
        don't count."""
        self._reading += 1
        self._load_saves()
        for screen in self._screens.values():
            screen.refresh(self._flavor or self._bare, self._config_data)

    def _quieten(self) -> None:
        """A sound ends with its page: no other one has the buttons to stop it. And nothing
        moves that nobody sees."""
        for screen in (self._sounds, self._music, self._models, self._animations):
            if screen.page != self.screen:
                screen.leave()

    def _go_on_in(self, path: str) -> None:
        """A save was written at *path*: offer it on every page, and show it on the Flags page."""

        def listed() -> None:
            slot = next(
                (row["slot"] for row in self._saves if Path(row["path"]) == Path(path)),
                None,
            )
            if slot is not None:
                self._flags.go_on_in(slot)

        self._load_saves(listed)

    def _load_saves(self, then: Callable[[], None] = lambda: None) -> None:
        """The flavor's saves, for save parameters (titan reads them off the UI thread)."""
        flavor, data, reading = self._flavor, self._config_data, self._reading

        def done(found: list) -> None:
            if reading != self._reading:
                return
            rows = [s.to_qml() for s in found]
            if rows != self._saves:
                self._saves = rows
                self._placed_view.set_saves({row["slot"] for row in rows})
                self.savesChanged.emit()
                self.fieldsChanged.emit()  # save fields become pickers, or stop being ones
            then()

        if flavor is None or not flavor.saves_readable:
            done([])
        else:
            run_in_background(lambda: fl.saves(flavor, data), done, lambda _e: done([]))

    # -- loading ---------------------------------------------------------
    def _on_tree(self, commands: list[cmds.Command]) -> None:
        order = {action: i for i, (action, _label) in enumerate(cmds.actions())}
        self._all = sorted(
            commands,
            key=lambda c: (
                order.get(c.action, len(order)),
                c.group != self._game.cli_group,
                c.name,
            ),
        )
        self._loading = False
        self._rebuild_pages()
        self.loadingChanged.emit()
        self._refilter()

    @staticmethod
    def _page_row(
        page_id: str, label: str, count: int = -1, term: str = "", section: str = ""
    ) -> dict:
        return {
            "id": page_id,
            "label": label,
            "term": term,
            "section": section,
            "count": count,
        }

    def _rebuild_pages(self) -> None:
        """The navigation: titan's subjects this game has commands for, under their sections.
        Maps, which every game with a world has, comes first when it has a screen."""
        offered = [c for c in self._all if self._advanced or not c.advanced]
        counts: dict[str, int] = {}
        for c in offered:
            counts[c.subject] = counts.get(c.subject, 0) + 1
        rows = [self._page_row(*OVERVIEW)]
        subjects = cmds.subjects(self._game.cli_group or "")
        if self._has_screen(MAPS):
            rows += [
                self._page_row(s.id, s.label, term=s.term)
                for s in subjects
                if s.id == MAPS
            ]
        rows += [
            self._page_row(
                s.id,
                s.label,
                -1 if self._has_screen(s.id) else counts[s.id],
                s.term,
                s.section,
            )
            for s in subjects
            if counts.get(s.id) and not (s.id == MAPS and self._has_screen(MAPS))
        ]
        rows.append(self._page_row(*ALL, count=len(offered)))
        self._pages.set_items(rows)

    def _has_screen(self, page: str) -> bool:
        """Whether *page* has a screen of its own; the others are forms for titan's commands."""
        screen = self._screens.get(page)
        return (
            screen is not None
            and screen.command is not None
            and self._find(*screen.command) is not None
        )

    def set_advanced(self, on: bool) -> None:
        """The Advanced switch: titan's advanced commands come and go, and pages that hold
        nothing else with them."""
        self._advanced = on
        if self._loading or self._error:
            return
        self._rebuild_pages()
        if self._pages.indexOf("id", self._page) < 0 or (
            self._page == ALL[0] and not on
        ):
            self.selectPage(OVERVIEW[0])
        else:
            self._refilter()

    def _on_tree_error(self, error: str) -> None:
        self._loading = False
        self._error = "Could not read titan's command list.\n\n" + error
        self.loadingChanged.emit()
        self.errorChanged.emit()

    def _refilter(self) -> None:
        q = self._query.casefold().strip()
        rows = [
            c.to_qml()
            for c in self._all
            if (self._advanced or not c.advanced)
            and (self._page in (ALL[0], OVERVIEW[0]) or c.subject == self._page)
            and (not q or q in c.name or q in c.summary.casefold())
        ]
        self._commands.set_items(rows)
        if self.screen:
            return  # its form is its own
        if self._selected and not any(
            (r["group"], r["name"]) == (self._selected.group, self._selected.name)
            for r in rows
        ):
            self._select(None)
        if not self._selected and rows and self._page != OVERVIEW[0]:
            self._select(self._find(rows[0]["group"], rows[0]["name"]))

    def _find(self, group: str, name: str) -> cmds.Command | None:
        return next((c for c in self._all if c.group == group and c.name == name), None)

    def _select(self, command: cmds.Command | None) -> None:
        if command is self._selected:
            return  # already open: keep what its form holds
        self._leave_page()
        self._selected = command
        self.selectedChanged.emit()
        self.fieldsChanged.emit()

    def _leave_page(self) -> None:
        """Clear the last run's output when the page changes; a run still going keeps its
        output, so it's there to come back to."""
        if not self._job.running:
            self._job.clear()
        self.pageLeft.emit()

    # -- properties ------------------------------------------------------
    @Property("QVariantMap", constant=True)
    def game(self) -> dict:
        return self._game.to_qml()

    @Property("QVariantMap", notify=flavorChanged)
    def flavor(self) -> dict:
        """The flavor this workspace works on, with its part's subtitle; {} = none."""
        if self._flavor is None:
            return {}
        row = self._flavor.to_qml()
        row["part"] = self._game.part_title(self._flavor.game_id)
        return row

    @property
    def flavor_object(self) -> fl.Flavor | None:
        return self._flavor

    @property
    def needs_install(self) -> bool:
        return self._game.config_section is not None

    @Property(str, notify=flavorChanged)
    def heading(self) -> str:
        """The title bar's second line: the part and flavor (``"Serpent Isle · sifixes"``)."""
        if self._flavor is None:  # no install yet: the card's only game, else the card
            only = self._game.titan_ids[0] if len(self._game.titan_ids) == 1 else ""
            return self._game.part_title(self._game.part or only)
        part = self._game.part_title(self._flavor.game_id)
        if self._flavor.kind == "install" and self._flavor.default:
            return part
        return f"{part} · {self._flavor.title}"

    @Property("QVariantList", notify=savesChanged)
    def saves(self) -> list:
        """The flavor's saves (``slot``, ``name``, ``file``), when titan can read them."""
        return self._saves

    @Property("QVariantMap", notify=statusChanged)
    def status(self) -> dict:
        return self._status.to_qml()

    def follow(
        self,
        flavor: fl.Flavor | None,
        status: GameStatus,
        config_path: str | None,
        config_data: dict,
    ) -> None:
        """titan's config changed: go on with the same flavor as titan has it now (its
        install may have moved). The page, the command and what its form holds stay."""
        self._flavor, self._status, self._config_path = flavor, status, config_path
        self._config_data = dict(config_data)
        self.flavorChanged.emit()
        self.statusChanged.emit()
        self.fieldsChanged.emit()
        self._read_lists()

    @Property(bool, notify=loadingChanged)
    def loading(self) -> bool:
        return self._loading

    @Property(str, notify=errorChanged)
    def error(self) -> str:
        return self._error

    @Property(QObject, constant=True)
    def pages(self) -> DictListModel:
        """What the navigation offers (``id``, ``label``, the game's own ``term``, ``section``,
        ``count`` of commands or -1)."""
        return self._pages

    @Property(QObject, constant=True)
    def commands(self) -> DictListModel:
        return self._commands

    @Property(QObject, constant=True)
    def job(self) -> JobRunner:
        return self._job

    @Property(str, notify=pageChanged)
    def page(self) -> str:
        return self._page

    @Property("QVariantMap", notify=pageChanged)
    def pageInfo(self) -> dict:
        """The open page's row in :attr:`pages`."""
        return self._pages.get(self._pages.indexOf("id", self._page))

    @Property(str, notify=pageChanged)
    def screen(self) -> str:
        """The page whose own screen is showing (``"maps"``), or ``""`` for command forms."""
        return self._page if self._on_screen and self._has_screen(self._page) else ""

    @Property(bool, notify=pageChanged)
    def hasScreen(self) -> bool:
        return self._has_screen(self._page)

    @Slot(bool)
    def showScreen(self, on: bool) -> None:
        """Switch the open page between its own screen and all of titan's commands for it."""
        if self._has_screen(self._page) and on != self._on_screen:
            self._leave_page()
            self._on_screen, self._selected = on, None
            self._open_page()

    @Property(str, notify=queryChanged)
    def query(self) -> str:
        return self._query

    @Property("QVariantMap", notify=selectedChanged)
    def selected(self) -> dict:
        return self._selected.to_qml() if self._selected else {}

    @Property(str, constant=True)
    def outputDir(self) -> str:
        return str(self._output_dir)

    @Property("QVariantList", notify=fieldsChanged)
    def formFields(self) -> list:
        """The selected command's inputs as form fields.

        ``widget`` is ``"flag"``, ``"save"`` (pick one of the flavor's saves),
        ``"choice"`` (one of ``choices``; ``default`` is marked), ``"multi"`` (any of
        ``choices``, a repeatable option), ``"override"`` (an optional path titan fills
        itself, behind a switch) or ``"text"``; ``parent``/``showWhen`` place a field
        under the option titan groups it with (shown while that is ``"set"``, or
        ``"off"`` for a flag's alternatives); ``hint`` says what an empty field means (titan fills it from the
        flavor, titan's export folder, the default); ``fixed`` is the value the
        flavor sets (that field is shown, not edited); ``browse`` is the dialog a
        path field offers, chosen by titan's parameter kind, opening in ``start``.
        """
        command = self._selected
        if command is None:
            return []
        flavor_args = self._flavor_args()
        item_args = self._item_args()
        first = next(
            (
                s.options
                for s in self._screens.values()
                if s.command == tuple(command.argv())
            ),
            (),
        )
        resources = command.resources
        fields = []
        for param in command.params:
            if param.name == "interactive":
                continue  # a form runs titan without prompts; its wizard is titan's terminal UI
            if item_args.get(param.name) == "":
                continue  # titan: it would choose another map, or palette
            default = command.default_of(param)
            link = command.parent_of(param.name)
            meaning = param.meaning
            hint = ""
            if meaning in _FILLED_KINDS and (
                param.name in resources or meaning == "palette"
            ):
                hint = (
                    "from this flavor"
                    if self._flavor is not None
                    else "from titan's config"
                )
            elif meaning in ("output-file", "output-dir"):
                hint = "titan's export folder"
            elif meaning == "save":
                hint = (
                    "choose a save"
                    if param.required
                    else default or "the game's starting state"
                )
            elif default and not param.is_flag:
                hint = f"{default} (default)"
            required = param.required and not hint.startswith("from")
            if param.is_flag:
                widget = "flag"
            elif meaning == "save" and self._saves:
                widget = "save"
            elif param.choices:
                widget = "multi" if param.multiple else "choice"
            elif _BROWSE.get(meaning) and not required:
                widget = "override"  # titan has its own answer; a switch lets you pick another
            else:
                widget = "text"
            fixed = item_args.get(param.name) or (
                flavor_args.get(param.name, "") if param.kind == "option" else ""
            )
            if meaning == "mod" and not fixed:
                continue  # the flavor picker chooses the mod; a form doesn't offer one
            browse = _BROWSE.get(meaning, "") if widget in ("text", "override") else ""
            if meaning.startswith("output"):
                start = str(self._output_dir)
            elif meaning.startswith("install") or meaning in ("palette", "working-dir"):
                start = self._status.base
            else:
                start = ""
            fields.append(
                {
                    "name": param.name,
                    "label": command.label_of(param),
                    "flag": cmds.Command.long_opt(param)
                    if param.opts
                    else f"<{param.name}>",
                    "kind": param.kind,
                    "widget": widget,
                    "meaning": meaning,
                    "required": required,
                    "help": param.help,
                    "hint": hint,
                    "default": default,
                    "checked": param.is_flag and default.lower() == "true",
                    "parent": link[0] if link else "",
                    "set": command.set_of(
                        param.name
                    ),  # shown in that titled set's card
                    "showWhen": link[1] if link else "",
                    "fixed": fixed,
                    "primary": param.name
                    in first,  # offered first on the command's screen
                    "choices": param.choices,
                    "browse": browse,  # "open-file", "save-file", "folder" or ""
                    "start": start,  # the folder a browse dialog opens in, or ""
                }
            )
        return _nest(fields, command, first)

    def _form_values(self, values: dict, args: dict | None = None) -> dict:
        """The form's values with the chosen item's (on a page's own screen) on top, or with
        *args*; one the item leaves out ("") is dropped."""
        merged = dict(values)
        for name, value in (self._item_args() if args is None else args).items():
            if value == "":
                merged.pop(name, None)
                continue
            param = (
                next((p for p in self._selected.params if p.name == name), None)
                if self._selected
                else None
            )
            merged[name] = (
                value.lower() == "true"
                if param is not None and param.is_flag
                else value
            )
        return merged

    def _form_argv(self, values: dict, args: dict | None = None) -> list[str]:
        assert self._selected is not None
        values = self._form_values(values, args)
        user = self._selected.form_argv(values)
        given = {
            name for name, value in values.items() if value not in (None, "", False)
        }
        return self._selected.argv() + user + self._flavor_argv(self._selected, given)

    @Slot("QVariantMap", result="QVariantList")
    def shownFields(self, values: dict) -> list:
        """Names of the form fields to show for *values*: an option titan groups under
        another shows only while that one is set (or off, for a flag's alternatives)."""
        if self._selected is None:
            return []
        values = self._form_values(values)
        return [
            p.name
            for p in self._selected.params
            if self._selected.shown(p.name, values)
        ]

    @Slot(result=str)
    def exportFolder(self) -> str:
        """titan's export folder for the selected command (``titan_bridge.export_folder``)."""
        if self._selected is None:
            return ""
        group = self._selected.group or self._game.cli_group or ""
        return tb.export_folder(group, self._selected.name) if group else ""

    @Slot("QVariantMap", result=str)
    def formPreview(self, values: dict) -> str:
        """The command line :meth:`runForm` would run."""
        return "titan " + " ".join(self._form_argv(values)) if self._selected else ""

    @Slot("QVariantMap", result=bool)
    def formPrompts(self, values: dict) -> bool:
        if not self._selected:
            return False
        return self._selected.prompts(
            self._selected.form_argv(self._form_values(values))
        )

    @Slot("QVariantMap")
    def runForm(self, values: dict) -> None:
        screen = self._form_screen()
        if not self._selected or (screen is not None and not screen.ready):
            return
        self._launch(self._form_argv(values), self.formPrompts(values))

    @Slot("QVariantMap")
    def runAll(self, values: dict) -> None:
        """Run the open screen's command once for everything (its whole list, or all of an
        archive), with the form's options."""
        screen = self._form_screen()
        if screen is not None and screen.all_args is not None:
            self._launch(
                self._form_argv(values, screen.all_args), False, item=screen.all_title
            )

    @Slot("QVariantMap")
    def runText(self, values: dict) -> None:
        """Have titan write the text of the Fonts page in the open font, with the form's options."""
        screen = self._form_screen()
        if isinstance(screen, FontScreen) and screen.text_args is not None:
            self._launch(
                self._form_argv(values, screen.text_args), False, item=screen.text_title
            )

    @Property(str, notify=fieldsChanged)
    def flavorArgsText(self) -> str:
        """What the flavor adds to the selected command (``"--game si --mod sifixes"``)."""
        if not self._selected:
            return ""
        return " ".join(self._flavor_argv(self._selected, set()))

    def _flavor_args(self) -> dict[str, str]:
        if self._flavor is not None:
            return dict(self._flavor.args)
        return {"game": self._game.game_option} if self._game.game_option else {}

    def _flavor_argv(self, command: cmds.Command, given: set[str]) -> list[str]:
        """The flavor's values for the options *command* has and *given* doesn't set.
        Positional inputs (a UO client) come from the flavor's titan.toml instead."""
        argv: list[str] = []
        for name, value in self._flavor_args().items():
            param = next((p for p in command.params if p.name == name), None)
            if (
                param is None
                or param.kind != "option"
                or not param.opts
                or name in given
            ):
                continue
            argv += [cmds.Command.long_opt(param), value]
        return argv

    def _job_config(self) -> str | None:
        """The titan.toml jobs run with: the flavor's, when it changes the user's."""
        if self._flavor is not None and self._flavor.overlays:
            return str(
                fl.write_config(
                    self._flavor, self._config_data, paths.cache_root() / "flavors"
                )
            )
        return self._config_path

    # -- slots -----------------------------------------------------------
    @Slot(str)
    def selectPage(self, page_id: str) -> None:
        if page_id != self._page:
            self._leave_page()
            self._page, self._on_screen, self._selected = page_id, True, None
            self._open_page()

    def _open_page(self) -> None:
        self.pageChanged.emit()
        self._refilter()
        if self.screen:
            self._select(
                self._find(*self._screens[self.screen].command)
            )  # the screen's form

    # -- screens ----------------------------------------------------------
    @Property(QObject, constant=True)
    def maps(self) -> Screen:
        """The flavor's maps, from titan."""
        return self._maps

    @Property(QObject, constant=True)
    def palettes(self) -> PaletteScreen:
        """The flavor's palettes, from titan."""
        return self._palettes

    @Property(QObject, constant=True)
    def archives(self) -> ArchiveScreen:
        """The flavor's archives, from titan."""
        return self._archives

    @Property(QObject, constant=True)
    def sprites(self) -> PictureScreen:
        """The flavor's sets of sprites, from titan."""
        return self._sprites

    @Property(QObject, constant=True)
    def tiles(self) -> PictureScreen:
        """The flavor's sets of tiles and textures, from titan."""
        return self._tiles

    @Property(QObject, constant=True)
    def gumps(self) -> PictureScreen:
        """The flavor's sets of windows, buttons, pointers and menus, from titan."""
        return self._gumps

    @Property(QObject, constant=True)
    def scenes(self) -> PictureScreen:
        """The flavor's sets of pictures its story is told with, from titan."""
        return self._scenes

    @Property(QObject, constant=True)
    def fonts(self) -> FontScreen:
        """The flavor's fonts, from titan."""
        return self._fonts

    @Property(QObject, constant=True)
    def models(self) -> ModelScreen:
        """The flavor's sets of 3D models, from titan."""
        return self._models

    @Property(QObject, constant=True)
    def animations(self) -> AnimationScreen:
        """The flavor's sets of figures that move, from titan."""
        return self._animations

    @Property(QObject, constant=True)
    def sounds(self) -> SoundScreen:
        """The flavor's sets of sounds and speech, from titan."""
        return self._sounds

    @Property(QObject, constant=True)
    def music(self) -> SoundScreen:
        """The flavor's sets of songs, from titan."""
        return self._music

    @Property(QObject, constant=True)
    def objects(self) -> PlacedScreen:
        """What is on the flavor's maps, by kind, from titan."""
        return self._objects

    @Property(QObject, constant=True)
    def containers(self) -> PlacedScreen:
        """The containers on the flavor's maps, from titan."""
        return self._containers

    @Property(QObject, constant=True)
    def eggs(self) -> PlacedScreen:
        """The eggs and triggers on the flavor's maps, from titan."""
        return self._eggs

    @Property(QObject, constant=True)
    def npcs(self) -> PlacedScreen:
        """The people in the flavor's game, from titan."""
        return self._npcs

    @Property(QObject, constant=True)
    def schedules(self) -> PlacedScreen:
        """What the people do all day, from titan."""
        return self._schedules

    @Property(QObject, constant=True)
    def monsters(self) -> PlacedScreen:
        """The kinds of monsters in the flavor's game, from titan."""
        return self._monsters

    @Property(QObject, constant=True)
    def saved(self) -> PlacedScreen:
        """What is in the flavor's saves, from titan."""
        return self._saved

    @Property(QObject, constant=True)
    def flags(self) -> FlagsScreen:
        """The game's story flags and what its scripts do with them, from titan."""
        return self._flags

    @Property(QObject, constant=True)
    def types(self) -> PlacedScreen:
        """What is known of each kind of thing in the flavor's game, from titan."""
        return self._types

    @Property(QObject, constant=True)
    def places(self) -> PlacedScreen:
        """The towns, buildings and zones on the flavor's maps, from titan."""
        return self._places

    @Property(QObject, constant=True)
    def conversations(self) -> TextScreen:
        """What people say, from titan."""
        return self._conversations

    @Property(QObject, constant=True)
    def books(self) -> TextScreen:
        """The flavor's books, scrolls and signs, from titan."""
        return self._books

    @Property(QObject, constant=True)
    def text(self) -> TextScreen:
        """The names of things and the game's messages, from titan."""
        return self._text

    @Property(QObject, constant=True)
    def scripts(self) -> TextScreen:
        """The game's own code, from titan."""
        return self._scripts

    @Slot(str, str)
    def openMap(self, key: str, save: str) -> None:
        """Go to the Maps page, with the map *key* chosen, to render it as it is in *save* (``""``: a
        new game) where titan can."""
        self._maps.select(key)
        self.selectPage(MAPS)
        name = self._map_save_name()
        if save and name:
            self.fill.emit(name, save)

    def _map_save_name(self) -> str:
        """The parameter of titan's map command that takes a save; ``""`` = none does."""
        command = self._find(*self._maps.command) if self._maps.command else None
        return (
            next((p.name for p in command.params if p.meaning == "save"), "")
            if command
            else ""
        )

    @Slot(result=bool)
    def mapsTakeSave(self) -> bool:
        """Whether titan can render the game's maps as they are in a save."""
        return bool(self._map_save_name())

    @Slot(str, str, int)
    def openPicture(self, page: str, key: str, number: int) -> None:
        """Go to *page* (``"sprites"``, ``"tiles"``, ``"gumps"``), and look there at the picture *number*
        of the set *key*."""
        screen = self._screens.get(page)
        if isinstance(screen, PictureScreen):
            screen.go_to(key, number)
            self.selectPage(page)

    @Slot(str, result=bool)
    def hasPage(self, page: str) -> bool:
        """Whether the game has the page *page*: some have saves but no people or flags."""
        return self._pages.indexOf("id", page) >= 0

    @Slot(str, str)
    def openSave(self, slot: str, page: str) -> None:
        """Go to *page* (``"npcs"``, ``"flags"``), and look there at the save *slot*."""
        self._placed_view.set_save(slot)
        self.selectPage(page)

    @Property(str, notify=jobItemChanged)
    def jobScreen(self) -> str:
        """The screen the current or last run was started on (``"maps"``), or ``""`` for any
        other command."""
        return self._job_screen

    @Property(str, notify=jobItemChanged)
    def jobItem(self) -> str:
        """What that run works on, by name (another item may be chosen by now)."""
        return self._job_item

    def _form_screen(self) -> Screen | None:
        """The open page's screen, while the open form is its command's."""
        screen = self._screens.get(self.screen)
        if screen is None or self._selected is None:
            return None
        return screen if tuple(self._selected.argv()) == screen.command else None

    def _item_args(self) -> dict[str, str]:
        """The chosen item's values for its screen's command, on that screen only."""
        screen = self._form_screen()
        return screen.args if screen else {}

    @Slot(str)
    def setQuery(self, text: str) -> None:
        if text != self._query:
            self._query = text
            if text and self._page == OVERVIEW[0]:
                self._page = ALL[0]
                self.pageChanged.emit()
            self.queryChanged.emit()
            self._refilter()

    @Slot(int)
    def selectCommand(self, row: int) -> None:
        item = self._commands.get(row)
        if item:
            self._select(self._find(item["group"], item["name"]))

    @Slot(str, result=str)
    def preview(self, args_text: str) -> str:
        """The command line that :meth:`run` would execute."""
        if not self._selected:
            return ""
        try:
            argv = self._argv(args_text)
        except ValueError as exc:
            return f"(argument error: {exc})"
        return "titan " + " ".join(argv)

    @Slot(str, result=bool)
    def willPrompt(self, args_text: str) -> bool:
        """titan says this run asks questions, so :meth:`run` opens a terminal."""
        if not self._selected:
            return False
        try:
            user = split_args(args_text)
        except ValueError:
            return False
        return self._selected.prompts(user)

    @Slot(str)
    def run(self, args_text: str) -> None:
        if not self._selected:
            return
        try:
            argv = self._argv(args_text)
        except ValueError as exc:
            self.message.emit(f"Argument error: {exc}")
            return
        self._launch(argv, self.willPrompt(args_text))

    def _launch(self, argv: list[str], prompts: bool, item: str = "") -> None:
        assert self._selected is not None
        if prompts:
            self._run_in_terminal(argv)
        elif not self._job.running:
            screen = self._form_screen()  # said before the run shows anywhere
            self._job_screen = screen.page if screen else ""
            self._job_item = (item or screen.run_title) if screen else ""
            self.jobItemChanged.emit()
            if self._job.start(argv, self._output_dir, self._job_config()):
                self.message.emit(f"Running {self._selected.name}…")

    def _run_in_terminal(self, argv: list[str]) -> None:
        """Jobs run with stdin closed; a prompting command gets a terminal of its own."""
        assert self._selected is not None
        self._output_dir.mkdir(parents=True, exist_ok=True)
        config_path = self._job_config()
        config = ["--config", config_path] if config_path else []
        ok = platform.open_in_terminal(
            python_executable(), ["-m", "titan", *config, *argv], str(self._output_dir)
        )
        self.message.emit(
            f"{self._selected.name} opened in a terminal."
            if ok
            else "Could not open a terminal. Run the command line shown yourself."
        )

    def _argv(self, args_text: str) -> list[str]:
        assert self._selected is not None
        user = split_args(args_text)
        given = self._selected.given_params(user)
        return self._selected.argv() + user + self._flavor_argv(self._selected, given)

    def close(self) -> None:
        self._reading += 1  # nobody is left to show an answer still on its way
        for screen in self._screens.values():
            screen.close()
        self._placed_view.close()
        if self._own_player is not None:
            self._own_player.close()
        self._job.cancel()
        self._session.close()
