"""Smoke test: the QML loads with no warnings, and a workspace opens and fills.

Runs on Qt's offscreen platform, so no window appears.
"""

from __future__ import annotations

import os

import sys  # noqa: E402
from dataclasses import replace  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":  # offscreen has no font database of its own on Windows
    os.environ.setdefault(
        "QT_QPA_FONTDIR",
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"),
    )

import pytest  # noqa: E402

import titan_desktop  # noqa: E402,F401  (Windows ICU fix runs before PySide6 loads)
from PySide6.QtCore import (  # noqa: E402
    Q_ARG,
    QCoreApplication,
    QEventLoop,
    QMetaObject,
    QTimer,
    QtMsgType,
    qInstallMessageHandler,
)
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402

from titan_desktop.adapter import screens as sc  # noqa: E402
from titan_desktop.app import STYLE, load_window  # noqa: E402
from titan_desktop.backend.controller import AppController  # noqa: E402


def _wait(predicate, timeout_ms=15000):
    loop = QEventLoop()
    timer = QTimer(interval=50)
    timer.timeout.connect(lambda: predicate() and loop.quit())
    QTimer.singleShot(timeout_ms, loop.quit)
    timer.start()
    loop.exec()
    timer.stop()
    return predicate()


def test_qml_loads_and_workspace_fills(tmp_path, monkeypatch):
    # Never open real console windows from tests; a terminal run is a test failure here.
    terminals: list[list[str]] = []
    monkeypatch.setattr(
        "titan_desktop.platform.open_in_terminal",
        lambda program, args, cwd: terminals.append(args) or False,
    )
    warnings: list[str] = []

    def handler(mode, _ctx, msg):
        if mode in (
            QtMsgType.QtWarningMsg,
            QtMsgType.QtCriticalMsg,
            QtMsgType.QtFatalMsg,
        ):
            warnings.append(msg)

    # titan.toml names no game; titan finds Lazarus by itself.
    from titan import _meta

    monkeypatch.setattr(
        _meta,
        "known_installs",
        lambda game_id, config=None: [(None, False)] if game_id == "u5laz" else [],
    )
    qInstallMessageHandler(handler)
    if QQuickStyle.name() != STYLE:  # only before the process first loads Controls
        QQuickStyle.setStyle(STYLE)
    app = QGuiApplication.instance() or QGuiApplication([])
    ctl = AppController(str(tmp_path / "none.toml"))
    engine = load_window(ctl)
    assert engine.rootObjects(), warnings

    assert ctl.games.count >= 10
    # titan's config report shows on the picker; Ignore hides it (no QML warnings either way).
    from titan_desktop.adapter import titan_bridge as tb

    assert _wait(lambda: ctl._statuses), (
        "the first status pass (and its report) never landed"
    )
    cards = {c["id"]: c for c in (ctl.games.get(i) for i in range(ctl.games.count))}
    assert cards["u5"]["found"] and not cards["u5"]["configured"]
    assert not cards["md"]["found"] and not cards["md"]["configured"]
    QCoreApplication.processEvents()
    window = engine.rootObjects()[0]
    chips = [
        i.property("text") for i in _items(window.contentItem()) if i.property("tone")
    ]
    assert chips.count("FOUND") == 1 and "NOT CONFIGURED" in chips
    ctl._config_issues = [
        tb.ConfigIssue(
            "shadowed",
            "warning",
            "titan is reading an older copy of its config",
            "an old copy",
            str(tmp_path / "titan.toml"),
            "Rename it",
            True,
            "shadowed:test",
        )
    ]
    ctl.configIssuesChanged.emit()
    QCoreApplication.processEvents()
    assert [i["key"] for i in ctl.configIssues] == ["shadowed:test"]
    monkeypatch.setattr(
        ctl,
        "_settings",
        type(ctl._settings)(str(tmp_path / "s.ini"), ctl._settings.format()),
    )
    ctl.ignoreConfigIssues()
    assert ctl.configIssues == []
    # titan knows no U7 flavor, so the workspace opens without a picker. (Stubbed:
    # with no titan.toml, titan's U7 rule still finds Exult's installs on a machine.)
    from titan_desktop.adapter import flavors as fl

    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [])
    ctl.openGame("u7bg")  # an old card id; it's the U7 card now
    assert _wait(lambda: ctl.workspace is not None), "the workspace never opened"
    ws = ctl.workspace
    assert ws.game["id"] == "u7" and not ctl.picking
    assert _wait(lambda: not ws.loading), "titan command tree never loaded"
    assert ws.error == ""
    ws._job._log = "the last page's output"  # leaving a page clears titan's output
    left = []
    ws.pageLeft.connect(lambda: left.append(True))
    ws.selectPage("sprites")
    assert ws.job.log == "" and left
    assert ws.commands.count > 0
    assert ws.selected.get("name")
    assert ws.preview("STATIC/SHAPES.VGA --shape 1").startswith("titan u7 ")

    # The runner really starts titan (same interpreter) and streams its output.
    ws.run("--help")
    assert _wait(lambda: not ws.job.running and "[exit" in ws.job.log), ws.job.log
    assert ws.job.exitCode == 0, ws.job.log
    assert not terminals, terminals
    assert "Usage" in ws.job.log
    # titan's results file came back: the run's outcome drives the result InfoBar.
    assert ws.job.outcome["category"] == "ok" and ws.job.outcome["outputs"] == []
    QCoreApplication.processEvents()

    ctl.closeGame()
    QCoreApplication.processEvents()

    # Two flavors: the picker shows them; opening one scopes the workspace to it.
    from types import SimpleNamespace

    def flavor(game_id, key, title, kind, args, parent=""):
        return fl.Flavor(
            game_id,
            key,
            title,
            kind,
            "exult",
            parent,
            args,
            (),
            False,
            key == "exult",
            "",
            "",
            titan=SimpleNamespace(config={}),
        )

    found = [
        flavor("u7si", "exult", "Exult", "engine", {"game": "si"}),
        flavor(
            "u7si",
            "mod:sifixes",
            "SERPENT ISLE FIXES",
            "mod",
            {"game": "si", "mod": "sifixes"},
            "exult",
        ),
    ]
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: found)
    ctl.openGame("u7")
    assert _wait(lambda: ctl.picking and not ctl.flavorsLoading), "no flavor picker"
    assert ctl.flavors.count == 2 and ctl.flavors.get(1)["depth"] == 1
    assert ctl.flavors.get(0)["part"] == "Serpent Isle"
    ctl.openFlavor("u7si/mod:sifixes")
    ws = ctl.workspace
    assert ws is not None and ws.heading == "Serpent Isle · SERPENT ISLE FIXES"
    assert _wait(lambda: not ws.loading)
    ws.selectPage("all")
    ws.setQuery("monster-report")
    ws.selectCommand(0)
    assert ws.selected.get("name") == "monster-report"
    assert ws.flavorArgsText == "--game si --mod sifixes"
    assert ws.preview("").endswith("--game si --mod sifixes")
    assert ws.preview("--game bg").count("--game") == 1  # what you type wins
    # The form: flavor values are shown fixed; empty fields leave inputs to titan.
    fields = {f["name"]: f for f in ws.formFields}
    assert fields["game"]["fixed"] == "si" and fields["mod"]["fixed"] == "sifixes"
    assert ws.formPreview({}).endswith("monster-report --game si --mod sifixes")
    ctl.setAdvanced(True)
    assert ctl.advanced
    QCoreApplication.processEvents()
    ctl.setAdvanced(False)
    ctl.closeGame()  # back to the flavor picker

    # Maps: titan's map list drives a picker; the chosen map's values fill the form.
    maps = [
        sc.Choice("0", "Main world", {"map_num": "0"}),
        sc.Choice("02", "Map 02", {"map_num": "2"}, ("From this mod",)),
    ]
    monkeypatch.setattr(sc, "maps", lambda flavor, data: sc.Listing(tuple(maps)))
    monkeypatch.setattr(sc, "map_command", lambda game_id: ("u7", "map-render"))
    monkeypatch.setattr(sc, "map_options", lambda game_id: ("full", "view"))
    ctl.openFlavor("u7si/mod:sifixes")
    ws = ctl.workspace
    assert _wait(lambda: not ws.loading and not ws.maps.loading)
    assert ws.pages.indexOf("id", "maps") == 1  # right after Overview
    ws.selectPage("maps")
    QCoreApplication.processEvents()
    assert ws.selected.get("name") == "map-render" and ws.maps.key == "0"
    ws.maps.select("02")
    fields = {f["name"]: f for f in ws.formFields}
    assert fields["map_num"]["fixed"] == "2" and fields["mod"]["fixed"] == "sifixes"
    assert not fields["grid"]["primary"]
    # titan's layout: the area replaces "full" while it's off; resolution comes with it.
    assert (
        fields["full"]["widget"] == "flag" and fields["full"]["checked"]
    )  # on by default
    assert (fields["superchunk"]["parent"], fields["superchunk"]["showWhen"]) == (
        "full",
        "off",
    )
    assert (fields["resolution"]["parent"], fields["resolution"]["showWhen"]) == (
        "full",
        "set",
    )
    assert fields["superchunk"]["primary"]  # offered first, with its parent
    names = [f["name"] for f in ws.formFields]
    assert names.index("resolution") == names.index("full") + 1
    assert (
        fields["resolution"]["widget"] == "choice"
        and fields["resolution"]["default"] == "25"
    )
    assert fields["view"]["default"] == "classic"
    shown = ws.shownFields({})
    assert (
        "resolution" in shown and "superchunk" not in shown and "grid_size" not in shown
    )
    assert "grid_size" in ws.shownFields({"grid": True})
    assert (
        fields["grid_size"]["hint"] == "1 (default)"
    )  # placeholder wording, as in dropdowns
    assert "interactive" not in fields  # forms never run titan's terminal wizard
    assert fields["exclude"]["widget"] == "multi"
    assert fields["exclude"]["label"] == "Render exclusions"  # titan's label
    assert fields["gamedat"]["label"] == "Save"  # else the option's own name
    assert (
        fields["palette"]["widget"] == "override"
        and fields["palette"]["browse"] == "open-file"
    )
    assert (
        fields["output"]["widget"] == "override"
        and fields["output"]["hint"] == "titan's export folder"
    )
    order = [f["name"] for f in ws.formFields]
    assert order.index("output") > order.index("exclude")  # path overrides come last
    # value options with options of their own open as one switch; flags are their own
    assert (
        fields["zone_profile"]["switched"] and fields["highlight_tile_rect"]["switched"]
    )
    assert not fields["full"]["switched"] and not fields["grid"]["switched"]
    assert not fields["zone_id"]["switched"]  # a child sits in its parent's pane
    assert "superchunk" in ws.shownFields({"full": False})
    default_line = ws.formPreview({"superchunk": "85"})
    assert "--superchunk" not in default_line  # hidden under "full": sends nothing
    assert (
        "--resolution" not in default_line and "--full" not in default_line
    )  # titan's defaults
    # titan works this default out (a crop's is full size), so picking it sends it
    assert "--resolution 25" in ws.formPreview({"resolution": "25"})
    assert "--resolution 50" in ws.formPreview({"resolution": "50"})
    line = ws.formPreview({"full": False, "superchunk": "85", "resolution": "50"})
    assert "--resolution" not in line  # resolution belongs to the full world
    for part in ("--map-num 2", "--superchunk 85", "--game si", "--mod sifixes"):
        assert part in line, line
    assert "--output" not in line  # titan picks and reports the output itself
    assert not ws.formPrompts({})  # a chosen map makes it a batch run, not the wizard
    QCoreApplication.processEvents()
    ctl.closeGame()  # back to the flavors, then to the games
    assert ctl.picking and ctl.workspace is None
    ctl.closeFlavors()
    QCoreApplication.processEvents()
    assert not ctl.picking
    qInstallMessageHandler(None)
    del engine
    assert not warnings, "\n".join(warnings)
    assert app is not None


def _items(item):
    """*item* and everything drawn inside it."""
    yield item
    for child in item.childItems():
        yield from _items(child)


def _plain(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


@pytest.fixture
def desktop(monkeypatch):
    """Call it with a titan.toml: the app in a window. titan finds by itself what the
    ``machine`` fixture has. Any Qt warning fails the test."""
    from types import SimpleNamespace

    monkeypatch.setattr(
        "titan_desktop.platform.open_in_terminal",
        lambda *a: pytest.fail("a test must never open a terminal"),
    )
    warnings: list[str] = []
    qInstallMessageHandler(
        lambda mode, _ctx, msg: (
            warnings.append(msg)
            if mode
            in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg)
            else None
        )
    )
    if QQuickStyle.name() != STYLE:  # only before the process first loads Controls
        QQuickStyle.setStyle(STYLE)
    app = QGuiApplication.instance() or QGuiApplication([])
    opened = []

    def start(toml):
        ctl = AppController(str(toml))
        engine = load_window(ctl)
        window = engine.rootObjects()[0]
        opened.append((ctl, engine))

        def named(name):
            return next(
                (i for i in _items(window.contentItem()) if i.objectName() == name),
                None,
            )

        return SimpleNamespace(
            ctl=ctl, window=window, named=named, chips=lambda: _chips(window)
        )

    yield start
    for ctl, _engine in opened:
        ctl.close()
    QCoreApplication.processEvents()
    qInstallMessageHandler(None)
    opened.clear()
    assert not warnings, "\n".join(warnings)
    assert app is not None


@pytest.fixture
def maps_page(desktop, tmp_path, monkeypatch):
    """Call it with map choices: Martian Dreams' Maps page in a window, listing them."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "md",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    ui = desktop(tmp_path / "none.toml")
    ctl, window, named = ui.ctl, ui.window, ui.named

    def show(*maps):
        monkeypatch.setattr(sc, "maps", lambda flavor, data: sc.Listing(maps))
        ctl.openGame("md")
        assert _wait(
            lambda: (
                ctl.workspace
                and not ctl.workspace.loading
                and not ctl.workspace.maps.loading
            )
        )
        ctl.workspace.selectPage("maps")
        assert _wait(lambda: named("mapForm") is not None)
        return SimpleNamespace(ctl=ctl, ws=ctl.workspace, window=window, named=named)

    return show


def _chips(window):
    return [
        i.property("text")
        for i in _items(window.contentItem())
        if i.property("tone") and i.isVisible()
    ]


def test_a_game_that_is_gone_is_missing_not_configured(desktop, tmp_path):
    """One game gone and one with many wrong paths: the card says MISSING, the report keeps
    to its share of the window, and the game's own page says what to do."""
    (tmp_path / "U6").mkdir()
    (tmp_path / "U6" / "MAP").write_bytes(b"\0")
    wrong = "".join(
        f'{key} = "nope/{key}"\n'
        for key in (
            "palette",
            "chunks",
            "maptiles",
            "objtiles",
            "tileindx",
            "masktype",
            "tileflag",
            "look",
            "basetile",
            "animdata",
            "books",
            "font",
            "schedule",
            "palettes",
            "portrait_a",
            "portrait_b",
        )
    )
    toml = tmp_path / "titan.toml"
    toml.write_text(
        f'[md.game]\nbase = "{(tmp_path / "gone").as_posix()}"\n'
        f'[u6.game]\nbase = "{(tmp_path / "U6").as_posix()}"\n[u6.paths]\nmap = "MAP"\n{wrong}',
        encoding="utf-8",
    )
    ui = desktop(toml)
    assert _wait(lambda: len(ui.ctl.configIssues) == 17), ui.ctl.configIssues
    QCoreApplication.processEvents()
    cards = {
        c["id"]: c for c in (ui.ctl.games.get(i) for i in range(ui.ctl.games.count))
    }
    assert cards["md"]["gone"] and not cards["u6"]["gone"]
    chips = _chips(ui.window)
    assert (chips.count("MISSING"), chips.count("CONFIGURED")) == (1, 1)
    bar = ui.named("configBar")
    assert bar.isVisible() and bar.height() < ui.window.height() * 0.35

    ui.ctl.openGame("md")
    assert _wait(lambda: ui.ctl.workspace is not None and not ui.ctl.workspace.loading)

    def shown():
        return [
            str(i.property("text"))
            for i in _items(ui.window.contentItem())
            if i.property("text") and i.isVisible()
        ]

    assert _wait(
        lambda: "Choose a game to work with" not in shown()
    )  # the picker has faded out
    texts = shown()
    assert "folder not found" in _chips(ui.window)  # the install bar
    assert "Martian Dreams isn't where titan's config says: folder not found" in texts
    assert "Open folder" not in texts  # it would create the folder
    assert not (tmp_path / "gone").exists()


def test_the_flavor_picker_starts_on_one_that_is_there(desktop, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    def flavor(key, problems=None):
        return fl.Flavor(
            "u9",
            key,
            key,
            "install",
            "",
            "",
            {},
            (),
            False,
            key == "configured",
            "",
            "",
            problems or {},
            titan=SimpleNamespace(config={}),
        )

    gone = flavor("configured", {"root": "NOT FOUND"})
    found = [gone, flavor("steam:1"), flavor("steam:2")]
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: found)
    ui = desktop(tmp_path / "none.toml")

    def current(last=""):
        ui.ctl.settings.setValue("lastFlavor/u9", last)
        ui.ctl.openGame("u9")
        assert _wait(lambda: ui.ctl.flavors.count == 3 and not ui.ctl.flavorsLoading)
        QCoreApplication.processEvents()
        chosen = found[ui.named("flavorList").property("currentIndex")].key
        ui.ctl.closeFlavors()
        QCoreApplication.processEvents()
        return chosen

    assert current() == "steam:1"  # titan's default is gone
    assert current("u9/steam:2") == "steam:2"  # the last one used
    assert current("u9/configured") == "steam:1"  # used last, but gone now
    found[0] = flavor("configured")
    assert current() == "configured" and current("u9/no longer listed") == "configured"


def test_the_flavor_picker_offers_the_other_games_of_a_card(
    desktop, tmp_path, monkeypatch
):
    """Ultima V beside Lazarus, and Ultima III's NES version, which needs no install."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl
    from titan_desktop.adapter import titan_bridge as tb

    def flavor(game_id, key):
        return fl.Flavor(
            game_id,
            key,
            key,
            "install",
            "",
            "",
            {},
            (),
            False,
            key == "configured",
            "C:/there",
            "",
            titan=SimpleNamespace(config={}),
        )

    known = {
        "found": [flavor("u5laz", "steam:1")],
        "others": [fl.Unlisted("u5", False)],
    }
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: known["found"])
    monkeypatch.setattr(fl, "list_unlisted", lambda ids, found, data: known["others"])
    ui = desktop(tmp_path / "none.toml")
    ctl = ui.ctl

    def ready():
        assert _wait(lambda: not ctl.flavorsLoading and not ctl.setupBusy)
        QCoreApplication.processEvents()
        return [
            (row["id"], row["part"], row["offer"])
            for row in map(ctl.flavors.get, range(ctl.flavors.count))
        ]

    def current():
        return ctl.flavors.get(ui.named("flavorList").property("currentIndex"))["id"]

    # titan sees no other game: the only flavor opens, and Back leads to the games
    ctl.openGame("u5")
    assert len(ready()) == 1 and ctl.workspace.heading == "Lazarus · steam:1"
    assert _wait(lambda: not ctl.workspace.loading)
    ctl.closeGame()
    assert not ctl.picking

    # it sees one in a usual folder: the picker has a line that sets it up
    known["others"] = [fl.Unlisted("u5", False, "C:/Ultima5")]
    ctl.openGame("u5")
    assert ready() == [
        ("u5", "Warriors of Destiny", "setup"),
        ("u5laz/steam:1", "Lazarus", ""),
    ]
    assert ctl.workspace is None and ctl.flavors.get(0)["root"] == "C:/Ultima5"
    assert (
        "Set up…" in ui.chips() and current() == "u5laz/steam:1"
    )  # Enter opens what can be opened

    def use(titan_id, folder, target):
        known.update(found=[flavor("u5", "configured"), *known["found"]], others=[])
        return True, folder

    monkeypatch.setattr(
        tb,
        "setup_parts",
        lambda game, cfg: [
            {
                "gameId": titan_id,
                "title": titan_id,
                "current": "",
                "gone": "",
                "problem": "",
                "options": [],
            }
            for titan_id in game.titan_ids
        ],
    )
    monkeypatch.setattr(tb, "use_install", use)
    ctl.openFlavor("u5")
    ready()
    assert ctl.setupGame["id"] == "u5" and ctl.workspace is None
    ctl.useInstall("u5", "C:/Ultima5")
    ready()
    assert (
        ctl.setupGame == {}
    )  # closed: the game it was opened for is set up, whatever Lazarus is
    assert ready() == [
        ("u5/configured", "Warriors of Destiny", ""),
        ("u5laz/steam:1", "Lazarus", ""),
    ]
    ctl.openFlavor("u5/configured")
    assert ctl.workspace.game["cli_group"] == "u5"
    assert _wait(lambda: not ctl.workspace.loading)
    ctl.closeGame()
    assert ctl.picking  # Back leads to the choice
    ctl.closeFlavors()

    # Ultima III: the NES version is always there to choose
    known.update(
        found=[flavor("u3", "configured")], others=[fl.Unlisted("u3nes", True)]
    )
    ctl.openGame("u3")
    assert ready() == [
        ("u3/configured", "Exodus", ""),
        ("u3nes", "NES version", "free"),
    ]
    assert current() == "u3/configured" and "Set up…" not in ui.chips()
    ctl.openFlavor("u3nes")
    ws = ctl.workspace
    assert ws.heading == "NES version" and not ws.status["needsInstall"]
    assert _wait(lambda: not ws.loading)
    assert [ws.pages.get(n)["id"] for n in range(ws.pages.count)] == [
        "overview",
        "maps",
        "all",
    ]
    ws.selectPage("maps")
    assert ws.selected["name"] == "map-create" and ws.screen == "maps"
    # One button makes a map: titan takes what it needs from Serpent Isle, and draws it too.
    assert _wait(lambda: ws.maps.title == "Sosaria")
    assert ws.formPreview({}) == "titan u3 map-create --render"
    ws.maps.select("ambrosia")
    assert (
        ws.maps.title == "Ambrosia"
        and ws.formPreview({}) == "titan u3 map-create --land ambrosia --render"
    )
    assert not any(field["required"] for field in ws.formFields) and not ws.formPrompts(
        {}
    )
    ctl.reloadConfig()  # nothing in titan's config concerns it
    ready()
    assert ctl.workspace is ws and ws.selected["name"] == "map-create"
    ctl.closeGame()
    assert ctl.picking and ready() and current() == "u3nes"  # the last one used
    ctl.closeFlavors()

    # also when titan knows no other: then the game itself has the line to set it up
    known.update(
        found=[], others=[fl.Unlisted("u3", False), fl.Unlisted("u3nes", True)]
    )
    ctl.settings.setValue("lastFlavor/u3", "")
    ctl.openGame("u3")
    assert [row[2] for row in ready()] == ["setup", "free"] and current() == "u3nes"


def test_the_desktop_starts_with_a_config_titan_cannot_use(desktop, tmp_path):
    toml = tmp_path / "titan.toml"
    toml.write_text("u6 = 5\n", encoding="utf-8")
    ui = desktop(toml)
    QCoreApplication.processEvents()
    assert "u6 should be a section ([u6]), not 5" in ui.ctl.error
    assert ui.ctl.errorFile == str(toml) and ui.named("errorBar").isVisible()
    assert "SETUP" not in _chips(ui.window)  # setup can't read that file either
    ui.ctl.openGame("u6")  # still opens: commands work on files you choose
    assert _wait(lambda: ui.ctl.workspace is not None and not ui.ctl.workspace.loading)
    ui.ctl.closeGame()
    toml.write_text(
        '[u6.game]\nbase = "x"\n', encoding="utf-8"
    )  # corrected, without a restart
    assert _wait(lambda: not ui.ctl.error and ui.ctl._statuses)
    assert ui.ctl.errorFile == "" and not ui.named("errorBar").isVisible()


def test_one_game_titan_cannot_check_leaves_the_others(tmp_path, monkeypatch):
    from titan_desktop.adapter import titan_bridge as tb

    monkeypatch.setenv("TITAN_DESKTOP_HOME", str(tmp_path))
    app = QGuiApplication.instance() or QGuiApplication([])
    real = tb.game_status

    def status(game, cfg):
        if game.id == "u6":
            raise ValueError("a bug")
        return real(game, cfg)

    def no_report(explicit):
        raise ValueError("another bug")

    monkeypatch.setattr(tb, "game_status", status)
    monkeypatch.setattr(tb, "config_issues", no_report)
    ctl = AppController(str(tmp_path / "none.toml"))
    said: list[str] = []
    ctl.message.connect(said.append)
    assert _wait(lambda: ctl._statuses)
    assert ctl._statuses["u6"].problem == "a bug" and ctl._statuses["u8"].problem == ""
    assert said == [
        "titan could not check Ultima VI: a bug; titan could not check its config: another bug"
    ]
    assert app is not None


def _card(ui, game_id):
    row = next(r for r in ui.ctl.games.items() if r["id"] == game_id)
    return [name for name in ("configured", "found", "guess", "gone") if row[name]]


def _choose(ui, game_id):
    """Select a card on the picker, as a click does; its main button."""
    button = ui.named("primaryButton")
    page = button
    while page.property("currentIndex") is None:
        page = page.parentItem()
    page.setProperty("currentIndex", ui.ctl.games.indexOf("id", game_id))
    QCoreApplication.processEvents()
    return button


def _click(item):
    QMetaObject.invokeMethod(item, "clicked")
    QCoreApplication.processEvents()


def _tap(ui, item):
    """Click on *item* with the mouse."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mouseClick(ui.window, Qt.MouseButton.LeftButton, pos=middle)
    QCoreApplication.processEvents()


def _button(ui, text):
    return next(
        i
        for i in _items(ui.window.contentItem())
        if i.property("text") == text
        and i.isVisible()
        and i.property("highlighted") is not None
    )


def test_a_game_is_set_up_in_the_window(desktop, tmp_path, machine):
    """A folder titan only guesses is confirmed in the setup dialog: titan saves it in the
    config the desktop was started with (not made yet), never in the user's own."""
    game = machine.make("md", tmp_path / "MD")
    machine.usual["md"] = [game]
    toml = tmp_path / "mine.toml"
    ui = desktop(toml)
    ctl = ui.ctl
    said: list[str] = []
    ctl.message.connect(said.append)
    assert _wait(lambda: ctl._statuses)
    assert _card(ui, "md") == ["guess"] and ui.chips().count("CONFIRM FOLDER") == 1
    button = _choose(ui, "md")
    assert button.property("text") == "Set up Martian Dreams…"

    _click(button)
    assert _wait(lambda: not ctl.setupBusy) and ctl.workspace is None
    assert [o["root"] for o in ctl.setupParts[0]["options"]] == [str(game)]
    assert ctl.setupTarget == str(toml) and not ctl.setupTargetExists
    ctl.useInstall(
        "md", str(tmp_path)
    )  # not the game: the dialog says so and stays open
    assert _wait(lambda: not ctl.setupBusy)
    QCoreApplication.processEvents()
    assert (
        ui.named("setupError").isVisible() and "doesn't find the game" in ctl.setupError
    )
    assert not toml.exists() and ctl.setupGame["id"] == "md"

    _click(_button(ui, "Use this folder"))
    assert _wait(lambda: not ctl.setupGame and ctl._statuses)
    assert said[-1] == f"Martian Dreams is set up: {game}"
    assert ctl.configPath == str(toml) and _card(ui, "md") == ["configured"]
    assert _wait(
        lambda: ui.named("setupError") is None or not ui.named("setupError").isVisible()
    )
    assert _choose(ui, "md").property("text").startswith("Open Martian Dreams")
    assert not machine.user_config.exists()


def test_titan_setup_saves_in_the_config_in_use(tmp_path, monkeypatch, machine):
    app = QGuiApplication.instance() or QGuiApplication([])
    ran = []
    monkeypatch.setattr(
        "titan_desktop.platform.open_in_terminal",
        lambda program, args, cwd: ran.append(args) or True,
    )
    monkeypatch.chdir(tmp_path)
    for explicit, target in (
        (str(tmp_path / "new.toml"), tmp_path / "new.toml"),
        ("near.toml", tmp_path / "near.toml"),  # titan runs in another folder
        (None, machine.user_config),
    ):
        ctl = AppController(explicit)
        ctl.runTitanSetup()
        assert ran.pop() == ["-m", "titan", "--config", str(target), "setup"]
        assert _wait(lambda: ctl._statuses)
    assert app is not None


def test_each_part_of_ultima_vii_is_set_up(desktop, tmp_path, machine):
    bg, si = (
        machine.make(f"u7{part}", tmp_path / f"ultima7{part}") for part in ("bg", "si")
    )
    machine.exult.update(BG=bg)  # Exult's settings know it; titan.toml doesn't
    machine.usual.update(u7bg=[bg], u7si=[si])
    ui = desktop(tmp_path / "titan.toml")
    ctl = ui.ctl
    assert _wait(lambda: ctl._statuses)
    assert _card(ui, "u7") == ["found"]
    assert (
        _choose(ui, "u7").property("text").startswith("Open Ultima VII")
    )  # it works as it is

    ctl.openSetup("u7si")  # titan's own id does too
    assert _wait(lambda: not ctl.setupBusy)
    assert [p["title"] for p in ctl.setupParts] == ["The Black Gate", "Serpent Isle"]
    ctl.useInstall("u7bg", str(bg))
    assert _wait(lambda: not ctl.setupBusy and ctl._statuses)
    assert [p["current"] for p in ctl.setupParts] == [
        str(bg),
        "",
    ]  # open for the other part
    ctl.useInstall("u7si", str(si))
    assert _wait(lambda: not ctl.setupGame and ctl._statuses) and _card(ui, "u7") == [
        "configured"
    ]


def test_another_folder_for_an_open_game(desktop, tmp_path, machine):
    """Esc closes the setup dialog, not the game under it; another folder is used at once."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    old, new = (machine.make("md", tmp_path / name) for name in ("old", "new"))
    machine.usual["md"] = [old, new]
    toml = tmp_path / "titan.toml"
    toml.write_text(f'# mine\n[md.game]\nbase = "{old.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    ctl = ui.ctl
    ui.window.show()
    ui.window.requestActivate()
    ctl.openGame("md")
    assert _wait(lambda: ctl.workspace is not None and not ctl.workspace.loading)
    ws = ctl.workspace
    assert ws.status["base"] == str(old)

    ctl.openSetup("md")
    assert _wait(lambda: not ctl.setupBusy)
    (part,) = ctl.setupParts
    assert part["current"] == str(old) and [o["root"] for o in part["options"]] == [
        str(new)
    ]
    assert _wait(lambda: _button(ui, "Use this folder") is not None)
    QTest.keyClick(ui.window, Qt.Key.Key_Escape)
    assert _wait(lambda: not ctl.setupGame) and ctl.workspace is ws

    ctl.openSetup("md")
    assert _wait(lambda: not ctl.setupBusy)
    ctl.useInstall("md", str(new))
    assert _wait(lambda: not ctl.setupGame and ws.status["base"] == str(new))
    assert ctl.workspace is ws and (tmp_path / "titan.toml.bak").is_file()


def test_a_game_installed_meanwhile_shows_up(desktop, tmp_path, machine, monkeypatch):
    """Back in the window, titan looks again: quietly when nothing is new."""
    monkeypatch.setattr(AppController, "RECHECK_SECONDS", 0)
    ui = desktop(tmp_path / "none.toml")
    ctl = ui.ctl
    said, redrawn = [], []
    ctl.message.connect(said.append)
    assert _wait(lambda: ctl._statuses and not ctl._checking and ctl._groups)
    ctl.games.modelReset.connect(lambda: redrawn.append(True))

    def back():
        QCoreApplication.processEvents()
        ctl.windowActivated()
        return ctl._checking

    assert back() and _wait(lambda: not ctl._checking)
    assert not said and not redrawn
    machine.steam["md"] = [machine.make("md", tmp_path / "MD")]
    assert back() and _wait(lambda: not ctl._checking)
    assert said == ["titan found Martian Dreams"] and _card(ui, "md") == ["found"]
    assert len(redrawn) == 1
    machine.steam.clear()  # uninstalled: the card says it
    assert back() and _wait(lambda: not ctl._checking)
    assert len(said) == 1 and _card(ui, "md") == []

    ctl.openGame("u6")  # an open game isn't disturbed
    assert _wait(lambda: ctl.workspace is not None) and not back()
    assert _wait(lambda: not ctl.workspace.loading)
    ctl.closeGame()
    assert ctl._checking and _wait(lambda: not ctl._checking)  # the picker shows again
    monkeypatch.setattr(AppController, "RECHECK_SECONDS", 60)
    assert not back()  # not each time the window comes to the front


def test_the_report_offers_to_set_up_the_missing_game(desktop, tmp_path, machine):
    def base(section):
        return f'[{section}.game]\nbase = "{(tmp_path / "gone").as_posix()}"\n'

    toml = tmp_path / "titan.toml"
    toml.write_text(base("md"), encoding="utf-8")
    ui = desktop(toml)
    ctl = ui.ctl
    assert _wait(lambda: ctl.configIssues)
    QCoreApplication.processEvents()
    assert _card(ui, "md") == ["configured", "gone"]
    assert _choose(ui, "md").property("text") == "Set up Martian Dreams…"
    _click(
        next(
            i
            for i in _items(ui.named("configBar"))
            if i.property("text") == "Set up Martian Dreams…"
        )
    )
    assert ctl.setupGame["id"] == "md" and _wait(lambda: not ctl.setupBusy)
    assert ctl.setupParts[0]["gone"] == "folder not found"
    ctl.closeSetup()
    toml.write_text(
        base("md") + base("u6"), encoding="utf-8"
    )  # two games: titan setup asks for both
    assert _wait(lambda: len([i for i in ctl.configIssues if i["setup"]]) == 2)
    QCoreApplication.processEvents()
    assert ctl.issueGame == {} and _button(ui, "Run titan setup")


def test_maps_page_keeps_options_and_names_its_result(maps_page, tmp_path, monkeypatch):
    """Another map keeps the options, a result says which map it is, and every image the
    run wrote can be shown."""
    from types import SimpleNamespace

    from PySide6.QtGui import QImage

    from titan_desktop.adapter import outcome as oc

    page = maps_page(
        sc.Choice("surface", "Surface", {"full": "true"}),
        sc.Choice(
            "underground:0", "Underground level 0", {"full": "false", "dungeon": "0"}
        ),
    )
    ws, window, named = page.ws, page.window, page.named
    form = named("mapForm")

    def values():
        return dict(_plain(form.property("values")))

    def put(name, value):
        QMetaObject.invokeMethod(
            form, "set", Q_ARG("QVariant", name), Q_ARG("QVariant", value)
        )

    def shown(name, *properties):
        """The state of the visible control for one option."""
        field = next(
            i
            for i in _items(form)
            if (_plain(i.property("info")) or {}).get("name") == name and i.isVisible()
        )
        control = next(
            i
            for i in _items(field)
            if i.isVisible()
            and i.property("activeFocusOnTab")
            and all(i.property(p) is not None for p in properties)
        )
        return tuple(control.property(p) for p in properties)

    # The options stay for the next map, on screen too; paths chosen for one map don't.
    window.show()
    put("resolution", "50")
    put("objects", False)
    put("tick", "7")
    put("output", str(tmp_path / "surface.png"))
    ws.maps.select("underground:0")
    QCoreApplication.processEvents()
    assert values() == {"resolution": "50", "objects": False, "tick": "7"}
    assert shown("resolution", "displayText") == ("50",)
    assert shown("objects", "checked") == (False,)
    assert shown("tick", "text") == ("7",)
    line = ws.formPreview(values())
    assert (
        "--dungeon 0" in line and "--resolution 50" in line and "--output" not in line
    )
    # The saves coming in late rebuild the fields (a path box becomes a picker); what was set
    # stays, except a path typed for the save, which isn't one of them.
    put("savegame", "C:/typed/SAVEGAME")
    ws._saves = [{"slot": "1", "name": "First", "file": "SAVEGAME"}]
    ws.savesChanged.emit()
    ws.fieldsChanged.emit()
    QCoreApplication.processEvents()
    assert values() == {"resolution": "50", "objects": False, "tick": "7"}
    assert shown("resolution", "displayText") == ("50",) and shown("tick", "text") == (
        "7",
    )
    put("savegame", "1")
    assert shown("savegame", "currentIndex") == (1,)
    # A crop is full size unless told otherwise, so a picked 25 has to reach titan.
    assert "--resolution 25" in ws.formPreview(
        {"region": "0,0,64,64", "resolution": "25"}
    )

    # A run in progress and its result name the map they render, whichever is chosen since.
    job = ws.job

    def start(argv, cwd, config=None):
        job._proc = SimpleNamespace(kill=lambda: None)
        job._set_outcome({})
        job.runningChanged.emit()
        return True

    def finish(*outputs):
        job._proc = None
        job._set_outcome(oc.outcome(0, list(outputs)).to_qml())
        job.runningChanged.emit()
        QCoreApplication.processEvents()

    monkeypatch.setattr(job, "start", start)
    images = [str(tmp_path / name) for name in ("map.png", "map_height.png")]
    for path in images:
        assert QImage(8, 8, QImage.Format.Format_RGB32).save(path)
    page = named("resultTitle")
    while page.property("resultMap") is None:
        page = page.parentItem()
    ws.maps.select("surface")
    ws.runForm({})
    assert ws.jobItem == "Surface" and page.property("rendering")
    ws.maps.select("underground:0")
    QCoreApplication.processEvents()
    assert named("resultTitle").property("text") == "Result: Surface"
    finish(*images, str(tmp_path))
    assert ws.maps.title == "Underground level 0"
    assert named("resultTitle").property("text") == "Result: Surface"
    # Every image can be shown; the map itself comes first.
    assert page.property("image") == images[0]
    picker = named("imagePicker")
    assert picker.isVisible() and picker.property("count") == 2
    page.setProperty("imageIndex", 1)
    assert page.property("image") == images[1]
    # A command page's run (even the map command's) isn't one of this page's maps: the Maps
    # page doesn't show its image.
    ws.showScreen(False)
    ws.selectCommand(ws.commands.indexOf("name", "map-render"))
    ws.runForm({"dungeon": "1"})
    assert job.running and ws.jobItem == ""
    ws.showScreen(True)
    QCoreApplication.processEvents()
    page = named("resultTitle")
    while page.property("resultMap") is None:
        page = page.parentItem()
    assert not page.property("rendering")
    finish(images[1])
    assert page.property("image") == "" and not named("resultTitle").isVisible()


def test_pages_are_the_same_in_every_game(desktop, tmp_path, monkeypatch):
    """titan's subjects under their sections, with the game's own word; commands by action;
    titan's advanced commands only with the Advanced switch."""
    ui = desktop(tmp_path / "none.toml")
    ctl = ui.ctl
    ui.window.show()

    def opened(game_id):
        ctl.openGame(game_id)
        assert _wait(lambda: ctl.workspace is not None and not ctl.workspace.loading)
        QCoreApplication.processEvents()
        return ctl.workspace

    def rows(ws):
        return {r["id"]: r for r in ws.pages.items()}

    def commands(ws):
        return [(r["actionLabel"], r["name"]) for r in ws.commands.items()]

    ws = opened("u7")
    pages = rows(ws)
    assert (
        pages["sprites"]["label"],
        pages["sprites"]["section"],
        pages["sprites"]["term"],
    ) == ("Sprites", "Art", "shapes")
    assert "models" not in pages  # titan has no U7 command about them
    sections = [r["section"] for r in ws.pages.items() if r["section"]]
    assert sections == sorted(
        sections,
        key=[
            "Art",
            "3D",
            "Audio",
            "World",
            "Characters",
            "Saves",
            "Text",
            "Data",
        ].index,
    )
    ws.selectPage("sprites")
    QCoreApplication.processEvents()
    assert (
        ui.named("pageTitle").property("text") == "Sprites"
        and ws.pageInfo["term"] == "shapes"
    )
    found = commands(ws)
    assert ("Export", "shape-export") in found and ("Create", "shape-create") in found
    order = [action for action, _name in found]
    assert order == sorted(
        order,
        key=[
            "View",
            "Browse",
            "Search",
            "Export",
            "Render",
            "Compare",
            "Check",
            "Edit",
            "Create",
            "Convert",
        ].index,
    )
    ctl.closeGame()

    # A subject with nothing but research commands.
    from titan_desktop.adapter import commands as cmds

    commands_for = cmds.commands_for
    monkeypatch.setattr(
        cmds,
        "commands_for",
        lambda game: [
            c for c in commands_for(game) if c.subject != "scripts" or c.advanced
        ],
    )
    ws = opened("u9")
    ws.selectPage("eggs")
    before = rows(ws)["all"]["count"]
    assert "trigger-opcodes" not in [name for _action, name in commands(ws)]
    ctl.setAdvanced(True)
    assert "trigger-opcodes" in [name for _action, name in commands(ws)]
    assert rows(ws)["all"]["count"] > before and rows(ws)["scripts"]["count"] == 1
    ws.selectPage("scripts")  # nothing but research here
    assert ws.selected["name"] == "script-research-export"
    ctl.setAdvanced(False)
    assert "scripts" not in rows(ws) and ws.page == "overview" and not ws.selected
    QCoreApplication.processEvents()


def test_a_page_with_a_screen_keeps_titans_commands_beside_it(maps_page):

    page = maps_page(sc.Choice("surface", "Surface", {"full": "true"}))
    ws, named = page.ws, page.named
    page.window.show()
    halves = named("pageHalves")
    assert (ws.screen, ws.hasScreen, halves.property("currentIndex")) == (
        "maps",
        True,
        0,
    )
    assert ws.pages.indexOf("id", "maps") == 1 and ws.selected["name"] == "map-render"
    ws.showScreen(False)
    QCoreApplication.processEvents()
    assert (
        ws.page == "maps" and ws.screen == "" and halves.property("currentIndex") == 1
    )
    assert named("pageTitle").property("text") == "Maps" and named("mapForm") is None
    assert [r["name"] for r in ws.commands.items()] == ["map-render"]
    assert (
        "--full" not in ws.formPreview({}) and ws.selected["name"] == "map-render"
    )  # no map chosen here
    ws.selectPage("all")
    QCoreApplication.processEvents()
    assert not ws.hasScreen and not halves.isVisible()
    ws.selectPage("maps")  # back on its own screen
    QCoreApplication.processEvents()
    assert (
        ws.screen == "maps"
        and halves.property("currentIndex") == 0
        and named("mapForm") is not None
    )


def test_map_filter(maps_page):
    """The box over the map list: words in any order, whole numbers, and Esc or the button
    to clear it, with the chosen map staying chosen."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    page = maps_page(
        sc.Choice("r5", "Cove", {}, ("Region 5",)),
        sc.Choice("r9", "Britannia", {}, ("Region 9",)),
        sc.Choice("r19", "Covetous Level 4", {}, ("Region 19",)),
        sc.Choice("r41", "Stonegate", {}, ("Region 41",)),
        sc.Choice(
            "r164", "Copy of britannia", {}, ("Region 164", "Development/test map")
        ),
        sc.Choice("09", "Map 09", {}),
        *(sc.Choice(f"x{n}", "Filler", {}, (f"Region {n}",)) for n in range(300, 400)),
    )
    ws, named = page.ws, page.named
    box, rows, count = named("mapFilter"), named("mapList"), named("mapCount")

    def filtered(text):
        box.setProperty("text", text)
        QCoreApplication.processEvents()
        shown = _plain(rows.property("model"))
        assert rows.property("count") == len(shown)
        return [m["key"] for m in shown]

    page.window.show()
    assert count.property("text") == "106 maps" and rows.property("count") == 106
    assert (
        filtered("cove") == ["r5", "r19"] and count.property("text") == "2 of 106 maps"
    )
    assert filtered(" BRITANNIA  copy") == ["r164"]  # any order, any case
    assert filtered("test map") == ["r164"]  # the notes count too
    assert filtered("gate") == ["r41"]
    assert filtered("9") == filtered("09") == ["r9", "09"]  # not 19
    assert filtered("  ") and count.property("text") == "106 maps"

    # Nothing left: it says so, and the chosen map stays, ready to generate.
    ws.maps.select("x399")
    assert filtered("nowhere") == []
    assert named("mapEmpty").isVisible() and "nowhere" in named("mapEmpty").property(
        "text"
    )
    assert ws.maps.key == "x399" and ws.maps.title == "Filler"

    # Esc clears the box first (elsewhere it closes the game), and the list goes back to the
    # chosen map, far down it.
    page.window.requestActivate()
    box.forceActiveFocus()
    assert _wait(lambda: box.hasActiveFocus())
    QTest.keyClick(page.window, Qt.Key.Key_Escape)
    assert box.property("text") == "" and page.ctl.workspace is ws
    assert (
        _wait(lambda: rows.property("contentY") > 0)
        and not named("mapEmpty").isVisible()
    )

    filtered("cove")
    assert named("clearFilter").isVisible()
    QMetaObject.invokeMethod(named("clearFilter"), "clicked")
    assert box.property("text") == "" and not named("clearFilter").isVisible()
    QTest.keyClick(page.window, Qt.Key.Key_Escape)  # nothing to clear: the usual Esc
    assert page.ctl.workspace is None


def test_an_open_game_follows_titans_config(maps_page, monkeypatch):
    """titan.toml changes while a game is open (titan setup, a hand edit): its maps and saves
    are read again, and what was chosen stays while titan still has it."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl
    from titan_desktop.adapter import titan_bridge as tb

    def flavor(key, title, root, kind="install"):
        return fl.Flavor(
            "md",
            key,
            title,
            kind,
            "",
            "",
            {},
            (),
            True,
            key == "configured",
            root,
            "",
            titan=SimpleNamespace(config={}),
        )

    def choices(folder, *levels):
        return [
            sc.Choice(f"underground:{n}", f"Level {n}", {"dungeon": f"{folder}{n}"})
            for n in levels
        ]

    known = {"flavors": [flavor("steam:1", "Steam", "C:/Games/MD")], "saves": []}
    page = maps_page(*choices("1", 0, 1, 2))
    ctl, named = page.ctl, page.named
    ctl.closeGame()
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: known["flavors"])
    monkeypatch.setattr(sc, "maps", lambda f, data: sc.Listing(tuple(known["maps"])))
    monkeypatch.setattr(fl, "saves", lambda f, data: known["saves"])
    known["maps"] = choices("1", 0, 1, 2)
    said: list[str] = []
    ctl.message.connect(said.append)

    def settled():
        ws = ctl.workspace
        return not ctl.flavorsLoading and (
            ws is None or not (ws.loading or ws.maps.loading)
        )

    def open_maps():
        ctl.openGame("md")
        assert _wait(lambda: ctl.workspace is not None and settled())
        ctl.workspace.selectPage("maps")
        assert _wait(lambda: named("mapForm") is not None)
        return ctl.workspace

    def change(**now):
        """titan's config changed, and this is what titan knows with it."""
        known.update(now)
        said.clear()
        ctl.reloadConfig()
        assert _wait(settled)

    ws = open_maps()
    assert ws.heading.endswith("Steam")
    ws.maps.select("underground:1")
    form = named("mapForm")
    QMetaObject.invokeMethod(
        form, "set", Q_ARG("QVariant", "resolution"), Q_ARG("QVariant", "50")
    )

    # titan setup saved the install: another key, the same folder. The map's values are new.
    change(
        flavors=[flavor("configured", "Installed", "C:/Games/MD")],
        maps=choices("2", 0, 1),
        saves=[fl.SaveChoice("1", "First", "SAVEGAME")],
    )
    assert _wait(lambda: len(ws.maps.items) == 2 and ws.saves)
    assert (
        ctl.workspace is ws and ws.page == "maps" and not ws.heading.endswith("Steam")
    )
    assert ws.maps.key == "underground:1" and not said
    assert _plain(form.property("values")) == {"resolution": "50"}
    line = ws.formPreview(_plain(form.property("values")))
    assert "--dungeon 21" in line and "--resolution 50" in line

    # Nothing new for this game: the page isn't disturbed.
    disturbed = []
    ws.maps.changed.connect(lambda: disturbed.append("maps"))
    ws.savesChanged.connect(lambda: disturbed.append("saves"))
    change()
    _wait(lambda: False, timeout_ms=200)
    assert ctl.workspace is ws and not disturbed

    # The chosen map is gone (and the saves): the first one takes over, and it says so.
    change(maps=choices("3", 0, 2), saves=[])
    assert _wait(lambda: ws.maps.key == "underground:0" and not ws.saves)
    assert said[-1] == "titan no longer lists the map Level 1"

    # titan can't read its config (a typo, half saved): the open game stays as it was.
    before = ws.status
    with monkeypatch.context() as broken:
        broken.setattr(tb, "load_config", lambda explicit=None: 1 / 0)
        change(flavors=[])
        assert (
            ctl.error
            and ctl.workspace is ws
            and ws.status == before
            and len(ws.maps.items) == 2
        )

    # The install is gone. A run in progress keeps the game open; closing would cancel it.
    killed = []
    ws.job._proc = SimpleNamespace(kill=lambda: killed.append(True))
    change()
    assert ctl.workspace is ws and not killed and "stays open for the run" in said[-1]
    ws.job._proc = None
    change()
    assert ctl.workspace is None and not ctl.picking  # nothing else to open: the games
    assert "so it was closed" in said[-1] and "Steam" not in said[-1]
    page.window.show()
    QCoreApplication.processEvents()
    assert named("toast").isVisible()

    # Gone, with others left: the choice between them, and the reason is on screen there too.
    known["flavors"] = [
        flavor("client:a", "A", "C:/A", "client"),
        flavor("client:b", "B", "C:/B", "client"),
    ]
    ctl.openGame("md")
    assert _wait(lambda: ctl.picking and settled())
    ctl.openFlavor("md/client:a")
    assert _wait(settled)
    change(flavors=known["flavors"][1:])
    assert ctl.workspace is None and ctl.picking and ctl.flavors.count == 1
    assert said[-1].endswith("so it was closed")
    QCoreApplication.processEvents()
    assert named("toast").isVisible()
    ctl.closeFlavors()

    # Opened before titan knew the game, which titan setup then found: now it has its maps.
    known["flavors"] = []
    ctl.openGame("md")
    assert _wait(lambda: ctl.workspace is not None and settled())
    pages = (
        ctl.workspace.pages
    )  # no maps to pick from: just titan's commands, under World
    assert pages.get(pages.indexOf("id", "maps"))["section"] == "World"
    change(flavors=[flavor("configured", "Installed", "C:/Games/MD")])
    assert _wait(lambda: ctl.workspace.pages.indexOf("id", "maps") == 1)
    assert len(ctl.workspace.maps.items) == 2 and "titan knows" in said[-1]


def test_the_config_file_is_watched(tmp_path):
    """A typo in titan.toml, then its fix: the file is still watched in between, also when it
    isn't titan's user config. Another file in its folder changes nothing."""
    app = QGuiApplication.instance() or QGuiApplication([])
    toml = tmp_path / "mine.toml"
    toml.write_text("[u6.game]\n", encoding="utf-8")
    ctl = AppController(str(toml))
    said: list[str] = []
    ctl.message.connect(said.append)
    assert not ctl.error and ctl.configPath == str(toml)
    (tmp_path / "other.txt").write_text("not titan's", encoding="utf-8")
    _wait(lambda: said, timeout_ms=900)
    assert not said
    toml.write_text("[u6.game\n", encoding="utf-8")
    assert _wait(lambda: ctl.error)
    toml.write_text('[u6.game]\nbase = "x"\n', encoding="utf-8")
    assert _wait(lambda: not ctl.error) and ctl.configPath == str(toml)
    assert _wait(lambda: ctl._statuses)
    # Saved the way many editors do it: a new file takes the old one's place.
    (tmp_path / "new.toml").write_text('[u6.game]\nbase = "other"\n', encoding="utf-8")
    said.clear()

    def when_free(source, change):
        """*change*, which moves or deletes *source*, once titan isn't reading (Windows)."""

        def gone():
            try:
                if source.exists():
                    change()
            except PermissionError:
                pass
            return not source.exists()

        return _wait(gone)

    new = tmp_path / "new.toml"
    assert when_free(new, lambda: new.replace(toml))
    assert _wait(lambda: said) and ctl._cfg.data["u6"]["game"]["base"] == "other"
    assert when_free(toml, toml.unlink)  # gone, and back
    assert _wait(lambda: not ctl.configPath)
    toml.write_text("[u6.game]\n", encoding="utf-8")
    assert _wait(lambda: ctl.configPath == str(toml))
    assert _wait(lambda: ctl._statuses)  # nothing left running when the test ends
    assert app is not None


def test_a_late_answer_for_the_old_config_is_dropped(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from titan_desktop import catalog
    from titan_desktop.adapter import flavors as fl
    from titan_desktop.adapter.titan_bridge import GameStatus
    from titan_desktop.backend import screens, workspace as wsm

    monkeypatch.setenv("TITAN_DESKTOP_HOME", str(tmp_path))
    app = QGuiApplication.instance() or QGuiApplication([])
    asked = []
    for module in (wsm, screens):
        monkeypatch.setattr(
            module,
            "run_in_background",
            lambda fn, done, failed=None: asked.append((fn, done)),
        )
    monkeypatch.setattr(
        sc, "maps", lambda flavor, data: sc.Listing((sc.Choice("0", data["name"]),))
    )
    monkeypatch.setattr(
        sc,
        "palettes",
        lambda flavor, data: sc.Listing((sc.PaletteChoice("0", data["name"]),)),
    )
    monkeypatch.setattr(
        fl, "saves", lambda flavor, data: [fl.SaveChoice("1", data["name"], "S")]
    )
    flavor = fl.Flavor(
        "md",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        True,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    status = GameStatus(True, True)
    ws = wsm.Workspace(
        catalog.get("md"), status, None, flavor=flavor, config_data={"name": "old"}
    )
    first, asked[:] = asked[1:], []  # the first is the command tree
    ws.follow(flavor, status, None, {"name": "new"})
    for fn, done in [*asked, *first]:  # the old answers come in last
        done(fn())
    assert ws.maps.title == ws.palettes.title == "new" and [
        s["name"] for s in ws.saves
    ] == ["new"]
    ws.close()
    assert app is not None


def test_lazarus_is_named_and_its_maps_offer_no_other_map(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from titan_desktop import catalog
    from titan_desktop.adapter import flavors as fl
    from titan_desktop.adapter.titan_bridge import GameStatus
    from titan_desktop.backend.workspace import Workspace

    monkeypatch.setenv("TITAN_DESKTOP_HOME", str(tmp_path))
    app = QGuiApplication.instance() or QGuiApplication([])
    monkeypatch.setattr(
        sc,
        "maps",
        lambda flavor, data: sc.Listing(
            (
                sc.Choice(
                    "underworld", "Underworld", {"layer": "underworld", "region": ""}
                ),
                sc.Choice("region:ow-2", "ow-2", {"region": "ow-2", "layer": ""}),
            )
        ),
    )
    game = catalog.get("u5")
    flavor = fl.Flavor(
        "u5laz",
        "steam:39190",
        "Steam",
        "install",
        "",
        "",
        {},
        (),
        False,
        False,
        "",
        "Steam",
        titan=SimpleNamespace(config={}),
    )
    ws = Workspace(game, GameStatus(True, True), None, flavor=flavor)
    assert ws.heading == "Lazarus · Steam"
    assert (
        Workspace(game, GameStatus(False, True), None).heading == "Warriors of Destiny"
    )
    assert AppController._flavor_row(game, flavor, [flavor])["part"] == "Lazarus"

    assert _wait(lambda: not ws.loading and not ws.maps.loading)
    ws.selectPage("maps")
    fields = {f["name"]: f["fixed"] for f in ws.formFields}
    assert fields["layer"] == "underworld" and "region" not in fields
    # nothing is sent for it either, whatever the form still holds
    assert (
        ws.formPreview({"region": "ow-2"})
        == "titan u5laz map-render --layer underworld"
    )
    ws.maps.select("region:ow-2")
    fields = {f["name"]: f["fixed"] for f in ws.formFields}
    assert fields["region"] == "ow-2" and "layer" not in fields
    assert (
        ws.formPreview({"layer": "overworld"}) == "titan u5laz map-render --region ow-2"
    )
    ws.close()
    assert app is not None


@pytest.fixture
def palettes_page(desktop, tmp_path, monkeypatch):
    """Call it with palette choices: Martian Dreams' Palettes page in a window, listing them."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "md",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    ui = desktop(tmp_path / "none.toml")

    def show(*palettes, all_args=None):
        monkeypatch.setattr(
            sc, "palettes", lambda flavor, data: sc.Listing(palettes, all_args)
        )
        ui.ctl.openGame("md")
        assert _wait(
            lambda: (
                ui.ctl.workspace
                and not ui.ctl.workspace.loading
                and not ui.ctl.workspace.palettes.loading
            )
        )
        ui.ctl.workspace.selectPage("palettes")
        assert _wait(lambda: ui.named("swatches") is not None)
        QCoreApplication.processEvents()
        return ui

    return show


def _palette(key, title, colors=256, **more):
    ramp = tuple(f"#{i % 256:02x}{colors % 256:02x}20" for i in range(colors))
    return sc.PaletteChoice(key, title, {"file": f"{key}.pal"}, colors=ramp, **more)


def test_palettes_show_their_colours(palettes_page):
    """Every colour as a swatch, what titan knows about the chosen one, and the game's cycling."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    cycling = dict(cycles=((18, 8, "fire"),), frame_ms=20, frames=({}, {18: "#123456"}))
    ui = palettes_page(
        _palette("day", "Day", roles={255: "transparent in sprites"}, **cycling),
        _palette("hue", "Hue 33", colors=32),
        sc.PaletteChoice("bad", "Broken", error="palette data too small"),
    )
    ws, named = ui.ctl.workspace, ui.named
    assert ws.screen == "palettes" and ws.selected["name"] == "palette-export"
    assert named("screenTitle").property("text") == "Day"
    grid = named("swatches")
    assert len(_plain(grid.property("colors"))) == 256 and grid.property("rows") == 16

    ui.window.show()
    assert _wait(
        lambda: not named("primaryButton").isVisible()
    )  # the picker has faded out
    cell = grid.property("cell")
    middle = grid.mapToScene(QPoint(cell * 5 + cell // 2, cell + cell // 2)).toPoint()
    QTest.mouseClick(ui.window, Qt.MouseButton.LeftButton, pos=middle)
    assert grid.property("current") == 16 + 5
    assert named("colorHex").property("text") == "#150020"
    assert named("colorRole").property("text") == "The game cycles it with 18–25 fire"
    QTest.keyClick(ui.window, Qt.Key.Key_Down)
    QTest.keyClick(ui.window, Qt.Key.Key_Right)
    assert grid.property("current") == 38
    grid.setProperty("current", 250)
    QTest.keyClick(ui.window, Qt.Key.Key_Down)  # no row below: it stays
    assert grid.property("current") == 250
    grid.setProperty("current", 255)
    assert named("colorRole").property("text") == "Transparent in sprites"

    named("animate").setProperty("checked", True)
    assert _wait(lambda: _plain(grid.property("frame")).get("18") == "#123456")
    named("animate").setProperty("checked", False)
    assert _wait(lambda: not _plain(grid.property("frame")))

    # A UO hue has 32 colours, and is drawn in the list; a full palette isn't.
    assert len(_plain(ws.palettes.strip("hue"))) == 32 and not _plain(
        ws.palettes.strip("day")
    )
    ws.palettes.select("hue")
    QCoreApplication.processEvents()
    assert grid.property("rows") == 2 and grid.property("current") == 0
    assert not named("animate").isVisible()

    ws.palettes.select("bad")
    QCoreApplication.processEvents()
    texts = [
        i.property("text") for i in _items(ui.window.contentItem()) if i.isVisible()
    ]
    assert "Can't be read" in texts and not grid.isVisible()
    assert not named("export").property("enabled")


def test_palettes_are_exported_by_titan(palettes_page, monkeypatch):
    """Export runs titan for the chosen palette, Export all once for the whole list."""
    from titan_desktop.backend.jobs import JobRunner

    ran = []
    monkeypatch.setattr(
        JobRunner,
        "start",
        lambda self, argv, cwd, config=None: ran.append(argv) or True,
    )
    ui = palettes_page(
        _palette("a", "One"), _palette("b", "Two"), all_args={"file": "all.pal"}
    )
    ws = ui.ctl.workspace
    ws.palettes.select("b")
    _click(ui.named("export"))
    assert ran == [["md", "palette-export", "b.pal"]]
    assert (ws.jobScreen, ws.jobItem) == ("palettes", "Two")
    _click(ui.named("exportAll"))
    assert (
        ran[1] == ["md", "palette-export", "all.pal"] and ws.jobItem == "All 2 palettes"
    )

    done = {
        "code": 0,
        "category": "ok",
        "severity": "success",
        "title": "Done",
        "hint": "",
        "outputs": ["C:/out", "C:/out/two.png"],
    }
    ws.job._set_outcome(done)
    QCoreApplication.processEvents()
    bar = ui.named("exportResult")
    assert bar.isVisible() and bar.property("title") == "Exported: All 2 palettes"
    assert bar.property("message") == "C:/out"
    ws.palettes.select("a")  # another palette: that export's result goes
    QCoreApplication.processEvents()
    assert not bar.isVisible()
    # titan's other half of the page offers the same command as a plain form.
    ws.showScreen(False)
    assert ws.formPreview({"file": "mine.pal"}) == "titan md palette-export mine.pal"


def test_one_palette_offers_no_export_all(palettes_page):
    ui = palettes_page(_palette("a", "Only"))
    assert (
        not ui.named("exportAll").isVisible()
        and not ui.named("paletteFilter").isVisible()
    )
    row = ui.ctl.workspace.pages.get(ui.ctl.workspace.pages.indexOf("id", "palettes"))
    assert row["section"] == "Art" and row["count"] == -1


def test_a_palette_from_titan_is_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: its list on the page, and what Export writes."""
    base = machine.make("md", tmp_path / "MD")
    vga = bytes(part for i in range(256) for part in (i % 64, i // 4, 5))
    next(base.rglob("MDPAL")).write_bytes(vga + bytes(256))
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[md.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("md")
    assert _wait(
        lambda: (
            ui.ctl.workspace
            and not ui.ctl.workspace.loading
            and not ui.ctl.workspace.palettes.loading
        )
    )
    ws = ui.ctl.workspace
    ws.selectPage("palettes")
    assert _wait(lambda: ui.named("swatches") is not None)
    palette = ws.palettes.palette
    assert palette["colors"][1] == "#040014" and len(palette["frames"]) == 16
    assert {"start": 232, "end": 239, "name": ""} in palette["cycles"]
    offered = {f["name"] for f in ws.formFields if not f["fixed"]}
    assert "file" not in offered and {"swatch_size", "output"} <= offered

    ws.runForm({"output": str(tmp_path / "out")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "mdpal.png",
        "mdpal.txt",
    ]
    QCoreApplication.processEvents()
    bar = ui.named("exportResult")
    assert bar.isVisible() and bar.property("message").endswith("/out")


# -- Archives ----------------------------------------------------------------------------------
def _flx(path, entries, count=None):
    """An archive on disk, as titan lists it."""
    from titan.u9.flx_writer import write_flx

    write_flx(path, entries, count=count)
    return sc.ArchiveChoice(
        path.name.lower(),
        path.name,
        {"file": str(path), "archive_format": "", "entries": ""},
        ("Messages",),
        path=str(path),
        kind="FLX",
        size=path.stat().st_size,
    )


@pytest.fixture
def archives_page(desktop, tmp_path, monkeypatch):
    """Call it with archive choices: Ultima IX's Archives page in a window, listing them."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "u9",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    ui = desktop(tmp_path / "none.toml")
    ui.listings = 0

    def show(*archives):
        ui.archives = archives

        def listing(flavor, data):
            ui.listings += 1
            return sc.Listing(ui.archives, None)

        monkeypatch.setattr(sc, "archives", listing)
        ui.ctl.openGame("u9")
        assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
        assert (
            ui.listings == 0
        )  # finding them takes a while: not before the page is opened
        ui.ctl.workspace.selectPage("archives")
        _read(ui)
        ui.window.show()
        assert _wait(
            lambda: not ui.named("primaryButton").isVisible()
        )  # the picker has faded out
        return ui

    return show


def _read(ui):
    """Wait until the archive, and what its current entry holds, are on show."""
    screen = ui.ctl.workspace.archives

    def done():
        current = screen.entries.current
        return (
            not screen.loading
            and screen.archive.get("reading") is False
            and (current is None or screen.preview.get("number") == current.number)
        )

    assert _wait(done), screen.archive
    QCoreApplication.processEvents()


def _numbers(model):
    return [e.number for e in model.chosen]


def test_archives_show_what_they_hold(archives_page, tmp_path):
    """The archives, the entries of the chosen one, and an entry as text or as bytes."""
    text = _flx(
        tmp_path / "text.flx",
        {0: b"first line", 2: bytes(range(256)) * 20, 3: b"the last one"},
        5,
    )
    ui = archives_page(
        text,
        _flx(tmp_path / "one.flx", {0: b"alone"}),
        _flx(tmp_path / "none.flx", {}),
        sc.ArchiveChoice(
            "bad",
            "bad.flx",
            {"file": "bad.flx"},
            path="bad.flx",
            error="its table is cut off",
        ),
    )
    ws, named = ui.ctl.workspace, ui.named
    assert ws.screen == "archives" and ws.selected["name"] == "archive-extract"
    assert named("screenTitle").property("text") == "text.flx"
    assert (
        named("archiveFacts")
        .property("text")
        .startswith("Messages  ·  FLX  ·  3 of 5 entries used  ·  ")
    )
    assert named("entryList").property("count") == 3
    body = named("entryBody")
    assert (
        named("entryTitle").property("text"),
        named("entryLabel").property("text"),
    ) == ("Entry 0", "Text")
    assert body.property("text") == "first line"

    ws.archives.entries.pick(1)
    _read(ui)
    assert (
        named("entryTitle").property("text") == "Entry 2"
        and not named("entryLabel").isVisible()
    )
    ui.window.setWidth(
        ui.window.width() + 200
    )  # room for 16 bytes in any system's font
    assert _wait(
        lambda: body.property("text").startswith(
            "000000  00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D 0E 0F  ...."
        )
    )
    assert body.property("cursorPosition") == 0
    ui.window.setWidth(ui.window.minimumWidth())  # no room for 16 bytes a line: 8
    assert _wait(
        lambda: body.property("text").startswith(
            "000000  00 01 02 03 04 05 06 07  ...."
        )
    )

    ws.archives.select("one.flx")
    _read(ui)
    assert "1 entry" in named("archiveFacts").property("text")
    assert not named("entryFilter").isVisible() and not named("exportAll").isVisible()
    ws.archives.select("none.flx")
    _read(ui)
    assert named("entriesEmpty").property("text") == "This archive is empty"
    assert (
        not named("export").property("enabled") and not named("exportAll").isVisible()
    )
    ws.archives.select("bad")
    _read(ui)
    error = named("archiveError")
    assert error.isVisible() and error.property("message") == "its table is cut off"
    assert not named("entryList").isVisible() and not named("export").property(
        "enabled"
    )


def test_a_file_that_changed_is_read_again(archives_page, tmp_path):
    """titan's list says so when the page is opened again; a file that broke since says why."""
    path = tmp_path / "text.flx"
    ui = archives_page(_flx(path, {n: b"entry" for n in range(9)}))
    ws, screen = ui.ctl.workspace, ui.ctl.workspace.archives
    ui.named("entryFilter").setProperty("text", "3-8")
    assert screen.entries.count == 6
    ws.selectPage("palettes")  # another page and back: as it was
    ws.selectPage("archives")
    _read(ui)
    assert (
        ui.named("entryFilter").property("text") == "3-8" and screen.entries.count == 6
    )
    ui.archives = (_flx(path, {n: b"another entry" for n in range(6)}),)
    ws.selectPage("palettes")
    ws.selectPage("archives")
    assert _wait(lambda: screen.entries.total == 6)
    _read(ui)
    assert (
        ui.named("entryFilter").property("text") == "3-8" and screen.entries.count == 3
    )

    path.write_bytes(b"not an archive any more")
    screen.entries.pick(1)
    assert _wait(lambda: screen.preview.get("error"))
    QCoreApplication.processEvents()
    assert ui.named("entryError").isVisible() and not ui.named("entryBody").isVisible()


def test_entries_are_selected_as_in_explorer(archives_page, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    ctrl, shift = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
    ui = archives_page(
        _flx(tmp_path / "text.flx", {n: b"%d bottles" % n for n in range(40)})
    )
    entries, rows = ui.ctl.workspace.archives.entries, ui.named("entryList")
    assert _numbers(entries) == [0]

    def click(row, modifiers=Qt.KeyboardModifier.NoModifier):
        height = rows.property("rowHeight")
        at = rows.mapToScene(
            QPoint(30, row * height + height // 2 - int(rows.property("contentY")))
        ).toPoint()
        QTest.mouseClick(ui.window, Qt.MouseButton.LeftButton, modifiers, at)

    click(3)
    click(6, shift)
    assert _numbers(entries) == [3, 4, 5, 6]
    click(5, ctrl)
    click(9, ctrl)
    assert _numbers(entries) == [3, 4, 6, 9]
    click(1)
    assert _numbers(entries) == [1]
    QTest.keyClick(ui.window, Qt.Key.Key_Down)
    QTest.keyClick(ui.window, Qt.Key.Key_Down, shift)
    QTest.keyClick(ui.window, Qt.Key.Key_Down, shift)
    assert _numbers(entries) == [2, 3, 4]
    QTest.keyClick(ui.window, Qt.Key.Key_Up, shift)  # back: the last one goes again
    assert _numbers(entries) == [2, 3]
    QTest.keyClick(ui.window, Qt.Key.Key_End)
    assert _numbers(entries) == [39] and rows.property("contentY") > 0
    QTest.keyClick(ui.window, Qt.Key.Key_Down)  # no row below: it stays
    assert _numbers(entries) == [39]
    QTest.keyClick(ui.window, Qt.Key.Key_A, ctrl)
    assert entries.chosenCount == 40
    assert ui.named("selection").property("text").startswith("40 entries selected, ")


def test_the_entry_filter(archives_page, tmp_path):
    ui = archives_page(
        _flx(tmp_path / "a.flx", {n: b"entry" for n in range(300)}),
        _flx(tmp_path / "b.flx", {0: b"x", 1: b"y"}),
    )
    screen, box = ui.ctl.workspace.archives, ui.named("entryFilter")
    entries = screen.entries
    screen.entries.selectAll()
    box.setProperty("text", "19")  # a whole number: not 119 or 190
    assert (entries.count, _numbers(entries)) == (1, [19])
    box.setProperty("text", "100-104")
    assert (entries.count, _numbers(entries)) == (5, [100])
    box.setProperty("text", "nothing")
    QCoreApplication.processEvents()
    assert entries.count == 0 and not ui.named("export").property("enabled")
    assert ui.named("entriesEmpty").property("text") == "No entry matches “nothing”"
    assert ui.named("selection").property("text") == "Nothing selected"
    ui.ctl.workspace.runForm(
        {}
    )  # and the form can't start an export of everything by mistake
    assert not ui.ctl.workspace.job.running and not ui.ctl.workspace.jobItem
    screen.select("b.flx")  # another archive: all of it
    _read(ui)
    assert (
        box.property("text") == "" and entries.count == 2 and _numbers(entries) == [0]
    )

    named = [
        sc.Entry(0, 9, "art/floor/stone.raw"),
        sc.Entry(7, 9, "art/wall/00000112.tga"),
    ]
    entries.set_entries(tuple(named))
    assert entries.named
    for text, found in (
        ("STONE", [0]),
        ("art wall", [7]),
        ("112", [7]),
        ("12", []),
        ("7", [7]),
    ):
        entries.setFilter(text)
        assert [e.number for e in entries._rows] == found, text


def test_selected_entries_are_exported(archives_page, tmp_path, monkeypatch):
    """Export runs titan for the entries selected, Export all for the archive."""
    from titan_desktop.backend import contents as backend
    from titan_desktop.backend.jobs import JobRunner

    ran = []
    monkeypatch.setattr(
        JobRunner,
        "start",
        lambda self, argv, cwd, config=None: ran.append(argv) or True,
    )
    archive = _flx(tmp_path / "text.flx", {n: b"entry" for n in range(12)})
    ui = archives_page(archive)
    ws, entries = ui.ctl.workspace, ui.ctl.workspace.archives.entries
    export = ui.named("export")
    _click(export)
    assert ran == [["u9", "archive-extract", archive.path, "--entries", "0"]]
    assert (ws.jobScreen, ws.jobItem) == ("archives", "text.flx, entry 0")
    for row, toggle, extend in ((3, False, False), (5, False, True), (8, True, False)):
        entries.pick(row, toggle, extend)
    _click(export)
    assert ran[1][3:] == ["--entries", "3-5,8"] and ws.jobItem == "text.flx, 4 entries"
    _click(ui.named("exportAll"))
    assert (
        ran[2] == ["u9", "archive-extract", archive.path] and ws.jobItem == "text.flx"
    )
    entries.selectAll()
    _click(export)
    assert ran[3] == ran[2] and ws.jobItem == "text.flx"

    done = {
        "code": 0,
        "category": "ok",
        "severity": "success",
        "title": "Done",
        "hint": "",
        "outputs": ["C:/out", "C:/out/00.bin"],
    }
    ws.job._set_outcome(done)
    QCoreApplication.processEvents()
    bar = ui.named("exportResult")
    assert (bar.isVisible(), bar.property("title"), bar.property("message")) == (
        True,
        "Exported: text.flx",
        "C:/out",
    )

    # Windows can't take a command line of any length.
    monkeypatch.setattr(backend, "MAX_NUMBERS_TEXT", 8)
    for row in (0, 2, 4, 6, 8):
        entries.pick(row, row > 0)
    QCoreApplication.processEvents()
    assert not export.property("enabled") and ui.named("exportAll").property("enabled")
    assert "too many separate pieces" in ui.named("selection").property("text")


def test_a_disabled_export_looks_disabled(archives_page, tmp_path):
    """The game's accent colours what can be used, not what can't."""
    from PySide6.QtQml import QQmlProperty

    ui = archives_page(_flx(tmp_path / "text.flx", {0: b"a", 1: b"b"}))
    export = ui.named("export")
    accent = QQmlProperty(export, "palette.accent")
    assert _wait(
        lambda: accent.read().name() == ui.ctl.workspace.game["accent"].lower()
    )  # it fades in
    ui.named("entryFilter").setProperty("text", "nothing")
    QCoreApplication.processEvents()
    assert not export.property("enabled") and accent.read().name() == "#33333a"


def test_an_archive_from_titan_is_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: its list on the page, and what Export writes."""
    from titan.u7.flex import U7FlexArchive

    base = machine.make("u7bg", tmp_path / "BG")
    text = U7FlexArchive()
    text.records = [b"wall\0", b"", b"floor\0", b"door\0"]
    text.save(str(base / "STATIC" / "TEXT.FLX"))
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ws.selectPage("archives")
    _read(ui)
    assert sorted(i["title"] for i in ws.archives.items) == [
        "PALETTES.FLX",
        "SHAPES.VGA",
        "TEXT.FLX",
    ]
    ws.archives.select(
        next(i["key"] for i in ws.archives.items if i["title"] == "TEXT.FLX")
    )
    _read(ui)
    assert ws.archives.archive["facts"][:2] == ["Flex", "3 of 4 entries used"]
    assert ui.named("entryBody").property("text").startswith("wall")
    offered = {f["name"] for f in ws.formFields if not f["fixed"]}
    assert "output" in offered and not offered & {
        "file",
        "entries",
        "archive_format",
        "mod",
    }

    ws.archives.entries.pick(1)
    ws.archives.entries.pick(2, True)
    ws.runForm({"output": str(tmp_path / "out")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    written = {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()}
    assert sorted(v for k, v in written.items() if k[:1].isdigit()) == [
        b"door\0",
        b"floor\0",
    ], sorted(written)
    QCoreApplication.processEvents()
    bar = ui.named("exportResult")
    assert bar.isVisible() and bar.property("title") == "Exported: TEXT.FLX, 2 entries"
    assert bar.property("message").endswith("/out")


# -- Sprites, Tiles & textures, Gumps -----------------------------------------------------------
GREEN = "#00ff00"


def _sprites(
    key="objects",
    title="Objects and people",
    count=30,
    names="thing",
    palettes=(),
    broken=(),
    noun="sprite",
    palette="slot:0",
):
    """A set of 8x8 sprites as titan lists it: red, or their palette's second colour; every
    third has three frames, the last one twice as wide."""
    from PIL import Image
    from titan.pictures import Frame, Picture, PictureSet

    def draw(number, palette):
        if number in broken:
            raise ValueError("cut off")
        color = (*palette.colors[1], 255) if palette else (255, 0, 0, 255)
        frames = [Frame(Image.new("RGBA", (8, 8), color), (4, 7))]
        if number % 3 == 0:
            frames += [
                Frame(Image.new("RGBA", (8, 8), color), (4, 7), "a named frame"),
                Frame(Image.new("RGBA", (16, 8), color), (12, 7)),
            ]
        return frames

    opened = PictureSet(
        [
            Picture(100 + n, f"{names} {n}" if names else "", 1 if (100 + n) % 3 else 3)
            for n in range(count)
        ],
        draw,
    )
    return sc.PictureSet(
        key,
        title,
        {"picture_set": key, "numbers": "", "palette_name": ""},
        ("SHAPES.VGA",),
        noun=noun,
        path=f"C:/game/{key}",
        palette=palette if palettes else "",
        palettes=palettes,
        open=lambda: opened,
    )


NIGHT = (
    sc.PaletteChoice("slot:0", "Day", colors=("#000000", "#ff0000")),
    sc.PaletteChoice("slot:2", "Night", colors=("#000000", GREEN)),
)


@pytest.fixture
def pictures_page(desktop, tmp_path, monkeypatch):
    """Call it with sets of pictures: Ultima IX's Sprites page in a window, showing them, or
    another *page* for pictures."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "u9",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    ui = desktop(tmp_path / "none.toml")

    def show(*sets, page="sprites"):
        ui.sets = sets
        monkeypatch.setattr(
            sc, "pictures", lambda flavor, data, subject: sc.Listing(ui.sets, None)
        )
        ui.ctl.openGame("u9")
        assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
        ui.ctl.workspace.selectPage(page)
        ui.window.show()
        _drawn(ui)
        assert _wait(
            lambda: not ui.named("primaryButton").isVisible()
        )  # the picker has faded out
        return ui

    return show


def _drawn(ui):
    """Wait until the open page's set, and the frames of its current picture, are on show."""
    screen = ui.ctl.workspace.property(ui.ctl.workspace.screen)

    def done():
        current = screen.entries.current
        return (
            not screen.loading
            and screen.pictureSet.get("reading") is False
            and (current is None or screen.preview.get("number") == current.number)
        )

    assert _wait(done), screen.pictureSet
    QCoreApplication.processEvents()


def _shows(ui, item, color):
    """Whether *item* has *color* in the middle, in the window as drawn. Qt may leave a page
    that faded in one shade short of its colours."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor

    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    ratio = ui.window.devicePixelRatio()
    seen = ui.window.grabWindow().pixelColor(
        int(middle.x() * ratio), int(middle.y() * ratio)
    )
    return all(abs(a - b) <= 2 for a, b in zip(seen.getRgb(), QColor(color).getRgb()))


def _thumbnails(ui):
    """The grid's pictures on show, by their address without the set's token."""
    return {
        i.property("source").toString().partition("pictures/")[2].partition("/")[2]: i
        for i in _items(ui.named("pictureGrid"))
        if i.metaObject().className() == "QQuickImage"
    }


def test_sprites_show_their_pictures_and_frames(pictures_page):
    ui = pictures_page(
        _sprites(palettes=NIGHT), _sprites("portraits", "Portraits", 2, names=False)
    )
    ws, named, screen = ui.ctl.workspace, ui.named, ui.ctl.workspace.sprites
    assert ws.screen == "sprites" and ws.selected["name"] == "sprite-export"
    assert named("screenTitle").property("text") == "Objects and people"
    assert named("setFacts").property("text") == "30 sprites  ·  SHAPES.VGA"
    assert named("pictureGrid").property("count") == 30
    assert _wait(
        lambda: (
            "100/first" in _thumbnails(ui)
            and _shows(ui, _thumbnails(ui)["100/first"], "#ff0000")
        )
    )
    assert len(_thumbnails(ui)) < 40  # only what's in sight is drawn

    assert named("pictureTitle").property("text") == "thing 0"
    assert (
        named("pictureFacts").property("text")
        == "Sprite 100  ·  8 × 8 pixels  ·  anchor 4, 7"
    )
    assert (
        not named("play").isVisible() and not named("frameStrip").isVisible()
    )  # one frame
    picture = named("pictureImage")
    assert _wait(lambda: _shows(ui, picture, "#ff0000"))
    assert picture.width() == 8 * 8  # each pixel eight times as large

    screen.entries.pick(2)  # three frames, the last wider to the left of its anchor
    _drawn(ui)
    preview = named("picturePreview")
    assert (
        named("frameCount").property("text") == "Frame 0  ·  3 frames"
        and named("frameStrip").property("count") == 3
    )
    at_first = picture.x()
    preview.setProperty("current", 1)
    assert (
        named("pictureTitle").property("text") == "a named frame"
        and picture.x() == at_first
    )
    preview.setProperty("current", 2)
    assert picture.x() == 0 and picture.width() == 16 * 8 and at_first == 8 * 8
    preview.setProperty("current", 0)
    named("play").setProperty("checked", True)
    assert _wait(lambda: preview.property("current") == 2, 3000)
    screen.entries.pick(5)  # another sprite: at rest, on its first frame
    _drawn(ui)
    assert not named("play").property("checked") and preview.property("current") == 0

    screen.select("portraits")
    _drawn(ui)
    assert (
        named("pictureTitle").property("text") == "Sprite 100" and screen.palettes == []
    )
    assert not named("picturePalette").isVisible()


def test_long_names_stay_below_their_picture(pictures_page):
    ui = pictures_page(_sprites(names="congratulations, without the words, number"))
    cell_width = ui.named("pictureGrid").property("cellWidth")
    labels = [
        i
        for i in _items(ui.named("pictureGrid"))
        if "congratulations" in str(i.property("text"))
    ]
    assert labels and all(
        i.property("truncated") and i.property("contentWidth") <= cell_width
        for i in labels
    )
    assert all(i.property("lineCount") == 2 for i in labels)  # its number, and the name


def test_tiles_have_the_same_page_in_their_own_words(pictures_page):
    """What a set calls its pictures is said everywhere, and small tiles fill their boxes."""
    ui = pictures_page(
        _sprites("ground", "Ground", 30, noun="tile"),
        _sprites("walls", "Walls", 1, noun="texture"),
        page="tiles",
    )
    ws, named, screen = ui.ctl.workspace, ui.named, ui.ctl.workspace.tiles
    assert (
        ws.screen == "tiles"
        and ws.selected["name"] == "tileset-export"
        and ws.pageInfo["label"] == "Tiles & textures"
    )
    tabs = {i.property("text") for i in _items(named("pageHalves"))}
    assert "Tiles && textures" in tabs  # Qt draws && as &, and takes a single one away
    assert named("setFacts").property("text") == "30 tiles  ·  SHAPES.VGA"
    assert (
        named("pictureFacts").property("text").startswith("Tile 100  ·  8 × 8 pixels")
    )
    assert named("selection").property("text") == "Tile 100 selected, 1 frame"
    assert ws.formPreview({}) == "titan u9 tileset-export ground --tiles 100"
    assert _wait(
        lambda: (
            "100/first" in _thumbnails(ui)
            and _thumbnails(ui)["100/first"].width() == 8 * 8
        )
    )
    named("pictureFilter").setProperty("text", "nothing")
    assert named("picturesEmpty").property("text") == "No tile matches “nothing”"
    screen.select("walls")
    _drawn(ui)
    assert (
        named("setFacts").property("text") == "1 texture  ·  SHAPES.VGA"
        and screen.run_title == "Walls"
    )
    assert ws.formPreview({}) == "titan u9 tileset-export walls"

    ws.selectPage("sprites")  # the other page keeps a selection of its own
    _drawn(ui)
    ws.sprites.entries.pick(3)
    ws.selectPage("tiles")
    _drawn(ui)
    assert (
        screen.key == "walls"
        and named("setFacts").property("text") == "1 texture  ·  SHAPES.VGA"
    )
    assert [e.number for e in ws.sprites.entries.chosen] == [103]


def test_sprites_in_another_palette(pictures_page):
    """The palette chosen colours the page and is the one exported with."""
    ui = pictures_page(
        _sprites(palettes=NIGHT),
        _sprites("effects", "Effects", 4, palettes=NIGHT),
        _sprites("icons", "Icons", 4),
    )
    ws, screen, choose = (
        ui.ctl.workspace,
        ui.ctl.workspace.sprites,
        ui.named("picturePalette"),
    )
    assert choose.property("displayText") == "Day" and choose.property("count") == 2
    assert screen.args == {
        "picture_set": "objects",
        "numbers": "100",
        "palette_name": "",
    }
    assert "palette_name" not in {f["name"] for f in ws.formFields}
    choose.setProperty("currentIndex", 1)
    choose.activated.emit(1)
    _drawn(ui)
    assert _wait(
        lambda: (
            _shows(ui, ui.named("pictureImage"), GREEN)
            and _shows(ui, _thumbnails(ui)["101/first"], GREEN)
        )
    )
    assert choose.property("displayText") == "Night"
    assert (
        ws.formPreview({})
        == "titan u9 sprite-export objects --sprites 100 --palette slot:2"
    )
    screen.select("effects")  # drawn with the same palettes: it stays
    _drawn(ui)
    assert screen.palette == "slot:2" and choose.property("displayText") == "Night"
    assert screen.all_args == {
        "picture_set": "effects",
        "numbers": "",
        "palette_name": "slot:2",
    }
    screen.select("icons")  # colours of its own
    _drawn(ui)
    assert screen.palette == "" and "--palette" not in ws.formPreview({})
    assert _wait(lambda: _shows(ui, ui.named("pictureImage"), "#ff0000"))


def test_gumps_in_the_colours_the_game_shows_them_in(pictures_page):
    """A menu has palettes of its own, which no list has: they come first, and others after them."""
    ui = pictures_page(
        _sprites("menu", "Main menu", 4, palettes=NIGHT, noun="gump", palette="own"),
        _sprites("windows", "Windows", 4, palettes=NIGHT, noun="gump"),
        replace(
            _sprites("title", "Title", 4, noun="gump"), palette="own"
        ),  # no other to choose
        page="gumps",
    )
    ws, screen, choose = (
        ui.ctl.workspace,
        ui.ctl.workspace.gumps,
        ui.named("picturePalette"),
    )
    assert (
        ws.screen == "gumps"
        and ws.pageInfo["label"] == "Gumps"
        and ws.selected["name"] == "gumpset-export"
    )
    assert [p["title"] for p in screen.palettes] == ["The game's own", "Day", "Night"]
    assert choose.property("displayText") == "The game's own"
    assert ws.formPreview({}) == "titan u9 gumpset-export menu --gumps 100"
    choose.setProperty("currentIndex", 1)
    choose.activated.emit(1)
    _drawn(ui)
    assert choose.property("displayText") == "Day"
    assert (
        ws.formPreview({})
        == "titan u9 gumpset-export menu --gumps 100 --palette slot:0"
    )
    screen.select("windows")  # Day is the one these are drawn in anyway
    _drawn(ui)
    assert [p["title"] for p in screen.palettes] == [
        "Day",
        "Night",
    ] and choose.property("displayText") == "Day"
    assert ws.formPreview({}) == "titan u9 gumpset-export windows --gumps 100"
    screen.select("title")
    _drawn(ui)
    assert screen.palettes == [] and not choose.isVisible()


def test_story_pictures_have_a_page_like_the_others(desktop, tmp_path, monkeypatch):
    """In a game that has some, with titan's own commands: the page, its set, a picture and its export."""
    from titan import _meta
    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "u6",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=_meta.Flavor("u6", "configured", "Installed", "install"),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    sets = {
        "scenes": (
            _sprites(
                "introduction",
                "Introduction",
                4,
                palettes=NIGHT,
                noun="picture",
                palette="own",
            ),
        )
    }
    monkeypatch.setattr(
        sc,
        "pictures",
        lambda flavor, data, subject: sc.Listing(sets.get(subject, ()), None),
    )
    ui = desktop(tmp_path / "none.toml")
    ui.ctl.openGame("u6")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ws.selectPage("scenes")
    ui.window.show()
    _drawn(ui)
    assert ws.screen == "scenes" and ws.pageInfo["label"] == "Story pictures"
    assert ws.selected["name"] == "sceneset-export"
    assert ui.named("screenTitle").property("text") == "Introduction"
    assert [p["title"] for p in ws.scenes.palettes] == [
        "The game's own",
        "Day",
        "Night",
    ]
    assert ws.formPreview({}) == "titan u6 sceneset-export introduction --pictures 100"


def test_sprites_are_picked_by_keys_and_filter(pictures_page):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    ui = pictures_page(_sprites())
    model, grid = ui.ctl.workspace.sprites.entries, ui.named("pictureGrid")
    assert not any(
        i.objectName() == "setCount" and i.isVisible()
        for i in _items(ui.window.contentItem())
    )
    columns = grid.property("columns")
    assert columns > 3
    ui.window.requestActivate()
    grid.forceActiveFocus()

    def press(key, modifier=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(ui.window, key, modifier)
        return model.currentRow

    Key = Qt.Key
    assert [
        press(k) for k in (Key.Key_Right, Key.Key_Down, Key.Key_Left, Key.Key_Up)
    ] == [1, 1 + columns, columns, 0]
    assert (
        press(Key.Key_Up) == 0
        and press(Key.Key_End) == 29
        and press(Key.Key_Down) == 29
    )
    assert (
        press(Key.Key_Home) == 0
        and press(Key.Key_Down, Qt.KeyboardModifier.ShiftModifier) == columns
    )
    assert model.chosenCount == columns + 1
    press(Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert (
        model.chosenCount == 30
        and ui.named("selection").property("text") == "30 sprites selected, 50 frames"
    )

    ui.named("pictureFilter").setProperty("text", "105-107")
    assert _numbers(model) == [105, 106, 107] and grid.property("count") == 3
    ui.named("pictureFilter").setProperty("text", "nothing")
    assert ui.named("picturesEmpty").property("text") == "No sprite matches “nothing”"
    assert not ui.named("export").property("enabled")


def test_sprites_that_cannot_be_drawn(pictures_page):
    """A damaged sprite says so and leaves the others; so does a damaged file."""
    ui = pictures_page(
        _sprites(broken={101}),
        sc.PictureSet("bad", "Bad", {"picture_set": "bad"}, open=lambda: 1 / 0),
    )
    screen = ui.ctl.workspace.sprites
    screen.entries.pick(1)
    _drawn(ui)
    assert "cut off" in ui.named("pictureError").property("text")
    screen.entries.pick(2)
    _drawn(ui)
    assert (
        not ui.named("pictureError").isVisible()
        and ui.named("pictureImage").isVisible()
    )
    screen.select("bad")
    _drawn(ui)
    assert ui.named("setError").isVisible() and "division" in ui.named(
        "setError"
    ).property("message")
    assert not ui.named("export").property("enabled")


def test_sprites_never_hold_up_the_window(pictures_page, monkeypatch):
    """Sprites are drawn on other threads only. With another palette the old picture stays
    until the new one is there."""
    import threading

    from titan_desktop.adapter import pictures as pc

    drawn_by, may_draw = set(), threading.Event()
    draw = pc.Pictures._draw

    def slow(self, number, palette):
        drawn_by.add(threading.get_ident())
        if palette:
            may_draw.wait(10)
        return draw(self, number, palette)

    monkeypatch.setattr(pc.Pictures, "_draw", slow)
    ui = pictures_page(_sprites(count=60, palettes=NIGHT))
    screen, picture = ui.ctl.workspace.sprites, ui.named("pictureImage")
    try:
        screen.entries.pick(2)
        _drawn(ui)
        assert _wait(lambda: _shows(ui, picture, "#ff0000"))
        screen.setPalette("slot:2")
        ui.named("picturePreview").setProperty(
            "current", 1
        )  # its other frames are there too
        _wait(lambda: False, 200)
        assert ui.named("pictureTitle").property("text") == "a named frame" and _shows(
            ui, picture, "#ff0000"
        )
    finally:
        may_draw.set()
    assert _wait(lambda: _shows(ui, picture, GREEN))
    assert (
        ui.named("picturePreview").property("current") == 1
    )  # the same sprite, still on that frame
    assert drawn_by and threading.get_ident() not in drawn_by


def test_a_list_says_which_rows_changed():
    """QML asks again about each row that changed; for all of them the page would stall."""
    from titan_desktop.adapter.pictures import Picture
    from titan_desktop.backend.entries import EntryList

    model, changed = EntryList(), []
    model.set_entries(tuple(Picture(n) for n in range(100)))
    model.dataChanged.connect(
        lambda first, last, roles: changed.append((first.row(), last.row()))
    )
    asked = set()
    model.dataChanged.connect(lambda first, last, roles: asked.add(tuple(roles)))

    def after(*pick):
        changed.clear()
        model.pick(*pick)
        return changed

    assert after(5) == [(0, 0), (5, 5)]
    assert after(5) == []
    assert after(20, False, True) == [(6, 20)]
    assert after(40, True) == [(40, 40)]
    model.setFilter("0-3")
    changed.clear()
    model.selectAll()
    assert changed == [(1, 3)]
    # A row is one role, so QML asks once; its heading is another that never changes with it.
    assert {bytes(name) for name in model.roleNames().values()} == {
        b"entry",
        b"section",
    }
    assert asked == {
        tuple(role for role, name in model.roleNames().items() if name == b"entry")
    }
    assert model.data(model.index(3), next(iter(model.roleNames()))) == {
        "number": 3,
        "name": "",
        "chosen": True,
    }


def test_closed_sets_leave_nothing_behind(pictures_page):
    """A set's pictures are dropped with it, also while some are still being loaded."""
    from titan_desktop.adapter.pictures import shelf

    before = set(shelf._sets)
    ui = pictures_page(_sprites(count=400), _sprites("more", "More", 400))
    screen = ui.ctl.workspace.sprites
    for key in ("more", "objects", "more"):
        screen.select(key)
        _drawn(ui)
        assert (
            len(set(shelf._sets) - before) == 2
        )  # the set, and the sprite in the preview
    ui.ctl.closeGame()
    assert set(shelf._sets) == before


def test_sprites_from_titan_are_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: its sets on the page, and what Export writes."""
    import numpy as np
    from titan.u7.flex import U7FlexArchive
    from titan.u7.shape import U7Shape

    def shape(*colors):
        made = U7Shape()
        for color in colors:
            frame = U7Shape.Frame()
            frame.width, frame.height = 3, 2
            frame.set_hotspot_from_top_left(1, 1)
            frame.pixels = np.full((2, 3), color, np.uint8)
            made.frames.append(frame)
        return made.to_bytes()

    base = machine.make("u7bg", tmp_path / "BG")
    for name, records in (
        ("SHAPES.VGA", [bytes(64)] + [b""] * 149 + [shape(1, 2), b"", shape(3)]),
        ("FACES.VGA", [shape(4)]),
        ("GUMPS.VGA", [b"", shape(5, 6)]),
    ):
        archive = U7FlexArchive()
        archive.records = records
        archive.save(str(base / "STATIC" / name))
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ws.selectPage("sprites")
    _drawn(ui)
    assert [i["title"] for i in ws.sprites.items] == ["Objects and people", "Portraits"]
    assert [e.number for e in ws.sprites.entries._rows] == [150, 152]
    offered = {f["name"] for f in ws.formFields if not f["fixed"]}
    assert {"sheet", "scale", "output"} <= offered
    assert not offered & {"picture_set", "numbers", "palette_name", "game", "mod"}

    ws.runForm({"output": str(tmp_path / "out"), "scale": "2"})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "0150_00.png",
        "0150_01.png",
        "pictures.csv",
    ]
    QCoreApplication.processEvents()
    bar = ui.named("exportResult")
    assert (
        bar.isVisible()
        and bar.property("title") == "Exported: Objects and people, sprite 150"
    )
    assert bar.property("message").endswith("/out")

    ws.selectPage("tiles")  # its result is its own
    _drawn(ui)
    assert not ui.named("exportResult").isVisible()
    assert [i["title"] for i in ws.tiles.items] == ["Ground"] and _numbers(
        ws.tiles.entries
    ) == [0]
    ws.runAll({"output": str(tmp_path / "tiles")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert sorted(p.name for p in (tmp_path / "tiles").iterdir()) == [
        "0000_00.png",
        "pictures.csv",
    ], ws.job.log
    QCoreApplication.processEvents()
    assert ui.named("exportResult").property("title") == "Exported: Ground"

    ws.selectPage("gumps")
    _drawn(ui)
    assert [i["title"] for i in ws.gumps.items] == ["Windows and panels"] and _numbers(
        ws.gumps.entries
    ) == [1]
    ws.runAll({"output": str(tmp_path / "gumps")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert sorted(p.name for p in (tmp_path / "gumps").iterdir()) == [
        "0001_00.png",
        "0001_01.png",
        "pictures.csv",
    ], ws.job.log


# -- Fonts -------------------------------------------------------------------------------------
def _font(
    key="small",
    title="Small",
    characters="".join(map(chr, range(32, 127))),
    palettes=(),
    broken="",
):
    """A font as titan lists it: each character is a red square, 5 pixels from the one before."""
    from PIL import Image
    from titan.errors import InvalidDataError
    from titan.pictures import Font, Frame, Picture

    def draw(code, palette):
        if chr(code) in broken:
            raise InvalidDataError("cut off")
        return [
            Frame(
                Image.new(
                    "RGBA",
                    (4, 4),
                    (*palette.colors[1], 255) if palette else (255, 0, 0, 255),
                ),
                (0, 4),
            )
        ]

    opened = Font(
        [Picture(1), *(Picture(ord(c), c) for c in characters)],
        draw,
        height=6,
        advance=lambda code: 5,
        space=5,
    )
    return sc.PictureSet(
        key,
        title,
        {"picture_set": key, "numbers": "", "palette_name": "", "text": ""},
        ("FONTS.VGA",),
        noun="character",
        path=f"C:/game/{key}",
        palette="slot:0" if palettes else "",
        palettes=palettes,
        open=lambda: opened,
    )


def _wrote(ui, width):
    """Wait until the text that is this wide is on show."""
    screen = ui.ctl.workspace.fonts
    assert _wait(lambda: screen.sample.get("width") == width), screen.sample
    QCoreApplication.processEvents()


def test_fonts_are_written_in(pictures_page, monkeypatch):
    from titan_desktop.adapter.pictures import SAMPLE

    ui = pictures_page(
        _font(palettes=NIGHT), _font("digits", "Digits", "0123"), page="fonts"
    )
    ws, named, screen = ui.ctl.workspace, ui.named, ui.ctl.workspace.fonts
    assert ws.screen == "fonts" and ws.selected["name"] == "fontset-export"
    assert _texts(ui, "screenTitle", "fontCount") == ("Small", "2 fonts")
    assert (
        named("setFacts").property("text")
        == "96 characters  ·  lines 6 pixels apart  ·  FONTS.VGA"
    )
    assert _texts(ui, "pictureTitle", "selection") == (
        "A",
        "Character 65 selected",
    )  # not at the blanks before it
    _wrote(ui, 5 * len(SAMPLE) - 1)  # nothing is written yet: the font shows itself
    assert named("fontSample").isVisible() and not named("exportText").isEnabled()

    box = named("fontText")
    box.setProperty("text", "Hé\nyou")
    _wrote(ui, 14)
    assert (screen.sample["height"], screen.sample["missing"]) == (10, "é")
    assert (
        named("fontMissing").property("text") == "This font has no é"
        and named("exportText").isEnabled()
    )
    box.setProperty("text", "O")
    _wrote(ui, 4)
    assert (
        _wait(lambda: _shows(ui, named("fontSample"), "#ff0000"))
        and not named("fontMissing").isVisible()
    )
    screen.setPalette("slot:2")
    assert _wait(lambda: _shows(ui, named("fontSample"), GREEN))

    screen.select(
        "digits"
    )  # what is written stays for the next font, which hasn't got it
    _drawn(ui)
    assert _wait(lambda: screen.sample.get("missing") == "O")
    assert screen.text == "O" and _texts(ui, "pictureTitle") == ("Character 1",)
    ws.selectPage("sprites")
    ws.selectPage("fonts")
    _drawn(ui)
    assert named("fontText").property("text") == "O"

    started = []
    monkeypatch.setattr(
        ws.job, "start", lambda argv, *rest: started.append(argv) or True
    )
    screen.select("small")
    _drawn(ui)
    named("fontText").setProperty("text", "Hail\nyou")
    _wrote(ui, 19)
    _click(named("exportText"))
    assert started[-1][:5] == [
        "u9",
        "fontset-export",
        "small",
        "--text",
        "Hail\\nyou",
    ], started
    assert ws.jobItem == "Small, “Hail you”"
    _click(named("export"))  # the selected characters, as on the other pages
    assert (
        started[-1][:5] == ["u9", "fontset-export", "small", "--characters", "65"]
        and "--text" not in started[-1]
    ), started
    # Esc clears what is written before it closes the game.
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    named("fontText").forceActiveFocus()
    QTest.keyClick(ui.window, Qt.Key.Key_Escape)
    assert (
        screen.text == ""
        and ui.ctl.workspace is ws
        and not named("exportText").isEnabled()
    )


def test_a_font_with_a_damaged_character(pictures_page):
    bad = sc.PictureSet(
        "bad", "Bad", {"picture_set": "bad"}, noun="character", open=lambda: 1 / 0
    )
    ui = pictures_page(_font(broken="q"), bad, page="fonts")
    named, screen = ui.named, ui.ctl.workspace.fonts
    assert _wait(lambda: screen.sample.get("error")) and _texts(ui, "fontError") == (
        "cut off",
    )
    assert not named("fontSample").isVisible() and named("pictureGrid").isVisible()
    named("fontText").setProperty("text", "Hail")
    _wrote(ui, 19)
    assert named("fontSample").isVisible() and not named("fontError").isVisible()
    screen.select("bad")
    assert _wait(lambda: screen.pictureSet.get("error"))
    QCoreApplication.processEvents()
    assert (
        named("setError").property("title") == "titan can't read this font"
        and screen.sample == {}
    )
    assert not named("fontCard").isVisible()


def test_closed_fonts_leave_nothing_behind(pictures_page):
    from titan_desktop.adapter import pictures as pc

    ui = pictures_page(_font(), page="fonts")
    assert _wait(lambda: ui.ctl.workspace.fonts.sample.get("image"))
    ui.ctl.closeGame()
    assert _wait(lambda: not pc.shelf._sets), pc.shelf._sets


def test_a_text_is_exported_by_titan(desktop, tmp_path, machine):
    """The whole way, with titan itself: Ultima VI's letters, of which only the A is drawn."""
    from PIL import Image

    base = machine.make("u6", tmp_path / "U6")
    letters = bytearray(2048)
    letters[65 * 8 : 66 * 8] = b"\xff" * 8
    (base / "U6.CH").write_bytes(letters)
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u6.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u6")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ws.selectPage("fonts")
    ui.window.show()
    _drawn(ui)
    assert (
        ws.fonts.pictureSet["error"] == ""
        and ui.named("pictureTitle").property("text") == "A"
    )
    ui.named("fontText").setProperty("text", "AA\nA")
    assert _wait(lambda: ws.fonts.sample.get("height") == 16), ws.fonts.sample
    ws.runText({"output": str(tmp_path / "out")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    with Image.open(tmp_path / "out" / "text.png") as image:
        assert (
            image.size == (16, 16)
            and image.getpixel((15, 0))[3]
            and not image.getpixel((15, 15))[3]
        )


# -- 3D models and Animations ---------------------------------------------------
BLUE = "#0000ff"


def _flat(color, wide=1.0):
    """A coloured square as a 3D model; its front looks along Z."""
    import numpy as np
    from titan.models import Surface

    corners = np.array(
        [[[-1, -1, 0], [1, -1, 0], [1, 1, 0]], [[-1, -1, 0], [1, 1, 0], [-1, 1, 0]]],
        np.float32,
    )
    corners[:, :, 0] *= wide
    return (Surface(corners, colors=np.full((2, 3, 3), color, np.float32), lit=False),)


def _model_set(key="things", title="Things", count=6, *, noun="model", broken=()):
    """Red squares as titan lists 3D models."""
    from titan.models import Model, ModelEntry, ModelSet

    def read(number):
        if number in broken:
            raise ValueError("cut off")
        return Model(_flat((255, 0, 0)), {"textures": f"{number}, 7", "triangles": 2})

    opened = ModelSet(
        [
            ModelEntry(10 + n, f"thing {n}", "never shown" if n == 1 else "")
            for n in range(count)
        ],
        read,
    )
    return sc.ModelSet(
        key,
        title,
        {"model_set": key, "numbers": ""},
        ("sappear.flx",),
        noun=noun,
        path=f"C:/game/{key}",
        open=lambda: opened,
    )


LOOKS = ("south", "west", "north", "east")


def _figure_set(
    key="creatures",
    title="People & creatures",
    count=3,
    *,
    solid=False,
    moves=None,
    noun="creature",
    ms=60,
    draw=None,
    damaged=(),
):
    """Figures that turn from red to blue and back, as titan lists them. All walk, seen from four
    sides (west is wider), and lie, which looks the same from each; the second also has a move
    of its own."""
    from PIL import Image
    from titan.animations import Animation, AnimationSet, Figure, Move

    def picture(facing, number):
        return Image.new(
            "RGBA",
            (12 if facing == "west" else 8, 8),
            ((255, 0, 0, 255), (0, 0, 255, 255))[number % 2],
        )

    def read(number, move, facing):
        if (number, move) in damaged:
            raise ValueError("cut off")
        if solid:
            return Animation(
                [ms] * 4, pose=lambda n: _flat(((255, 0, 0), (0, 0, 255))[n % 2])
            )
        return Animation(
            [ms] * 4,
            draw=lambda n: draw(n) if draw else picture(facing, n),
            details={"source": "walk.lws"},
        )

    def does(n):
        if moves is not None:
            return moves
        own = (Move(9, "fly", LOOKS, "own"),) if n == 1 else ()
        return (
            Move(0, "walk", () if solid else LOOKS),
            *own,
            Move(4, "lie", (), "rests"),
        )

    opened = AnimationSet(
        [Figure(20 + n, f"wolf {n}", does(n)) for n in range(count)], read
    )
    args = {
        "animation_set": key,
        "numbers": "",
        "moves": "",
        **({} if solid else {"facing": ""}),
    }
    return sc.AnimationSet(
        key,
        title,
        args,
        ("anim.flx",),
        noun=noun,
        solid=solid,
        path=f"C:/game/{key}",
        open=lambda: opened,
    )


@pytest.fixture
def figures_page(desktop, tmp_path, monkeypatch):
    """Call it with sets of 3D models: Ultima IX's 3D models page in a window. With sets of figures
    that move, Ultima Online's Animations page, whose command knows sides; or another *game*'s."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    ui = desktop(tmp_path / "none.toml")

    def show(*sets, game=""):
        moving = isinstance(sets[0], sc.AnimationSet)
        game = game or ("uo" if moving else "u9")
        flavor = fl.Flavor(
            game,
            "configured",
            "Installed",
            "install",
            "",
            "",
            {},
            (),
            False,
            True,
            "",
            "",
            titan=SimpleNamespace(config={}),
        )
        monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
        monkeypatch.setattr(
            sc, "models", lambda flavor, data: sc.Listing(() if moving else sets)
        )
        monkeypatch.setattr(
            sc, "animations", lambda flavor, data: sc.Listing(sets if moving else ())
        )
        ui.ctl.openGame(game)
        assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
        ui.ctl.workspace.selectPage("animations" if moving else "models")
        ui.window.show()
        _staged(ui)
        assert _wait(
            lambda: not ui.named("primaryButton").isVisible()
        )  # the picker has faded out
        return ui

    return show


def _staged(ui):
    """Wait until the open page's set is on show, and its current model or figure on the stage."""
    screen = ui.ctl.workspace.property(ui.ctl.workspace.screen)

    def done():
        current = screen.entries.current
        return (
            not screen.loading
            and screen.figureSet.get("reading") is False
            and (current is None or screen.preview.get("number") == current.number)
            and (
                screen.stage.image
                or screen.stage.error
                or screen.preview.get("error")
                or current is None
            )
        )

    assert _wait(done), screen.figureSet
    QCoreApplication.processEvents()


def _in_list(model):
    return [entry.number for entry in model._rows]


def _still(ui):
    """Hold what moves, so that a test can look at it."""
    stage = ui.ctl.workspace.property(ui.ctl.workspace.screen).stage
    if stage.playing:
        stage.toggle()
    return stage


def _drag(ui, item, right, down=0):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    middle = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mousePress(ui.window, Qt.MouseButton.LeftButton, pos=middle)
    for part in (0.5, 1):
        QTest.mouseMove(
            ui.window, middle + QPoint(round(right * part), round(down * part))
        )
        QCoreApplication.processEvents()
    QTest.mouseRelease(
        ui.window, Qt.MouseButton.LeftButton, pos=middle + QPoint(right, down)
    )
    QCoreApplication.processEvents()


def test_models_are_seen_from_every_side(figures_page):
    ui = figures_page(
        _model_set(), _model_set("ground", "Pieces of ground", 2, noun="piece")
    )
    ws, named, screen = ui.ctl.workspace, ui.named, ui.ctl.workspace.models
    stage = screen.stage
    assert ws.screen == "models" and ws.selected["name"] == "modelset-export"
    assert named("setFacts").property("text") == "6 models  ·  sappear.flx"
    assert (
        named("figureGrid").property("count") == 6 and not named("moveList").isVisible()
    )
    grid = {
        i.property("source").toString().rpartition("/1")[2]: i
        for i in _items(named("figureGrid"))
        if i.metaObject().className() == "QQuickImage"
    }
    assert _wait(lambda: _shows(ui, grid["0/first"], "#ff0000"))
    assert named("stageTitle").property("text") == "thing 0"
    assert (
        named("stageFacts").property("text")
        == "Model 10  ·  2 × 2 × 0 (width, height, depth)  ·  2 triangles"
    )
    assert [
        i.property("text")
        for i in _items(ui.window.contentItem())
        if i.objectName() == "detail"
    ] == ["10, 7"]
    assert (
        not named("play").isVisible() and not named("side").isVisible()
    )  # it stands still

    picture, box = named("stageImage"), named("stage")
    assert _wait(lambda: _shows(ui, picture, "#ff0000"))
    assert (picture.width(), picture.height()) == (box.width(), box.height())
    assert named("stageHint").property("text").startswith("Turned 30°, from 15° above")
    _drag(ui, box, 60, -90)
    assert (stage.turn, stage.tilt) == (0, -30)
    assert named("stageHint").property("text").startswith("Turned 0°, from 30° below")
    stage.drag(0, 1000)
    assert stage.tilt == 90  # not over its head
    stage.turnBy(-170, 0)
    stage.turnBy(-20, 0)
    assert stage.turn == 170
    before = named("stageImage").property("source").toString()
    stage.zoomBy(2)
    assert stage.zoom == 2 and _wait(
        lambda: named("stageImage").property("source").toString() != before
    )
    stage.zoomBy(100)
    assert stage.zoom == 8
    screen.entries.pick(1)  # another one is seen from where the last one was
    _staged(ui)
    assert "never shown" in named("stageFacts").property("text") and stage.turn == 170
    stage.resetView()
    assert (stage.turn, stage.tilt, stage.zoom) == (30, 15, 1)

    screen.select("ground")
    _staged(ui)
    assert (
        named("setFacts").property("text").startswith("2 pieces")
        and named("selection").property("text") == "Piece 10 selected"
    )


def test_a_model_is_coarse_while_it_turns_and_sharp_at_rest(figures_page, monkeypatch):
    from titan_desktop.adapter import figures as fg

    drawn = []
    picture = fg.Show.picture

    def counted(self, number, size=(0, 0), eye=fg.Eye(), samples=1):
        drawn.append((size, round(eye.turn), samples))
        return picture(self, number, size, eye, samples)

    monkeypatch.setattr("titan_desktop.backend.stage.COARSE_PIXELS", 100 * 100)
    ui = figures_page(_model_set())
    stage, box = ui.ctl.workspace.models.stage, ui.named("stage")
    whole = [
        round(side * ui.window.devicePixelRatio())
        for side in (box.width(), box.height())
    ]
    assert _wait(lambda: [stage.imageSize.width(), stage.imageSize.height()] == whole)
    monkeypatch.setattr(fg.Show, "picture", counted)
    for _ in range(20):
        stage.drag(-2, 0)  # faster than any drawing
    assert stage.turn == 50
    assert _wait(
        lambda: (
            [stage.imageSize.width(), stage.imageSize.height()] == whole
            and drawn[-1][1:] == (50, 2)
        )
    )
    coarse = [shot for shot in drawn if shot[2] == 1]
    assert 1 <= len(coarse) < 10 and all(
        width * height < 11_000 for (width, height), _turn, _samples in coarse
    )
    assert len(drawn) - len(coarse) == 1


def test_a_figure_moves_and_can_be_held(figures_page):
    ui = figures_page(_figure_set())
    ws, named, screen = ui.ctl.workspace, ui.named, ui.ctl.workspace.animations
    stage, picture = screen.stage, named("stageImage")
    assert ws.screen == "animations" and ws.selected["name"] == "animset-export"
    assert named("setFacts").property("text") == "3 creatures  ·  7 moves  ·  anim.flx"
    assert (
        named("stageFacts").property("text")
        == "Creature 20  ·  walk  ·  4 pictures, 0.2 s"
    )
    seen = set()
    stage.imageChanged.connect(lambda: seen.add(stage.number))
    assert stage.playing and _wait(lambda: seen == {0, 1, 2, 3}, 3000)
    assert named("play").property("text") == "Pause"
    _click(named("play"))
    assert not stage.playing and named("play").property("text") == "Play"
    held = stage.number
    _wait(lambda: False, 200)
    assert stage.number == held
    stage.seek(2)
    assert _wait(lambda: stage.number == 2 and _shows(ui, picture, "#ff0000"))
    assert (
        stage.timeText == "0.1 / 0.2 s" and named("stagePlace").property("value") == 2
    )
    stage.step(1)
    assert _wait(lambda: stage.number == 3 and _shows(ui, picture, BLUE))
    stage.step(1)
    assert _wait(lambda: stage.number == 0)  # around
    stage.toggle()
    assert _wait(lambda: stage.number == 2, 3000)


def test_the_moves_of_a_figure(figures_page):
    ui = figures_page(
        _figure_set(), _figure_set("effects", "Effects", 4, moves=[], noun="effect")
    )
    screen, named = ui.ctl.workspace.animations, ui.named
    _still(ui)
    assert _in_list(screen.moves) == [0, 4] and named("moveList").isVisible()
    screen.moves.pick(1)
    assert _wait(lambda: screen.preview["move"] == "lie")
    assert (
        named("stageFacts").property("text")
        == "Creature 20  ·  lie (rests)  ·  4 pictures, 0.2 s"
    )
    screen.entries.pick(1)  # the next one does the same
    _staged(ui)
    assert _in_list(screen.moves) == [0, 9, 4] and screen.preview["move"] == "lie"
    named("moveFilter").setProperty("text", "own")  # what is said of a move counts too
    assert _in_list(screen.moves) == [9] and _wait(
        lambda: screen.preview["move"] == "fly"
    )
    screen.entries.pick(2)  # this one has no such move: all it has are listed
    _staged(ui)
    assert (
        _in_list(screen.moves) == [0, 4] and named("moveFilter").property("text") == ""
    )
    assert screen.preview["move"] == "walk"
    named("moveFilter").setProperty("text", "li")
    screen.entries.pick(0)  # and this one has: the filter stays
    _staged(ui)
    assert (
        _in_list(screen.moves) == [4] and named("moveFilter").property("text") == "li"
    )


def test_figures_with_a_single_move_need_no_list_of_them(figures_page):
    from titan.animations import Move

    ui = figures_page(
        _figure_set("effects", "Effects", 4, moves=(Move(0),), noun="effect")
    )
    screen = ui.ctl.workspace.animations
    assert not ui.named("moveList").isVisible() and not ui.named("side").isVisible()
    assert ui.named("setFacts").property("text") == "4 effects  ·  anim.flx"
    assert ui.named("selection").property("text") == "Effect 20 selected"
    assert screen.args == {
        "animation_set": "effects",
        "numbers": "20",
        "moves": "",
        "facing": "",
    }


def test_a_figure_is_seen_from_its_sides(figures_page):
    ui = figures_page(_figure_set())
    screen, named = ui.ctl.workspace.animations, ui.named
    stage = _still(ui)
    assert screen.side == "south" and named("side").property("displayText") == "south"
    assert (
        named("selection").property("text")
        == "Creature 20 selected, “walk” from the south"
    )
    stage.seek(2)
    screen.setSide("west")
    assert _wait(lambda: stage.imageSize.width() == 12)
    assert (
        stage.number == 2 and named("side").property("displayText") == "west"
    )  # where it was
    _drag(ui, named("stage"), 50)
    assert screen.side == "south"
    _drag(ui, named("stage"), -100)
    assert screen.side == "north" and _wait(lambda: stage.imageSize.width() == 8)
    screen.moves.pick(1)  # it lies: the same from everywhere
    assert _wait(lambda: screen.preview["move"] == "lie")
    assert screen.sides == [] and not named("side").isVisible()
    screen.entries.pick(1)
    screen.moves.pick(0)
    _staged(ui)
    assert screen.side == "north"  # still


def test_what_an_export_of_moves_writes(figures_page, monkeypatch):
    ui = figures_page(_figure_set())
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.animations, ui.named
    _still(ui)
    whole = {"animation_set": "creatures", "numbers": "", "moves": "", "facing": ""}
    assert screen.args == {**whole, "numbers": "20", "moves": "0", "facing": "south"}
    assert screen.run_title == "People & creatures, creature 20, walk"
    assert (
        ws.formPreview({})
        == "titan uo animset-export creatures --figures 20 --moves 0 --facing south"
    )
    offered = {f["name"] for f in ws.formFields if not f["fixed"]}
    assert {"output_format", "scale", "output"} <= offered
    assert not offered & {"animation_set", "numbers", "moves"}
    screen.entries.pick(2, True, False)
    assert (
        named("selection").property("text")
        == "2 creatures selected, “walk” from the south"
    )
    screen.moves.selectAll()
    assert screen.args == {**whole, "numbers": "20,22", "facing": "south"}
    assert (
        named("selection").property("text")
        == "2 creatures selected, all moves from the south"
    )
    _tap(ui, named("everySide"))
    assert named("everySide").property("checked") and "from every side" in named(
        "selection"
    ).property("text")
    assert screen.args == {**whole, "numbers": "20,22"} and screen.all_args == whole
    screen.setEverySide(False)
    assert screen.all_args == {**whole, "facing": "south"}

    runs = []
    monkeypatch.setattr(ws, "_launch", lambda argv, prompts, item="": runs.append(argv))
    _click(named("exportAll"))
    assert runs[-1] == ["uo", "animset-export", "creatures", "--facing", "south"]
    monkeypatch.setattr("titan_desktop.backend.figures.MANY", 6)
    assert screen.tooManyToWrite(True) == 7 and screen.tooManyToWrite(False) == 0
    _click(named("exportAll"))
    dialogs = [
        i
        for i in _items(ui.window.contentItem())
        if "takes titan a long time" in str(i.property("text"))
    ]
    assert dialogs and len(runs) == 1  # asked first


def test_solid_figures_turn_while_they_move(figures_page):
    ui = figures_page(_figure_set(solid=True, noun="figure"), game="u9")
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.animations, ui.named
    stage = screen.stage
    seen = set()
    stage.imageChanged.connect(lambda: seen.add(stage.number))
    assert _wait(lambda: seen == {0, 1, 2, 3}, 5000)
    _drag(ui, named("stage"), 20)
    assert stage.turn == 20 and stage.playing and not named("side").isVisible()
    assert screen.args == {
        "animation_set": "creatures",
        "numbers": "20",
        "moves": "0",
        "turn": "20",
        "tilt": "15",
    }
    assert "turn" not in {f["name"] for f in ws.formFields if not f["fixed"]}
    _still(ui)
    assert _wait(
        lambda: (
            stage.imageSize.width()
            == round(named("stage").width() * ui.window.devicePixelRatio())
        )
    )
    assert screen.tooManyToWrite(True) == 0


def test_what_comes_too_late_is_left_out(figures_page, monkeypatch):
    """The move goes on by the clock while titan draws slowly; once all is drawn nothing is missing."""
    import time

    from PIL import Image

    drawn = []

    def slow(number):
        drawn.append(number)
        time.sleep(0.15)
        picture = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
        picture.putpixel((0, 0), (0, 0, 255, 255))
        return picture

    ui = figures_page(_figure_set(count=1, draw=slow, ms=60))
    stage, shown = ui.ctl.workspace.animations.stage, []
    assert _wait(lambda: len(set(drawn)) == 4, 5000)
    _wait(lambda: False, 300)
    stage.imageChanged.connect(lambda: shown.append(stage.number))
    _wait(lambda: False, 700)
    assert set(shown) == {0, 1, 2, 3} and all(
        (b - a) % 4 in (1, 2) for a, b in zip(shown, shown[1:])
    )
    assert sorted(drawn) == [
        0,
        0,
        1,
        2,
        3,
    ]  # each once for the stage, and the thumbnail's own


def test_nothing_moves_that_nobody_sees(figures_page):
    from titan_desktop.adapter.pictures import shelf
    from titan_desktop.backend import stage as st

    before = set(shelf._sets)
    ui = figures_page(_figure_set())
    ws, stage, changed = ui.ctl.workspace, ui.ctl.workspace.animations.stage, []
    ws.selectPage("sprites")
    _wait(lambda: False, 150)
    stage.imageChanged.connect(lambda: changed.append(True))
    _wait(lambda: False, 300)
    assert not changed and stage.playing
    ws.selectPage("animations")  # and it goes on
    assert _wait(lambda: len(changed) > 3, 3000)
    ws.showScreen(False)  # titan's commands for the same subject
    _wait(lambda: False, 150)
    changed.clear()
    _wait(lambda: False, 300)
    assert not changed
    ui.ctl.closeGame()
    assert set(shelf._sets) == before and not st._on_show


def _films(count=2, *, pictures=100, silent=(), fails=False):
    """Films of *pictures* pictures, 50 ms each, all but the *silent* ones with a sound."""
    from PIL import Image
    from titan.animations import Animation, AnimationSet, Figure, Move
    from titan.audio import wav_file

    def sound():
        if fails:
            raise ValueError("no sound in it")
        return wav_file(b"\x80" * 8000, 8000)

    def read(number, move, facing):
        return Animation(
            [50] * pictures,
            lambda n: Image.new("RGBA", (8, 8), (n % 256, 0, 0, 255)),
            sound=None if number in silent else sound,
        )

    opened = AnimationSet(
        [Figure(n, f"film {n}", (Move(0),)) for n in range(count)], read
    )
    return sc.AnimationSet(
        "cutscenes",
        "Cutscenes",
        {"animation_set": "cutscenes", "numbers": "", "moves": ""},
        ("intro.dat",),
        noun="cutscene",
        path="C:/game/Movies",
        open=lambda: opened,
    )


def test_a_film_is_heard_when_its_sound_is_turned_on(figures_page, silence):
    ui = figures_page(_films(3, silent=(1,)))
    screen, named = ui.ctl.workspace.animations, ui.named
    stage, track, player = screen.stage, screen.soundtrack, ui.ctl.player
    button = named("stageSound")
    assert button.isVisible() and button.property("text") == "Sound off"
    _wait(lambda: False, 200)
    assert not silence and stage.playing  # nothing is heard unasked
    stage.seek(60)
    _click(button)
    assert button.property("text") == "Sound on"
    assert _wait(lambda: silence)
    [engine] = silence
    assert engine.data[:4] == b"RIFF" and engine.path.name == "0_0.wav"
    assert _wait(
        lambda: engine.position() > 3 and abs(engine.position() - stage.place) < 0.1
    )  # it joined the film
    stage.toggle()
    assert _wait(lambda: player.state == "paused")
    stage.seek(20)
    assert _wait(lambda: engine.position() == 1.0)
    stage.toggle()
    assert _wait(
        lambda: (
            player.state == "playing"
            and 1 < engine.position() < 2
            and abs(engine.position() - stage.place) < 0.1
        )
    )
    screen.entries.pick(1)  # a silent one
    _staged(ui)
    assert (
        _wait(lambda: engine.calls[-1] == ("close",))
        and not button.isVisible()
        and track.on
    )
    screen.entries.pick(2)
    _staged(ui)
    assert (
        _wait(lambda: len(silence) == 2 and silence[1].playing()) and button.isVisible()
    )
    assert silence[1].path.name == "2_0.wav"
    ui.ctl.workspace.selectPage("sprites")
    assert _wait(lambda: silence[1].calls[-1] == ("close",))
    ui.ctl.workspace.selectPage("animations")
    assert _wait(lambda: len(silence) == 3 and silence[2].playing())
    _click(named("stageSound"))
    assert _wait(lambda: silence[2].calls[-1] == ("close",)) and stage.playing
    assert named("stageSound").property("text") == "Sound off"


def test_the_pictures_keep_to_the_sound(figures_page, silence):
    ui = figures_page(_films(1))
    stage, track = (
        ui.ctl.workspace.animations.stage,
        ui.ctl.workspace.animations.soundtrack,
    )
    track.toggle()
    assert _wait(
        lambda: (
            silence
            and silence[0].playing()
            and abs(silence[0].position() - stage.place) < 0.1
        )
    )
    engine = silence[0]
    _wait(lambda: False, 600)
    engine._at += 0.4  # it ran ahead
    assert abs(engine.position() - stage.place) > 0.3
    assert _wait(lambda: abs(engine.position() - stage.place) < 0.08)
    assert not [call for call in engine.calls if call[0] == "seek"]


@pytest.mark.parametrize("length", [0.3, 60.0])
def test_a_film_starts_again_with_its_sound(figures_page, silence, monkeypatch, length):
    """Whether the sound is over before the pictures or would go on."""
    from titan_desktop.adapter import player

    silent = player.engine_for

    def engine_for(extension):
        engine = silent(extension)
        engine.length = length
        return engine

    monkeypatch.setattr(player, "engine_for", engine_for)
    ui = figures_page(_films(1, pictures=30))
    stage = ui.ctl.workspace.animations.stage
    ui.ctl.workspace.animations.soundtrack.toggle()
    assert _wait(lambda: silence and silence[0].playing())
    again = []
    stage.sought.connect(lambda: again.append(True))
    assert _wait(lambda: again, 3000)
    if length < 1:  # it was over, and is played again
        assert _wait(lambda: len(silence) == 2)
    engine = silence[-1]
    assert _wait(
        lambda: engine.playing() and engine.position() < 0.3 and stage.place < 0.5
    )


def test_a_film_whose_sound_cannot_be_played(figures_page, silence):
    ui = figures_page(_films(1, fails=True))
    stage = ui.ctl.workspace.animations.stage
    _click(ui.named("stageSound"))
    assert _wait(
        lambda: ui.named("stageSoundError").property("text") == "no sound in it"
    )
    before = stage.number
    assert _wait(lambda: stage.number != before) and not silence  # the pictures go on


def test_figures_titan_cannot_read(figures_page):
    from titan.errors import InvalidDataError

    def broken():
        raise InvalidDataError("ANIM.DAT: the file is cut off")

    def fails(number):
        if number == 2:
            raise InvalidDataError("picture 2 is damaged")
        return Image.new("RGBA", (8, 8), (255, 0, 0, 255))

    from PIL import Image

    ui = figures_page(
        _figure_set(damaged=((20, 4),)),
        replace(_figure_set("bad", "Bad"), open=broken),
        _figure_set("torn", "Torn", 1, draw=fails),
    )
    screen, named = ui.ctl.workspace.animations, ui.named
    screen.moves.pick(1)
    assert _wait(lambda: named("stageError").isVisible())
    assert (
        "cut off" in named("stageError").property("text")
        and not named("play").isVisible()
    )
    screen.moves.pick(0)
    assert _wait(lambda: not named("stageError").isVisible() and screen.stage.image)
    screen.select("torn")  # one of its pictures can't be drawn
    assert _wait(lambda: "picture 2" in screen.stage.error)
    assert named("stageError").isVisible()
    screen.select("bad")
    _staged(ui)
    assert named("setError").isVisible() and "cut off" in named("setError").property(
        "message"
    )
    assert not named("export").property("enabled")


def test_animations_from_titan_are_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: a guard who walks, and what Export writes."""
    import numpy as np
    from PIL import Image
    from titan.u7.flex import U7FlexArchive
    from titan.u7.shape import U7Shape

    def shape(*colors):
        made = U7Shape()
        for color in colors:
            frame = U7Shape.Frame()
            frame.width, frame.height = 3, 2
            frame.set_hotspot_from_top_left(1, 1)
            frame.pixels = np.full((2, 3), color, np.uint8)
            made.frames.append(frame)
        return made.to_bytes()

    base = machine.make("u7bg", tmp_path / "BG")
    colors = U7FlexArchive()
    colors.records = [
        bytes(value for n in range(256) for value in (n % 64, 0, 63 - n % 64))
    ]
    colors.save(str(base / "STATIC" / "PALETTES.FLX"))
    kinds = bytearray(3072 + 512)
    kinds[3 * 401 + 1] = 13  # a person
    (base / "STATIC" / "TFA.DAT").write_bytes(kinds)
    for name, records in (
        ("SHAPES.VGA", {150: shape(1, 2), 401: shape(*range(1, 33))}),
        ("SPRITES.VGA", {3: shape(5, 6)}),
    ):
        archive = U7FlexArchive()
        archive.records = [records.get(n, b"") for n in range(max(records) + 1)]
        archive.save(str(base / "STATIC" / name))
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws, screen = ui.ctl.workspace, ui.ctl.workspace.animations
    ws.selectPage("animations")
    _staged(ui)
    assert [i["title"] for i in screen.items][0] == "People & creatures" and _numbers(
        screen.entries
    ) == [401]
    assert screen.preview["move"] == "walk" and screen.sides == [
        "south",
        "west",
        "north",
        "east",
    ]
    screen.setSide("west")
    ws.runForm({"output": str(tmp_path / "out"), "scale": "2"})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    [gif] = (tmp_path / "out").rglob("*.*")
    assert gif.name == "00_walk_west.gif"
    with Image.open(gif) as moving:
        assert moving.n_frames > 1 and moving.size == (
            4,
            6,
        )  # turned over the diagonal, twice as large
    QCoreApplication.processEvents()
    assert (
        ui.named("exportResult").property("title")
        == "Exported: People & creatures, walk"
    )
    assert ui.named("exportResult").property("message").endswith("/out")
    assert "models" not in {
        ws.pages.get(i)["id"] for i in range(ws.pages.count)
    }  # the game has none


# -- sounds and music ----------------------------------------------------------
WORDS = ("Greetings, Avatar. " * 12).strip()


def _sound_set(
    key="speech",
    title="Speech",
    count=30,
    *,
    noun="recording",
    mt32=False,
    extension="wav",
    broken=(),
    wait=None,
):
    """A set as titan lists it, numbered from 100: every third says who speaks, the second one
    has a lot to say, and the length of the last one isn't known. *wait* is called before each
    is read."""
    from titan.audio import Sound, SoundFile, SoundSet
    from titan.errors import InvalidDataError

    def read(index, gm):
        if wait is not None:
            wait(index)
        if index in broken:
            raise InvalidDataError("cut off")
        return SoundFile(f"{key} {index} {gm}".encode(), extension)

    sounds = [
        Sound(
            100 + n,
            WORDS if n == 1 else f"Line {n}",
            60.0 + n if n < count - 1 or n == 0 else None,
            "" if n % 3 else "Iolo",
        )
        for n in range(count)
    ]
    args = {"sound_set": key, "numbers": ""} | (
        {"gm": "true" if mt32 else ""} if noun == "song" else {}
    )
    return sc.SoundSet(
        key,
        title,
        args,
        (f"{key}.flx",),
        noun=noun,
        path=f"C:/game/{key}.flx",
        mt32=mt32,
        open=lambda: SoundSet(sounds, read),
    )


@pytest.fixture
def sounds_page(desktop, tmp_path, monkeypatch):
    """Call it with sets of sounds: Ultima IX's Sounds & speech page in a window, showing them, or
    its Music page."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "u9",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    monkeypatch.setattr(
        "titan_desktop.platform.open_file",
        lambda path: pytest.fail("no other program may open"),
    )
    ui = desktop(tmp_path / "none.toml")

    def show(*sets, page="sounds"):
        ui.sets = {page: sets}
        monkeypatch.setattr(
            sc,
            "sounds",
            lambda flavor, data, subject: sc.Listing(ui.sets.get(subject, ()), None),
        )
        ui.ctl.openGame("u9")
        assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
        ui.ctl.workspace.selectPage(page)
        ui.window.show()
        _heard(ui)
        assert _wait(
            lambda: not ui.named("primaryButton").isVisible()
        )  # the picker has faded out
        return ui

    return show


def _heard(ui):
    """Wait until the open page's set is on show; its screen."""
    screen = ui.ctl.workspace.property(ui.ctl.workspace.screen)

    def done():
        current = screen.entries.current
        return (
            not screen.loading
            and screen.soundSet.get("reading") is False
            and (current is None or screen.preview.get("number") == current.number)
        )

    assert _wait(done), screen.soundSet
    QCoreApplication.processEvents()
    return screen


def _player_says(ui, *states):
    assert _wait(lambda: ui.ctl.player.state in states), ui.ctl.player.state
    QCoreApplication.processEvents()


def _texts(ui, *names):
    return tuple(ui.named(name).property("text") for name in names)


def test_sounds_are_listed_and_played(sounds_page, silence):
    ui = sounds_page(
        _sound_set(), _sound_set("effects", "Sound effects", 3, noun="sound")
    )
    screen = ui.ctl.workspace.sounds
    assert (
        ui.named("screenTitle").property("text") == "Speech"
        and ui.named("setCount").property("text") == "2 sets"
    )
    assert (
        ui.named("setFacts").property("text")
        == "30 recordings  ·  35:46  ·  speech.flx"
    )
    row = screen.entries.data(screen.entries.index(2), screen.entries._ENTRY)
    assert row == {
        "number": 102,
        "name": "Line 2",
        "chosen": False,
        "note": "",
        "amount": "1:02",
    }
    assert _texts(ui, "soundTitle", "soundFacts", "soundTime") == (
        "Line 0",
        "Recording 100  ·  Iolo",
        "1:00",
    )
    assert not ui.named("stopSound").property("enabled") and not ui.named(
        "soundPlace"
    ).property("enabled")

    _click(ui.named("playSound"))
    _player_says(ui, "playing")
    [engine] = silence
    assert engine.data == b"speech 100 True" and engine.path.name == "0100_Line_0.wav"
    assert (
        _texts(ui, "playSound", "stopSound") == ("Pause", "Stop")
        and screen.playing == 100
    )
    assert ui.named("soundTime").property("text").endswith(" / 1:00")

    ui.ctl.player.seek(30)
    assert _wait(lambda: ui.named("soundPlace").property("value") >= 30)
    assert ui.named("soundTime").property("text").startswith("0:3")
    _click(ui.named("playSound"))
    _player_says(ui, "paused")
    assert ui.named("playSound").property("text") == "Play"
    _click(ui.named("playSound"))
    _player_says(ui, "playing")
    assert engine.calls[-1] == ("play", None)

    # Another one is looked at; the player stays with what plays.
    screen.entries.pick(1, False, False)
    assert _wait(lambda: screen.preview["number"] == 101)
    QCoreApplication.processEvents()
    assert ui.named("soundTitle").property("text") == "Line 0"
    _click(ui.named("stopSound"))
    _player_says(ui, "stopped")
    QCoreApplication.processEvents()
    title = ui.named("soundTitle")
    assert (
        title.property("text") == WORDS and title.property("lineCount") > 1
    )  # all it says
    assert screen.playing == -1 and _wait(lambda: engine.calls[-1] == ("close",))
    assert not ui.named("instruments").isVisible()  # recordings are what they are


def test_a_sound_plays_from_its_row_and_by_keys(sounds_page, silence):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    ui = sounds_page(_sound_set())
    screen, rows = ui.ctl.workspace.sounds, ui.named("entryList")

    def at(row, x):
        height = rows.property("rowHeight")
        return rows.mapToScene(
            QPoint(x, row * height + height // 2 - int(rows.property("contentY")))
        ).toPoint()

    def click(row, x):
        QTest.mouseClick(
            ui.window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            at(row, x),
        )

    click(3, 200)
    assert (
        _numbers(screen.entries) == [103] and ui.ctl.player.state == "stopped"
    )  # a click only selects
    click(4, 12)  # the play button at its left
    _player_says(ui, "playing")
    assert _numbers(screen.entries) == [104] and screen.playing == 104
    click(4, 12)
    _player_says(ui, "paused")
    QTest.mouseDClick(
        ui.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(6, 200)
    )
    assert _wait(lambda: screen.playing == 106 and ui.ctl.player.state == "playing")
    QTest.keyClick(ui.window, Qt.Key.Key_Space)
    _player_says(ui, "paused")
    QTest.keyClick(ui.window, Qt.Key.Key_Down)
    assert screen.playing == 106 and _numbers(screen.entries) == [
        107
    ]  # held until something else plays
    QTest.keyClick(ui.window, Qt.Key.Key_Return)
    assert _wait(lambda: screen.playing == 107 and ui.ctl.player.state == "playing")
    assert [engine.data for engine in silence] == [
        b"speech 104 True",
        b"speech 106 True",
        b"speech 107 True",
    ]
    silence[-1].length = 0  # it comes to its end
    _player_says(ui, "stopped")
    ui.named("entryFilter").setProperty("text", "iolo")
    assert (
        ui.named("entriesEmpty").property("text") == "No recording matches “iolo”"
    )  # names only


def test_a_sound_ends_with_its_page(sounds_page, silence):
    """No other page has a button to stop it."""
    ui = sounds_page(
        _sound_set(), _sound_set("effects", "Sound effects", 3, noun="sound")
    )
    ws, screen = ui.ctl.workspace, ui.ctl.workspace.sounds

    def start():
        screen.play(screen.entries.current.number)
        _player_says(ui, "playing")

    def ended():
        return ui.ctl.player.state == "stopped" and _wait(
            lambda: silence[-1].calls[-1] == ("close",)
        )

    start()
    screen.select("effects")
    _heard(ui)
    assert ended() and screen.playing == -1
    start()
    screen.open()  # listed again, nothing changed: it plays on
    _heard(ui)
    assert ui.ctl.player.state == "playing"
    ws.showScreen(False)  # titan's commands for the same subject
    assert ended()
    ws.showScreen(True)
    _heard(ui)
    start()
    ws.selectPage("overview")
    assert ended()
    ws.selectPage("sounds")
    _heard(ui)
    start()
    ui.ctl.closeGame()
    assert ended()


def test_the_latest_choice_plays(sounds_page, silence):
    """titan takes seconds for some: another sound, or Stop, doesn't wait for them."""
    import threading

    go = threading.Event()
    ui = sounds_page(_sound_set(wait=lambda index: index == 100 and go.wait(10)))
    screen, player = ui.ctl.workspace.sounds, ui.ctl.player
    screen.play(100)
    QCoreApplication.processEvents()
    assert player.state == "loading" and ui.named("playSound").property("text") == "…"
    screen.play(101)
    _player_says(ui, "playing")
    assert screen.playing == 101
    player.stop()
    screen.play(100)
    player.stop()
    go.set()
    screen.play(102)
    assert _wait(lambda: screen.playing == 102 and player.state == "playing")
    assert [engine.data for engine in silence] == [
        b"speech 101 True",
        b"speech 102 True",
    ]


def test_sounds_that_cannot_be_played(sounds_page, silence, monkeypatch):
    from titan_desktop.adapter import player as pl

    ui = sounds_page(_sound_set(count=4, broken=(101,), extension="ogg"))
    screen, opened = ui.ctl.workspace.sounds, []
    screen.play(101)
    _player_says(ui, "failed")
    assert (
        ui.named("soundTitle").property("text") == "Line 0"
    )  # it's about the current one
    screen.entries.pick(1, False, False)
    assert _wait(lambda: ui.named("soundError").property("text") == "cut off")
    screen.entries.pick(2, False, False)
    assert _wait(lambda: ui.named("soundTitle").property("text") == "Line 2")
    assert ui.named("soundError").property("text") == ""

    monkeypatch.setattr(pl, "engine_for", lambda extension: None)
    screen.play(102)
    assert _wait(lambda: "Ogg files" in ui.named("soundError").property("text"))
    monkeypatch.setattr(
        "titan_desktop.platform.open_file", lambda path: opened.append(path) or True
    )
    _click(ui.named("openOutside"))
    assert (
        _wait(lambda: opened) and opened[0].endswith("0102_Line_2.ogg") and not silence
    )
    said = []
    ui.ctl.workspace.message.connect(said.append)
    monkeypatch.setattr("titan_desktop.platform.open_file", lambda path: False)
    _click(ui.named("openOutside"))
    assert _wait(lambda: said) and said == ["Nothing is set up to open .ogg files"]


def test_the_volume_stays(sounds_page, silence):
    from titan_desktop.backend.player import SoundPlayer

    ui = sounds_page(_sound_set())
    player = ui.ctl.player
    assert ui.named("soundVolume").property("value") == player.volume == 80
    player.setVolume(35)
    QCoreApplication.processEvents()
    assert ui.named("soundVolume").property("value") == 35
    ui.ctl.workspace.sounds.play(100)
    _player_says(ui, "playing")
    assert silence[0].calls[0] == ("open", "0100_Line_0.wav", 0.35)
    player.setVolume(500)
    assert _wait(lambda: silence[0].calls[-1] == ("volume", 1.0))
    assert SoundPlayer(ui.ctl.settings).volume == 100


def test_music_is_exported_for_today_or_for_the_mt32(sounds_page, monkeypatch):
    from titan_desktop.backend.jobs import JobRunner

    ran = []
    monkeypatch.setattr(
        JobRunner,
        "start",
        lambda self, argv, cwd, config=None: ran.append(argv) or True,
    )
    ui = sounds_page(
        _sound_set("music", "Music", 5, noun="song", mt32=True),
        _sound_set("recorded", "Recorded music", 3, noun="song"),
        page="music",
    )
    ws, screen = ui.ctl.workspace, ui.ctl.workspace.music
    assert ui.named("instruments").isVisible() and ui.named("generalMidi").property(
        "checked"
    )
    assert "played with your system's instruments" in ui.named("soundFacts").property(
        "text"
    )
    assert ui.named("selection").property("text") == "Song 100 selected, 1:00"
    offered = {f["name"] for f in ws.formFields if not f["fixed"]}
    assert "output" in offered and not offered & {"sound_set", "numbers", "gm"}
    _click(ui.named("export"))
    _click(ui.named("exportAll"))
    screen.setGeneralMidi(False)
    QCoreApplication.processEvents()
    assert not ui.named("generalMidi").property("checked")
    assert "gm" not in {f["name"] for f in ws.formFields if not f["fixed"]}
    _click(ui.named("exportAll"))
    screen.select("recorded")
    _heard(ui)
    assert not ui.named("instruments").isVisible()
    screen.entries.pick(2, False, True)
    _click(ui.named("export"))
    export = ["u9", "track-export"]
    assert ran == [
        [*export, "music", "--tracks", "100", "--gm"],
        [*export, "music", "--gm"],
        [*export, "music"],
        [*export, "recorded"],
    ]
    assert ws.jobItem == "Recorded music"


def test_sounds_from_titan_are_played_and_exported(desktop, tmp_path, machine, silence):
    """The whole way, with titan itself: its sets on the pages, and what Export writes."""
    import struct

    from titan.u7.flex import U7FlexArchive

    voice = (
        b"Creative Voice File\x1a".ljust(26, b"\0")
        + b"\x01"
        + (8002).to_bytes(3, "little")
        + b"\x83\0"
        + b"\x80" * 8000
        + b"\0"
    )
    track = b"\0\xc1\x58\0\x91\x3c\x40\x83\x60\x81\x3c\0\0\xff\x2f\0"  # a trumpet for half a second
    song = struct.pack(">4sIHHH4sI", b"MThd", 6, 0, 1, 480, b"MTrk", len(track)) + track
    base = machine.make("u7bg", tmp_path / "BG")
    for name, records in (
        ("U7SPEECH.SPC", [b"", voice, voice]),
        ("MT32MUS.DAT", [song, b"", song]),
    ):
        archive = U7FlexArchive()
        archive.records = records
        archive.save(str(base / "STATIC" / name))
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ws.selectPage("music")
    screen = _heard(ui)
    assert [i["title"] for i in screen.items] == ["Music"] and [
        e.number for e in screen.entries._rows
    ] == [0, 2]
    screen.play(2)
    _player_says(ui, "playing")
    assert (
        silence[0].path.name == "0002.mid" and b"\xc1\x38" in silence[0].data
    )  # General MIDI's trumpet
    ws.runForm({"output": str(tmp_path / "out")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "0000.mid",
        "sounds.csv",
    ]
    assert b"\xc1\x38" in (tmp_path / "out" / "0000.mid").read_bytes()
    QCoreApplication.processEvents()
    assert ui.named("exportResult").property("title") == "Exported: Music, song 0"

    ws.selectPage("sounds")
    screen = _heard(ui)
    assert [i["title"] for i in screen.items] == ["Speech"] and not ui.named(
        "exportResult"
    ).isVisible()
    assert ui.named("setFacts").property("text").startswith("2 recordings")
    ws.runAll({"output": str(tmp_path / "speech")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert sorted(p.name for p in (tmp_path / "speech").iterdir()) == [
        "0001.wav",
        "0002.wav",
        "sounds.csv",
    ], ws.job.log


# -- World objects, Containers, Eggs & triggers --------------------------------------------------
def _on_map(key="0", title="Main world", chests=2, save="", error=""):
    """What is on a map as titan lists it, by the subject: red *chests* with coins, the first also
    with a bag that has a key in it; two eggs; and a lever. The world of a *save* has a boat too."""
    from titan import placed
    from titan.placed import Thing

    def things():
        if error:
            raise ValueError(error)
        coins = Thing(644, "gold coin", note="40 of them")
        bag = Thing(
            802,
            "bag",
            role="container",
            contents=(
                Thing(641, "key", frame=1, details={"opens": 7}, picture=(101, 1)),
            ),
        )
        return [
            *(
                Thing(
                    800,
                    "chest",
                    (n, 20, 0),
                    0,
                    role="container",
                    contents=(coins, *[bag] * (n == 0)),
                    picture=(100, 0),
                )
                for n in range(chests)
            ),
            *(
                Thing(275, "monster egg", (5, n, 0), role="egg", note=f"up to {n} wolf")
                for n in range(1, 3)
            ),
            Thing(787, "lever", (1, 2, 3), does="opens the gate"),
            Thing(150, "wall", (0, 0, 0)),
            *[Thing(900, "boat", (9, 9, 0))] * bool(save),
        ]

    views = {
        "objects": placed.by_kind,
        "containers": placed.containers,
        "eggs": placed.eggs,
    }
    args = {"placed_map": key, "numbers": "", "save": save}
    return {
        subject: sc.PlacedSet(
            key,
            title,
            args,
            ("INITGAME.DAT",),
            noun={"objects": "object", "eggs": "egg"}.get(subject, "container"),
            units="tiles",
            pictures="objects",
            path=f"C:/game/{save or key}",
            open=lambda view=view: view(things()),
        )
        for subject, view in views.items()
    }


@pytest.fixture
def placed_page(desktop, tmp_path, monkeypatch):
    """Call it with a function from a save to what is on each map (``_on_map``): Ultima IX's World
    objects page in a window, showing them. The game has two saves."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl
    from titan_desktop.adapter import pictures as pc
    from titan_desktop.adapter import placed as pl
    from titan_desktop.backend import flags

    ui = desktop(tmp_path / "none.toml")
    ui.saves = [
        fl.SaveChoice("one", "Before the fire", "save.001"),
        fl.SaveChoice("two", "", "save.002"),
    ]
    ui.opened = []  # the sets of sprites that were opened
    monkeypatch.setattr(fl, "saves", lambda flavor, data: ui.saves)
    monkeypatch.setattr(
        pl,
        "pictures",
        lambda flavor, config, key: ui.opened.append(key) or pc.open_set(_sprites(key)),
    )
    monkeypatch.setattr(flags, "drafts", {})
    monkeypatch.setattr(
        sc,
        "maps",
        lambda flavor, data: sc.Listing(
            (sc.Choice("0", "Main world"), sc.Choice("7", "Cave"))
        ),
    )

    def show(maps, page="objects", game="u9"):
        flavor = fl.Flavor(
            game,
            "configured",
            "Installed",
            "install",
            "",
            "",
            {},
            (),
            True,
            True,
            "",
            "",
            titan=SimpleNamespace(config={}),
        )
        monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
        monkeypatch.setattr(
            sc,
            "placed",
            lambda flavor, data, subject, save: sc.Listing(
                tuple(m[subject] for m in maps(save) if subject in m)
            ),
        )
        ui.ctl.openGame(game)
        assert _wait(
            lambda: (
                ui.ctl.workspace
                and not ui.ctl.workspace.loading
                and ui.ctl.workspace.saves
            )
        )
        ui.ctl.workspace.selectPage(page)
        ui.window.show()
        _laid_out(ui)
        assert _wait(
            lambda: not ui.named("primaryButton").isVisible()
        )  # the picker has faded out
        return ui

    return show


def _laid_out(ui):
    """Wait until what is on the open page's map, and what the current line stands for, are on
    show; its screen."""
    ws = ui.ctl.workspace
    screen = ws._screens[ws.screen]

    def done():
        current, item = screen.entries.current, screen.item
        return (
            not screen.loading
            and screen.placedSet.get("reading") is False
            and item.args.get("save", screen.save) == screen.save
            and (current is None or screen.preview.get("number") == current.number)
        )

    assert _wait(done), screen.placedSet
    QCoreApplication.processEvents()
    return screen


def _go(ui, page):
    ui.ctl.workspace.selectPage(page)
    return _laid_out(ui)


def _placed_rows(screen):
    model = screen.rows
    return [
        tuple(
            model.data(model.index(n), model._ROW)[key]
            for key in ("depth", "title", "text")
        )
        for n in range(model.rowCount())
    ]


def _listed(screen):
    return [_entry(screen, row)[0] for row in range(screen.entries.count)]


def _entry(screen, row):
    entry = screen.entries.data(screen.entries.index(row), screen.entries._ENTRY)
    return tuple(entry[key] for key in ("number", "name", "note", "amount"))


def test_objects_go_by_kind_with_their_places(placed_page):
    ui = placed_page(lambda save: [_on_map(chests=1500), _on_map("7", "Cave")])
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.objects, ui.named
    assert ws.screen == "objects" and ws.selected["name"] == "objectset-export"
    assert _texts(ui, "screenTitle", "mapCount") == ("Main world", "2 maps")
    assert (
        named("placedFacts").property("text")
        == "7 kinds  ·  3,006 objects  ·  INITGAME.DAT"
    )
    assert [_entry(screen, row) for row in range(3)] == [
        (802, "bag", "", "1"),
        (800, "chest", "", "1,500"),
        (644, "gold coin", "", "1,500"),
    ]
    assert _texts(ui, "placedTitle", "rowsTitle", "selection") == (
        "bag",
        "In 1 place (tiles)",
        "Kind 802 selected, 1 object",
    )
    assert _placed_rows(screen) == [(0, "0, 20, 0", "in chest")]
    assert not named("placedPicture").isVisible()  # a bag has none here

    screen.entries.pick(1)
    _laid_out(ui)
    assert _texts(ui, "placedTitle", "rowsTitle") == (
        "chest",
        "In 1,500 places (tiles)",
    )
    assert (
        screen.rows.rowCount() == 1500 and named("placedRows").property("count") == 1500
    )
    assert _wait(
        lambda: (
            named("placedPicture").isVisible()
            and _shows(ui, named("placedPicture"), "#ff0000")
        )
    )
    assert (
        len(
            [
                i
                for i in _items(named("placedRows"))
                if i.metaObject().className() == "QQuickImage"
            ]
        )
        < 40
    )  # only those in sight
    screen.entries.selectAll()
    assert screen.selectionText == "7 kinds selected, 3,006 objects"

    named("entryFilter").setProperty("text", "wall")
    _laid_out(ui)
    assert _texts(ui, "placedTitle", "selection") == (
        "wall",
        "Kind 150 selected, 1 object",
    )
    screen.select("7")  # another map starts without the filter
    _laid_out(ui)
    assert named("entryFilter").property("text") == "" and screen.entries.count == 7
    assert named("placedFacts").property("text").startswith("7 kinds  ·  10 objects")


def test_containers_are_found_by_what_is_in_them(placed_page):
    ui = placed_page(lambda save: [_on_map()], "containers")
    screen, named = ui.ctl.workspace.containers, ui.named
    assert named("placedFacts").property("text") == "3 containers  ·  INITGAME.DAT"
    assert [_entry(screen, row) for row in range(3)] == [
        (0, "chest", "gold coin, bag", "2"),
        (1, "bag", "key", "1"),
        (2, "chest", "gold coin", "1"),
    ]
    assert (
        named("entryFilter").property("placeholderText")
        == "Filter by what they are or hold"
    )
    assert _texts(ui, "placedTitle", "rowsTitle", "selection") == (
        "chest",
        "Holds 3 things",
        "Container 0 selected",
    )
    assert _placed_rows(screen) == [
        (0, "gold coin", "40 of them"),
        (0, "bag", ""),
        (1, "key", "opens 7"),
    ]
    assert named("placedLineFacts").property("count") == 3  # place, kind, frame
    named("entryFilter").setProperty(
        "text", "chest key"
    )  # the key is in a bag in the chest
    _laid_out(ui)
    assert _listed(screen) == [0]
    named("entryFilter").setProperty("text", "key")
    assert _listed(screen) == [0, 1]


def test_eggs_say_what_they_do(placed_page):
    ui = placed_page(lambda save: [_on_map(), _on_map("7", "Cave", 0)], "eggs")
    screen, named = ui.ctl.workspace.eggs, ui.named
    assert [_entry(screen, row) for row in range(3)] == [
        (0, "monster egg", "up to 1 wolf", ""),
        (1, "monster egg", "up to 2 wolf", ""),
        (2, "lever", "opens the gate", ""),
    ]
    named("entryFilter").setProperty("text", "gate")
    _laid_out(ui)
    assert _texts(ui, "placedTitle", "placedNote", "rowsTitle") == (
        "lever",
        "opens the gate",
        "",
    )
    assert (
        not named("rowsTitle").isVisible()
        and named("placedRows").property("count") == 0
    )


def test_a_map_without_any_says_so(placed_page):
    ui = placed_page(lambda save: [_on_map(chests=0)], "containers")
    assert ui.named("placedFacts").property("text") == "0 containers  ·  INITGAME.DAT"
    assert (
        ui.named("entriesEmpty").property("text")
        == "There are no containers on this map"
    )
    assert (
        not ui.named("export").property("enabled")
        and not ui.named("exportAll").isVisible()
    )


def test_a_map_titan_cannot_read(placed_page):
    ui = placed_page(lambda save: [_on_map(error="cut off"), _on_map("7", "Cave")])
    assert (
        ui.named("placedError").isVisible()
        and ui.named("placedError").property("message") == "cut off"
    )
    assert not ui.named("entryList").isVisible() and not ui.named("export").property(
        "enabled"
    )
    ui.ctl.workspace.objects.select("7")
    _laid_out(ui)
    assert not ui.named("placedError").isVisible() and ui.named("entryList").isVisible()


def test_the_three_pages_stay_at_the_same_map(placed_page):
    ui = placed_page(lambda save: [_on_map(), _on_map("7", "Cave", 3)])
    ws, named = ui.ctl.workspace, ui.named
    assert _go(ui, "eggs").key == "0"
    ws.eggs.select("7")
    _laid_out(ui)
    assert (
        _go(ui, "containers").key == "7" and ws.containers.entries.count == 4
    )  # opened for the first time
    assert _go(ui, "objects").key == "7"  # and one that was open at the other map
    assert ui.opened == ["objects"]  # one set of sprites for all of them
    _click(named("openMap"))
    assert ws.screen == "maps" and ws.maps.key == "7"
    assert _go(ui, "objects").key == "7"


def test_maps_the_maps_page_does_not_have(placed_page):
    ui = placed_page(lambda save: [_on_map(), _on_map("99", "Lost")])
    assert ui.named("openMap").isVisible()
    ui.ctl.workspace.objects.select("99")
    _laid_out(ui)
    assert not ui.named("openMap").isVisible()


def test_the_maps_of_a_save(placed_page, monkeypatch):
    ui = placed_page(lambda save: [_on_map(save=save), _on_map("7", "Cave", save=save)])
    ws, named = ui.ctl.workspace, ui.named
    picker = named("savePicker")
    assert _plain(picker.property("model")) == [
        "As a new game starts",
        "Before the fire  —  save.001",
        "save.002",
    ]
    assert picker.property("currentIndex") == 0 and ws.objects.args["save"] == ""
    assert "save" not in {
        f["name"] for f in ws.formFields
    }  # the picker is where it's chosen
    assert _go(ui, "containers").key == "0"
    objects = _go(ui, "objects")
    objects.select("7")
    _laid_out(ui)
    named("entryFilter").setProperty("text", "boat")
    assert objects.entries.count == 0

    named("savePicker").activated.emit(1)
    _laid_out(ui)
    assert (objects.save, objects.key, objects.item.path) == ("one", "7", "C:/game/one")
    assert named("entryFilter").property("text") == "boat" and _listed(objects) == [900]
    ran = []
    monkeypatch.setattr(ws._job, "start", lambda argv, *rest: ran.append(argv) or True)
    ws.runForm({})
    ws.runAll({"output_format": "json"})
    assert ran == [
        ["u9", "objectset-export", "7", "--objects", "900", "--save", "one"],
        ["u9", "objectset-export", "7", "--save", "one", "--format", "json"],
    ]

    ws.selectPage("containers")
    assert (
        ws.containers.loading and ws.containers.entries.count == 0
    )  # not what is there in a new game
    containers = _laid_out(ui)
    assert (containers.key, containers.item.args["save"]) == ("7", "one")
    assert named("savePicker").property("currentIndex") == 1

    ui.saves = ui.saves[1:]  # the save was deleted
    ws.follow(ws.flavor_object, ws._status, None, {})
    assert _wait(lambda: len(ws.saves) == 1 and containers.save == "")
    _laid_out(ui)
    assert named("savePicker").property("currentIndex") == 0 and containers.key == "7"
    assert _go(ui, "objects").args["save"] == ""


def test_objects_from_titan_are_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: a chest of Ultima VII with bread in it."""
    import csv
    import io
    import zipfile

    from titan.u7.flex import U7FlexArchive

    chest, bread = 522, 377
    base = machine.make("u7bg", tmp_path / "BG")
    static = base / "STATIC"
    (static / "U7MAP").write_bytes(bytes(144 * 512))
    kinds = bytearray(3 * 1024 + 512)
    kinds[chest * 3 + 1] = 6  # it holds things
    (static / "TFA.DAT").write_bytes(kinds)
    names = U7FlexArchive()
    names.records = [
        {chest: b"chest\0", bread: b"bread\0"}.get(n, b"") for n in range(chest + 1)
    ]
    names.save(str(static / "TEXT.FLX"))
    loaf = bytes([6, 0, 0, bread & 255, bread >> 8, 0, 0])
    held = (
        bytes([12, 0x14, 0x23, chest & 255, chest >> 8, 1, 0, 0, 0, 0, 2 << 4, 5, 0])
        + loaf
        + b"\1"
    )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("u7ireg00", held)
    (static / "INITGAME.DAT").write_bytes(
        b"A save".ljust(80, b"\0") + stream.getvalue()
    )
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    screen = _go(ui, "containers")
    assert [i["title"] for i in screen.items] == ["Main world"] and _entry(
        screen, 0
    ) == (0, "chest", "bread", "1")
    assert (
        _placed_rows(screen) == [(0, "bread", "")]
        and screen.preview["facts"][0]["value"] == "20, 35, 2 (tiles)"
    )
    screen = _go(ui, "objects")
    assert [_entry(screen, row)[:2] for row in range(2)] == [
        (bread, "bread"),
        (chest, "chest"),
    ]
    assert _placed_rows(screen) == [(0, "20, 35, 2", "in chest")]
    ws.runForm({"output": str(tmp_path / "bread.csv")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    with open(tmp_path / "bread.csv", encoding="utf-8", newline="") as file:
        [row] = csv.DictReader(file)
    assert (row["name"], row["x"], row["y"], row["inside"]) == (
        "bread",
        "20",
        "35",
        "chest",
    )
    QCoreApplication.processEvents()
    assert (
        ui.named("exportResult").property("title")
        == f"Exported: Main world, kind {bread}"
    )
    assert (
        ui.named("exportResult").property("folder").replace("\\", "/")
        == tmp_path.as_posix()
    )


# -- NPCs, Schedules, Monsters -------------------------------------------------------------------
def _in_game(save="", many=0):
    """Who is in a game as titan lists it, by the subject: Ann, who bakes in the main world and has a
    purse, Bo in the cave, who does nothing all day, and *many* more; and two monsters. In a *save*,
    Ann is dead."""
    from titan.placed import Thing, numbered

    purse = Thing(
        3, "purse", role="container", contents=(Thing(644, "gold coin", note="40"),)
    )

    def person(kind, name, key, title, contents=(), note="", place=(1, 2, 0), number=0):
        return Thing(
            kind,
            name,
            place,
            0,
            role="person",
            note=note,
            details={"map": title, "health": 9},
            map=key,
            contents=contents,
            picture=(100, 0),
            portrait=(number, 0) if number else None,
        )

    def step(when, name, place, key, title):
        return Thing(
            1, name, place, role="step", when=when, details={"map": title}, map=key
        )

    ann = [
        person(
            9,
            "Ann",
            "0",
            "Main world",
            (purse,),
            "dead" if save else "baker",
            number=101,
        ),
        person(
            9,
            "Ann",
            "0",
            "Main world",
            (
                step("08:00", "bake", (5, 6, 0), "0", "Main world"),
                step("20:00", "sleep", (7, 8, 0), "7", "Cave"),
            ),
            "bake, sleep",
            None,
            101,
        ),
    ]
    people = [
        (4, ann[0]),
        (12, person(8, "Bo", "7", "Cave")),
        *((100 + n, person(8, "guard", "0", "Main world")) for n in range(many)),
    ]
    monsters = [
        (
            70,
            Thing(
                70,
                "goblin",
                role="monster",
                note="health 20",
                details={"health": 20},
                contents=(
                    Thing(5, "sword", note="always", details={"chance_percent": 100}),
                    Thing(
                        6, "gem", note="25% of the time", details={"chance_percent": 25}
                    ),
                ),
            ),
        ),
        (71, Thing(71, "slime", role="monster", note="health 5")),
    ]

    def one(key, title, noun, things, **args):
        return sc.PlacedSet(
            key,
            title,
            {"placed_map": key, "numbers": "", **args},
            ("NPC.FLX",),
            noun=noun,
            units="tiles",
            pictures="objects",
            portraits="" if noun == "monster" else "portraits",
            path=f"C:/game/{save}",
            open=lambda: numbered(things),
        )

    return [
        {
            "npcs": one("people", "People", "person", people, save=save),
            "schedules": one("people", "Schedules", "person", [(4, ann[1])]),
            "monsters": one("monsters", "Monsters", "monster", monsters),
        },
        {"npcs": one("creatures", "Creatures", "person", people[1:2], save=save)},
    ]


def test_people_and_what_they_carry(placed_page):
    ui = placed_page(_in_game, "npcs")
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.npcs, ui.named
    assert ws.screen == "npcs" and ws.selected["name"] == "npcset-export"
    assert _texts(ui, "screenTitle", "setCount") == ("People", "2 sets")
    assert named("placedFacts").property("text") == "2 people  ·  NPC.FLX"
    assert [_entry(screen, row) for row in range(2)] == [
        (4, "Ann", "baker  ·  Main world", ""),
        (12, "Bo", "Cave", ""),
    ]
    assert _texts(ui, "placedTitle", "placedNote", "rowsTitle", "selection") == (
        "Ann",
        "baker",
        "Carries 2 things",
        "Person 4 selected",
    )
    assert _placed_rows(screen) == [(0, "purse", ""), (1, "gold coin", "40")]
    assert [(f["name"], f["value"]) for f in screen.preview["facts"]] == [
        ("Map", "Main world"),
        ("Place", "1, 2, 0 (tiles)"),
        ("Kind", "9"),
        ("Frame", "0"),
        ("Health", "9"),
    ]
    assert _wait(
        lambda: (
            named("placedPortrait").isVisible()
            and _shows(ui, named("placedPortrait"), "#ff0000")
        )
    )
    assert sorted(ui.opened) == ["objects", "portraits"]
    assert (
        named("entryFilter").property("placeholderText")
        == "Filter by who they are or what they carry"
    )
    named("entryFilter").setProperty("text", "coin")  # it's in the purse
    assert _listed(screen) == [4]
    named("entryFilter").setProperty("text", "cave")  # where he is
    _laid_out(ui)
    assert _listed(screen) == [12] and _texts(ui, "placedTitle", "rowsTitle") == (
        "Bo",
        "Carries nothing",
    )
    assert (
        not named("placedPortrait").isVisible() and named("placedPicture").isVisible()
    )
    _click(named("openMap"))
    assert ws.screen == "maps" and ws.maps.key == "7"  # the one he is on


def test_the_day_of_the_person_looked_at(placed_page):
    ui = placed_page(lambda save: _in_game(save, many=30), "schedules")
    ws, named = ui.ctl.workspace, ui.named
    screen = ws.schedules
    assert ws.selected["name"] == "scheduleset-export" and _texts(
        ui, "screenTitle", "placedTitle"
    ) == ("Schedules", "Ann")
    assert _texts(ui, "placedNote", "rowsTitle") == ("bake, sleep", "Does 2 things")
    # A step says which map it's on when it's another one than the person's.
    assert _placed_rows(screen) == [
        (0, "08:00  bake", "at 5, 6, 0"),
        (0, "20:00  sleep", "at 7, 8, 0 in Cave"),
    ]
    assert not named("savePicker").isVisible()  # these are the same in every save

    people = _go(ui, "npcs")
    assert people.entries.current.number == 4
    people.entries.pick(20)
    _laid_out(ui)
    assert _go(ui, "schedules").entries.current.number == 4  # that one has no schedule
    assert _go(ui, "npcs").entries.current.number == 118
    people.entries.pick(0)
    people.select("creatures")
    _laid_out(ui)
    assert _go(ui, "schedules").entries.current.number == 4 and screen.key == "people"
    assert _go(ui, "npcs").key == "creatures"


def test_monsters_and_what_they_may_have(placed_page, monkeypatch):
    ui = placed_page(_in_game, "monsters")
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.monsters, ui.named
    assert (
        not named("savePicker").isVisible()
        and named("placedFacts").property("text") == "2 monsters  ·  NPC.FLX"
    )
    assert _texts(ui, "placedTitle", "placedNote", "rowsTitle") == (
        "goblin",
        "health 20",
        "May have 2 things",
    )
    assert _placed_rows(screen) == [
        (0, "sword", "always"),
        (0, "gem", "25% of the time"),
    ]  # how likely is said once
    assert (
        screen.preview["facts"] == [{"name": "Health", "value": "20"}]
        and not named("openMap").isVisible()
    )
    ran = []
    monkeypatch.setattr(
        ws._job, "start", lambda argv, title, *rest: ran.append((argv, title)) or True
    )
    ws.runForm({})
    ws.runAll({})
    assert [argv for argv, _title in ran] == [
        ["u9", "monsterset-export", "monsters", "--monsters", "70"],
        ["u9", "monsterset-export", "monsters"],
    ]


def test_the_people_of_a_save(placed_page):
    ui = placed_page(lambda save: [{**_on_map(save=save), **_in_game(save)[0]}], "npcs")
    ws, named = ui.ctl.workspace, ui.named
    assert named("savePicker").isVisible() and _entry(ws.npcs, 0)[2].startswith("baker")
    named("savePicker").activated.emit(1)
    _laid_out(ui)
    assert ws.npcs.args["save"] == "one" and _entry(ws.npcs, 0)[2].startswith("dead")
    # The save goes for the maps too, and the chosen set doesn't.
    objects = _go(ui, "objects")
    assert (objects.save, objects.key) == ("one", "0")
    ui.saves = []  # it was deleted
    ws.follow(ws.flavor_object, ws._status, None, {})
    assert _wait(lambda: ws.saves == [] and objects.save == "")
    assert _go(ui, "npcs").key == "people" and _entry(ws.npcs, 0)[2].startswith("baker")


def test_people_titan_cannot_read(placed_page):
    def broken(save):
        [sets, _] = _in_game()
        return [
            {
                **sets,
                "npcs": sc.PlacedSet(
                    "people",
                    "People",
                    {"placed_map": "people", "save": save},
                    noun="person",
                    open=lambda: 1 / 0,
                ),
            }
        ]

    ui = placed_page(broken, "npcs")
    assert (
        ui.named("placedError").isVisible()
        and ui.named("placedError").property("title") == "titan can't read these people"
    )
    assert ui.named("savePicker").isVisible()  # another save may be fine


def test_people_from_titan_are_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: a new game of Ultima VII with Ann in it, and her day."""
    import csv
    import io
    import struct
    import zipfile

    from titan.u7.flex import U7FlexArchive

    base = machine.make("u7bg", tmp_path / "BG")
    static = base / "STATIC"
    (static / "U7MAP").write_bytes(bytes(144 * 512))
    (static / "TFA.DAT").write_bytes(bytes(3 * 1024 + 512))
    names = U7FlexArchive()
    names.records = [b"" if n != 150 else b"baker\0" for n in range(151)]
    names.save(str(static / "TEXT.FLX"))
    people = b""
    for name in (b"Avatar", b"Ann"):
        record = bytearray(117)
        struct.pack_into("<H", record, 2, 150)
        record[6], record[10], record[14] = 13, 23, 1
        record[101 : 101 + len(name)] = name
        people += record
    day = struct.pack("<iI3H", -1, 3, 0, 1, 1) + struct.pack(
        "<HHBBBB", 301, 402, 3, 2, 14, 0x7F
    )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("npc.dat", struct.pack("<HH", 2, 0) + people)
        archive.writestr("schedule.dat", day)
    (static / "INITGAME.DAT").write_bytes(
        b"A save".ljust(80, b"\0") + stream.getvalue()
    )
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    screen = _go(ui, "npcs")
    assert [_entry(screen, row)[:3] for row in range(2)] == [
        (0, "Avatar", "baker"),
        (1, "Ann", "baker"),
    ]
    screen.entries.pick(1)
    screen = _go(ui, "schedules")
    assert _entry(screen, 0)[:2] == (1, "Ann") and _placed_rows(screen) == [
        (0, "06:00  sleep", "at 301, 402, 3")
    ]
    ws.runForm({"output": str(tmp_path / "ann.csv")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    with open(tmp_path / "ann.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [(row["name"], row["when"], row["x"], row["inside"]) for row in rows] == [
        ("Ann", "", "", ""),
        ("sleep", "06:00", "301", "Ann"),
    ]
    QCoreApplication.processEvents()
    assert ui.named("exportResult").property("title") == "Exported: Schedules"


# -- Saves, Flags --------------------------------------------------------------------------------
def _story(save="", known=True):
    """What is in the two saves of a game, and its flags in *save* or a new game, as titan lists them,
    by the subject. *known*: titan can tell what a new game's flags are."""
    from PIL import Image

    from titan.pictures import Frame, Picture, PictureSet
    from titan.placed import Thing, numbered

    def saved(slot, title, color):
        game = Thing(
            0,
            "The game",
            (1, 2, 0),
            role="game",
            note="day 3, 07:45",
            details={"map": "Cave", "game_time": "day 3, 07:45"},
            map="7",
        )
        ann = Thing(
            9,
            "Ann",
            (1, 2, 0),
            role="person",
            details={"map": "Cave"},
            map="7",
            portrait=(101, 0),
            contents=(Thing(644, "gold coin"),),
        )
        notes = Thing(
            0,
            "Notebook",
            role="text",
            contents=(
                Thing(
                    0,
                    "Ann has bread and butter for me. " * 12,
                    role="text",
                    when="day 2, 08:05",
                ),
                Thing(0, "Key 4", role="text"),
            ),
        )
        screen = PictureSet(
            [Picture(0, "")],
            lambda number, colors: [Frame(Image.new("RGBA", (96, 60), color))],
        )
        return sc.PlacedSet(
            slot,
            title,
            {"placed_map": slot, "numbers": ""},
            ("2026-01-02 03:04",),
            noun="part",
            units="tiles",
            pictures="objects",
            portraits="portraits",
            path=f"C:/game/{slot}",
            open=lambda: numbered(enumerate([game, ann, notes]), screen),
        )

    talked = Thing(
        10,
        "Ann",
        role="use",
        does="turns it on",
        details={"when_told": "name", "says": "I bake all day long. " * 9},
    )
    lever = Thing(
        3,
        "lever",
        (5, 6, 7),
        role="use",
        note="checks it",
        details={"map": "Cave"},
        map="7",
    )
    off = 0 if known else None
    flags = [
        Thing(
            5,
            "Met Ann",
            role="flag",
            value=1 if save else off,
            contents=(talked, lever),
        ),
        Thing(
            6, "Set by lever", role="flag", value=3 if save else off, contents=(lever,)
        ),
        *(
            Thing(n, f"Flag {n}", role="flag", value=0 if save else off)
            for n in range(10, 20)
        ),
    ]

    def of_flags(key, title, things):
        return sc.PlacedSet(
            key,
            title,
            {"placed_map": key, "numbers": "", "save": save},
            noun="flag",
            units="tiles",
            path=f"C:/game/{save}",
            open=lambda: numbered((thing.kind, thing) for thing in things),
        )

    people = _in_game(save)[0]
    return [
        {
            "saves": saved("one", "Before the fire", "#00ff00"),
            "flags": of_flags("global", "Global flags", flags),
            **people,
        },
        {
            "saves": saved("two", "save.002", "#0000ff"),
            "flags": of_flags("quest", "Quest flags", flags[1:2]),
        },
    ]


def test_what_is_in_a_save(placed_page, monkeypatch):
    from titan_desktop.adapter import pictures as pc

    ui = placed_page(_story, "saves")
    ws, named = ui.ctl.workspace, ui.named
    screen = ws.saved
    assert (
        ws.screen == "saves"
        and ws.selected["name"] == "saveset-export"
        and not named("savePicker").isVisible()
    )
    assert _texts(ui, "screenTitle", "saveCount") == ("Before the fire", "2 saves")
    assert named("placedFacts").property("text") == "3 parts  ·  2026-01-02 03:04"
    assert [_entry(screen, row) for row in range(3)] == [
        (0, "The game", "day 3, 07:45", ""),
        (1, "Ann", "", ""),
        (2, "Notebook", "", ""),
    ]
    assert _wait(
        lambda: (
            named("placedScreen").isVisible()
            and _shows(ui, named("placedScreen"), "#00ff00")
        )
    )
    assert named("openMap").isVisible() and not ws.mapsTakeSave()

    screen.entries.pick(1)
    _laid_out(ui)
    assert (
        _texts(ui, "placedTitle", "rowsTitle") == ("Ann", "Carries 1 thing")
        and not named("placedScreen").isVisible()
    )
    assert _wait(lambda: named("placedPortrait").isVisible())
    screen.entries.pick(2)
    _laid_out(ui)
    assert (
        _texts(ui, "placedTitle", "rowsTitle") == ("Notebook", "2 entries")
        and named("openMap").isVisible()
    )
    assert [title for _depth, title, _text in _placed_rows(screen)] == [
        "day 2, 08:05",
        "Key 4",
    ]
    long, short = [
        i.height() for i in _items(named("placedRows")) if i.property("row") is not None
    ]
    assert long > 40 and short == 24  # all of a note can be read

    ran = []
    monkeypatch.setattr(ws._job, "start", lambda argv, *rest: ran.append(argv) or True)
    ws.runForm({})
    ws.runAll({})
    assert ran == [
        ["u9", "saveset-export", "one", "--parts", "2"],
        ["u9", "saveset-export", "one"],
    ]
    assert screen.run_title == "Before the fire, part 2"
    shelved = screen.placedSet["screen"]
    screen.select("two")
    _laid_out(ui)
    assert _wait(lambda: _shows(ui, named("placedScreen"), "#0000ff"))
    assert (
        pc.shelf.image(shelved.removeprefix("image://pictures/")) is None
    )  # the first one is put away


def test_from_a_save_to_the_other_pages(placed_page):
    ui = placed_page(
        _story, "saves", "u8"
    )  # titan renders its maps as they are in a save
    ws, named = ui.ctl.workspace, ui.named
    ws.saved.select("two")
    _laid_out(ui)

    def button(text):
        return next(
            i
            for i in _items(ui.window.contentItem())
            if i.objectName() == "openSave" and i.property("text") == text
        )

    _click(button("Open in NPCs"))
    people = _laid_out(ui)
    assert (ws.screen, people.save) == ("npcs", "two") and _entry(people, 0)[
        2
    ].startswith("dead")
    named("savePicker").activated.emit(1)  # looking at another one there
    _laid_out(ui)
    assert _go(ui, "saves").key == "two"
    _click(button("Open in Flags"))
    flags = _laid_out(ui)
    assert (ws.screen, flags.save, flags.args["save"]) == ("flags", "two", "two")
    _go(ui, "saves")
    _click(named("openMap"))
    assert ws.screen == "maps" and ws.maps.key == "7"  # where the game was saved
    QCoreApplication.processEvents()
    assert _plain(named("mapForm").property("values")) == {
        "nonfixed": "two"
    }  # rendered as it is there
    assert ws.mapsTakeSave()
    _go(ui, "saves")
    ws.selectPage("maps")
    QCoreApplication.processEvents()
    assert _plain(named("mapForm").property("values")) == {}


def test_a_save_only_opens_in_pages_the_game_has(placed_page):
    ui = placed_page(_story, "saves", "akalabeth")  # without people and flags
    links = [
        i.property("text")
        for i in _items(ui.window.contentItem())
        if i.objectName() == "openSave"
    ]
    ws = ui.ctl.workspace
    assert links == [] and ws.hasPage("monsters") and not ws.hasPage("flags")
    # Its world without a save isn't a new game's: titan says whose.
    ws.selectPage("maps")
    [hint] = [f["hint"] for f in ws.formFields if f["name"] == "save"]
    assert "the game's own save" in hint


def test_the_saves_page_starts_at_the_save_in_use(placed_page):
    ui = placed_page(_story, "flags")
    ui.named("savePicker").activated.emit(2)
    _laid_out(ui)
    assert _go(ui, "saves").key == "two"


def _pressed(ui, name, text):
    """Click the button called *name* that says *text*."""
    _click(
        next(
            i
            for i in _items(ui.window.contentItem())
            if i.objectName() == name and i.property("text") == text and i.isVisible()
        )
    )
    QCoreApplication.processEvents()


def test_flags_and_what_uses_them(placed_page, monkeypatch):
    """A game whose flags titan knows by name and use only: no towns, no people, no switches."""
    ui = placed_page(_story, "flags")
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.flags, ui.named
    assert _texts(ui, "screenTitle", "flagsIntro") == (
        "Flags",
        "What the story remembers as a new game starts.",
    )
    assert named("placedFacts").property("text") == "12 flags  ·  none on  ·  C:/game/"
    assert (
        _entry(screen, 0) == (5, "Met Ann", "", "") and named("savePicker").isVisible()
    )
    assert _texts(ui, "flagTitle", "rowsTitle") == (
        "Met Ann",
        "2 uses in the game's scripts",
    )
    assert _placed_rows(screen)[1] == (0, "lever", "checks it  ·  at 5, 6, 7 in Cave")
    assert (
        named("flagUses").property("count") == 2
        and not named("flip").isVisible()
        and not named("flagTray").isVisible()
    )
    screen.entries.pick(1)

    named("savePicker").activated.emit(1)
    _laid_out(ui)
    assert _texts(ui, "placedFacts", "flagsIntro") == (
        "12 flags  ·  2 on  ·  C:/game/one",
        "What the story remembers in this save.",
    )
    assert screen.entries.current.number == 6  # the same flag, to compare
    assert [_entry(screen, row)[::3] for row in range(3)] == [
        (5, "on"),
        (6, "3"),
        (10, ""),
    ]
    screen.flip(6)
    assert (
        screen.changes == [] and not named("flagTray").isVisible()
    )  # titan can't write these saves
    _pressed(ui, "showing", "On")
    assert _listed(screen) == [5, 6] and screen.entries.current.number == 6
    named("entryFilter").setProperty("text", "all day long")  # what is said
    assert _listed(screen) == [5]
    named("entryFilter").setProperty("text", "")
    screen.entries.selectAll()
    ran = []
    monkeypatch.setattr(ws._job, "start", lambda argv, *rest: ran.append(argv) or True)
    ws.runForm({})
    ws.runAll({})
    assert ran == [
        ["u9", "flagset-export", "global", "--flags", "5-6", "--save", "one"],
        ["u9", "flagset-export", "global", "--save", "one"],
    ]
    named("setPicker").activated.emit(1)
    _laid_out(ui)
    assert screen.key == "quest" and _listed(screen) == [6]
    named("setPicker").activated.emit(0)
    named("savePicker").activated.emit(0)
    _laid_out(ui)
    assert (
        screen.entries.count == 0
        and named("entriesEmpty").property("text") == "No flag is on"
    )
    assert not screen.canExport


def test_a_long_list_has_a_scroll_bar_to_drag(placed_page):
    """FluentWinUI3 has none of its own: Qt's stand-in was a dot, nearly as dark as the card."""
    from titan.placed import Thing, numbered

    def many(save):
        things = [Thing(n, f"Flag {n}", role="flag", value=n % 2) for n in range(800)]
        return [
            {
                "flags": sc.PlacedSet(
                    "global",
                    "Global flags",
                    {"placed_map": "global", "numbers": "", "save": save},
                    noun="flag",
                    units="tiles",
                    path="C:/game",
                    open=lambda: numbered((thing.kind, thing) for thing in things),
                )
            }
        ]

    ui = placed_page(many, "flags")
    flags = ui.named("flagList")
    grip = next(i for i in _items(flags) if i.objectName() == "listBarGrip")
    bar = grip.parentItem()
    assert _wait(bar.isVisible)
    assert bar.width() == 14 and grip.height() >= 36  # not 800 rows' share of the bar
    colour = grip.property("color")
    assert (
        min(colour.red(), colour.green(), colour.blue()) > 100
    )  # the cards are about 35
    assert flags.property("contentY") == 0
    _drag(ui, grip, 0, round((bar.height() - grip.height()) / 2))
    QCoreApplication.processEvents()
    middle = flags.property("contentY") / (
        flags.property("contentHeight") - flags.height()
    )
    assert 0.4 < middle < 0.6

    ui.ctl.workspace.flags.search("Flag 799")  # one flag needs none
    QCoreApplication.processEvents()
    assert flags.property("count") == 1 and _wait(lambda: not bar.isVisible())


def test_flags_titan_cannot_tell(placed_page):
    ui = placed_page(lambda save: _story(save, known=False), "flags")
    screen, named = ui.ctl.workspace.flags, ui.named
    assert (
        named("placedFacts").property("text") == "12 flags  ·  C:/game/"
        and not screen.valued
    )
    assert not any(
        i.isVisible()
        for i in _items(ui.window.contentItem())
        if i.objectName() == "showing"
    )
    assert screen.preview["facts"] == [
        {"name": "Now", "value": "not known without a save"}
    ]
    screen.setShowing("on")  # as chosen in a save
    assert screen.entries.count == 12


class _Remembering:
    """A game titan knows most of: its flags have towns and people, it knows what those say, and it can
    write a copy of a save (into *folder*, and among the game's saves)."""

    def __init__(self, folder, caution=""):
        self.folder, self.caution, self.ui = folder, caution, None
        self.on = {
            "": set(),
            "one": {5},
            "two": {5, 9},
        }  # save -> the flags that are on
        self.reads = 0  # how often all conversations were read
        self.stages = ()  # titan.placed.StoryStage

    def __call__(self, save):
        from titan.placed import Thing, numbered

        flags = [
            (5, "Met Ann", "Trinsic", "Ann", (101, 0)),
            (6, "Met Bob", "Trinsic", "Bob", None),
            (7, "Rang bell", "Trinsic", "", None),
            (9, "Paid toll", "Paws", "", None),
        ]
        on = self.on[save]
        things = [
            (
                n,
                Thing(
                    n,
                    name,
                    role="flag",
                    value=int(n in on),
                    portrait=face,
                    details={
                        "town": town,
                        **({"person": who} if who else {}),
                        "about": f"About {name}.",
                    },
                ),
            )
            for n, name, town, who, face in flags
        ]
        return [
            {
                "flags": sc.PlacedSet(
                    "global",
                    "Global flags",
                    {"placed_map": "global", "numbers": "", "save": save},
                    noun="flag",
                    portraits="portraits",
                    path=str(self.folder / save),
                    writer=self._writer(save) if save else None,
                    open=lambda: numbered(
                        things,
                        towns=("Trinsic", "Paws"),
                        talk=self._talk,
                        stages=self.stages,
                    ),
                )
            }
        ]

    def _talk(self):
        from titan.placed import FlagTalk, Reaction, Said

        self.reads += 1
        return FlagTalk(
            {
                5: (
                    Reaction(
                        "Ann",
                        1,
                        Said("“Who art thou?”"),
                        Said("“Hello again.”"),
                        portrait=(101, 0),
                    ),
                    Reaction("Bob", 2, Said(), Said(topics=("Ann", "bread")), "job"),
                ),
                9: tuple(
                    Reaction(f"Guard {n}", n, Said("“Halt!”"), Said("“Pass.”"))
                    for n in range(8)
                ),
            },
            {"Ann": "“I bake.”"},
        )

    def _writer(self, save):
        from titan.placed import FlagWriter
        from titan_desktop.adapter import flavors as fl

        def path():
            return self.folder / f"new{len(self.on)}.sav"

        def write(changes, title):
            if title == "Bad":
                raise ValueError("that title won't do")
            written = path()
            self.on[written.name] = {
                *self.on[save],
                *(n for n, on in changes.items() if on),
            } - {n for n, on in changes.items() if not on}
            self.ui.saves = [
                *self.ui.saves,
                fl.SaveChoice(written.name, title, written.name, str(written)),
            ]
            return written

        return FlagWriter(
            self.folder / save,
            lambda: "In town",
            path,
            write,
            30,
            "Load it.",
            self.caution,
        )

    def shown(self, placed_page, save="one"):
        """The Flags page of the game, looking at *save*."""
        self.ui = ui = placed_page(self, "flags", "u7bg")
        if save:
            ui.ctl.workspace.flags.setSave(save)
        self.wait()
        return ui

    def wait(self):
        """Until the save's flags are listed and what people say is read."""
        screen = _laid_out(self.ui)
        assert _wait(
            lambda: (
                not screen.talk["reading"]
                and (
                    not screen.save
                    or screen.copy.get("file")
                    or screen.copy.get("error")
                )
            )
        )
        QCoreApplication.processEvents()


def _all_named(ui, name):
    """The items called *name* that are to be seen, from the top."""
    from PySide6.QtCore import QPointF

    found = [
        i
        for i in _items(ui.window.contentItem())
        if i.objectName() == name and i.isVisible()
    ]
    return sorted(
        found,
        key=lambda i: (
            i.mapToScene(QPointF(0, 0)).y(),
            i.mapToScene(QPointF(0, 0)).x(),
        ),
    )


def _said_by(ui, name):
    return [i.property("text") for i in _all_named(ui, name)]


def test_flags_by_town_and_person(placed_page, tmp_path):
    game = _Remembering(tmp_path)
    ui = game.shown(placed_page, "")
    screen, named = ui.ctl.workspace.flags, ui.named
    assert screen.town == "Trinsic" and _said_by(ui, "town") == [
        "All flags",
        "Trinsic",
        "Paws",
    ]  # where the story begins
    assert _said_by(ui, "flagPerson") == ["Ann", "Bob", "Trinsic"] and _said_by(
        ui, "flagJob"
    ) == ["“I bake.”", "What no one person has to do with"]
    assert (
        _listed(screen) == [5, 6, 7]
        and named("flagAbout").property("text") == "About Met Ann."
    )
    assert not screen.switchable and named("flagsIdle").property("text").endswith(
        "Choose a save above to switch its flags."
    )
    assert (
        screen.reactions["lines"][0]["on"]["says"] == "“Hello again.”"
        and named("flagLines").property("count") == 1
    )
    _click(_all_named(ui, "town")[2])
    assert screen.town == "Paws" and _listed(screen) == [9]
    QCoreApplication.processEvents()
    assert (
        named("flagLines").property("count") == 5
        and named("allLines").property("text") == "Show all 8"
    )
    _click(named("allLines"))
    assert named("flagLines").property("count") == 8

    named("entryFilter").setProperty("text", "bob")  # is looked for in all towns
    assert (screen.town, _listed(screen), screen.entries.current.number) == ("", [6], 6)
    QCoreApplication.processEvents()
    assert _said_by(ui, "flagPerson") == ["Bob"] and _said_by(ui, "flagJob") == [
        "Trinsic"
    ]
    named("entryFilter").setProperty("text", "")
    assert screen.town == "Trinsic" and _listed(screen) == [
        5,
        6,
        7,
    ]  # the town of the one that was found
    named("entryFilter").setProperty("text", "nobody")
    QCoreApplication.processEvents()
    assert named("entriesEmpty").property("text") == "No flag matches “nobody”"
    named("entryFilter").setProperty("text", "")
    screen.setTown("")
    assert screen.town == "" and _listed(screen) == [5, 6, 7, 9]
    named("savePicker").activated.emit(2)
    game.wait()
    assert screen.town == "" and screen.counts == {
        "": {"on": 2, "all": 4},
        "Trinsic": {"on": 1, "all": 3},
        "Paws": {"on": 1, "all": 1},
    }
    assert game.reads == 1  # what people say is the same in every save


def test_switching_flags_and_writing_them_into_a_new_save(placed_page, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    game = _Remembering(tmp_path)
    ui = game.shown(placed_page)
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.flags, ui.named
    assert (
        named("flagsIntro")
        .property("text")
        .endswith("Switch one and see who talks differently.")
    )
    assert (
        named("flagsIdle").property("text").startswith("Nothing is switched yet.")
        and not named("flagsWrite").isVisible()
    )
    assert [s.property("checked") for s in _all_named(ui, "flagSwitch")] == [
        True,
        False,
        False,
    ]
    assert (
        named("flip").property("text") == "Turn it off"
        and _said_by(ui, "talksDifferently") == []
    )
    _click(named("flip"))
    QCoreApplication.processEvents()
    assert (
        named("flip").property("text") == "Turn it on"
        and _said_by(ui, "talksDifferently") == ["talks differently"] * 2
    )
    assert _texts(ui, "flagsSwitched", "flagsConcern") == (
        "1 change",
        "·  Ann and Bob talk differently",
    )
    _tap(ui, _all_named(ui, "flagSwitch")[2])  # looks at that one too
    QCoreApplication.processEvents()
    assert screen.entries.current.number == 7 and _said_by(ui, "flagWas") == [
        "was on",
        "was off",
    ]
    assert screen.changes == [
        {"number": 5, "name": "Met Ann", "on": False},
        {"number": 7, "name": "Rang bell", "on": True},
    ]
    assert screen.counts["Trinsic"] == {"on": 1, "all": 3} and named(
        "placedFacts"
    ).property("text").startswith("4 flags  ·  1 on")

    _pressed(ui, "showing", "On")
    assert _listed(screen) == [5, 7]  # what is switched off can be switched on again
    _pressed(ui, "showing", "Changed")
    _click(named("flagsUndo"))
    assert [change["number"] for change in screen.changes] == [5] and _listed(
        screen
    ) == [5]
    _click(named("flagsStartOver"))
    assert screen.changes == [] and screen.entries.count == 0
    screen.undo()
    screen.undo()
    assert screen.changes == [] and not screen.canUndo
    _pressed(ui, "showing", "All")
    named("flagList").forceActiveFocus()
    screen.entries.pick(1)
    QTest.keyClick(ui.window, Qt.Key.Key_Space)
    assert screen.changes == [{"number": 6, "name": "Met Bob", "on": True}]
    screen.flip(5)
    QCoreApplication.processEvents()
    chips = _all_named(ui, "flagsChange")
    assert [chip.property("text") for chip in chips] == [
        "Met Bob  on  ×",
        "Met Ann  off  ×",
    ]

    assert (
        _texts(ui, "flagsTitle", "flagsWrite") == ("In town, changed", "Write new3.sav")
        and not named("flagsCaution").isVisible()
    )
    screen.setTitle("Bad")
    _click(named("flagsWrite"))
    assert _wait(lambda: not screen.copy["writing"])
    QCoreApplication.processEvents()
    assert _texts(ui, "flagsWritten", "flagsThen") == (
        "The save could not be written",
        "that title won't do",
    )
    assert len(screen.changes) == 2  # nothing is lost
    screen.setTitle("With Bob")
    _click(named("flagsWrite"))
    assert _wait(lambda: screen.save == "new3.sav")
    game.wait()
    assert game.on["new3.sav"] == {6} and game.on["one"] == {5}
    assert _texts(ui, "flagsWritten", "flagsThen") == (
        "new3.sav is written, and open here now",
        "It is called “With Bob”. Load it.",
    )
    assert (
        screen.changes == []
        and screen.counts["Trinsic"]["on"] == 1
        and [s["slot"] for s in ws.saves] == ["one", "two", "new3.sav"]
    )
    assert (
        named("savePicker").property("currentIndex") == 3
        and screen.entries.current.number == 6
    )
    _click(named("flagsDismiss"))
    QCoreApplication.processEvents()
    assert screen.news == {} and named("flagsIdle").isVisible()


def _stages():
    from titan.placed import StoryStage

    return (
        StoryStage(
            "In Trinsic", "You met Ann.", {5: True, 7: True}, {}, ("Gold isn't there.",)
        ),
        StoryStage(
            "With Bob",
            "Bob likes you.",
            {5: True, 7: True, 6: True},
            {9: "The guard still asks."},
            ("Gold isn't there.",),
            optional=True,
        ),
        StoryStage(
            "In Paws",
            "You paid.",
            {5: True, 7: False, 9: True},
            {6: "Bob still says hello."},
            ("Gold isn't there.", "Nor Ann."),
        ),
        StoryStage(
            "The end",
            "All is well.",
            {5: True, 7: False, 9: True, 20: True},
            {},
            playable=False,
        ),
    )


def test_bringing_the_story_to_a_stage(placed_page, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    game = _Remembering(tmp_path)
    game.stages = _stages()
    ui = game.shown(placed_page, "")
    screen, named = ui.ctl.workspace.flags, ui.named
    assert (
        not screen.staged and not named("storyUpTo").isVisible()
    )  # a new game has nothing to switch
    screen.setSave("one")
    game.wait()

    def closed():
        return (
            named("storyBring") is None
        )  # a popup's items are in the window only while it's open

    def open_dialog():
        assert _wait(closed)
        _click(named("storyUpTo"))
        assert _wait(
            lambda: (
                _all_named(ui, "storyTitle") and named("storyStages").hasActiveFocus()
            )
        )
        QCoreApplication.processEvents()

    def choose(title):
        _tap(
            ui,
            next(
                i for i in _all_named(ui, "storyTitle") if i.property("text") == title
            ),
        )

    open_dialog()
    assert _said_by(ui, "storyTitle") == [
        "In Trinsic",
        "With Bob",
        "In Paws",
        "The end",
    ]
    assert _said_by(ui, "storyPart") == [
        "Play on from here",
        "Only to see what people say",
    ]
    assert _texts(ui, "stageTitle", "stageAbout", "storyBring") == (
        "In Trinsic",
        "You met Ann.",
        "Switch 1 flag",
    )  # where the story goes on
    assert _said_by(ui, "stageMissing") == ["•  Gold isn't there."] and not _said_by(
        ui, "stageLeftOff"
    )
    QTest.keyClick(ui.window, Qt.Key.Key_Down)
    assert (
        named("stageTitle").property("text") == "With Bob"
        and named("stageOptional").isVisible()
    )
    assert _said_by(ui, "stageLeftOff") == ["•  The guard still asks."]
    _click(named("storyCancel"))
    assert _wait(closed) and screen.changes == []

    screen.flip(5)  # by hand, before
    open_dialog()
    choose("With Bob")
    _click(named("storyBring"))
    assert _wait(closed)
    assert [(c["number"], c["on"]) for c in screen.changes] == [
        (7, True),
        (6, True),
    ]  # 5 is on again
    assert (
        named("flagsStory").property("text") == "Story up to: With Bob"
        and named("flagsSwitched").property("text") == "2 changes"
    )
    open_dialog()
    assert _texts(ui, "stageTitle", "storyBring") == ("In Paws", "Switch 2 flags")
    QTest.keyClick(ui.window, Qt.Key.Key_Return)
    assert _wait(closed)
    assert {c["number"]: c["on"] for c in screen.changes} == {
        6: True,
        9: True,
    }  # the optional one stays, and 7 is off as in the save
    assert named("flagsStory").property("text") == "Story up to: In Paws  +  With Bob"
    open_dialog()
    assert _texts(ui, "stageTitle", "storyBring") == (
        "The end",
        "Switch flags",
    )  # flag 20 isn't in this save's list
    assert not named("storyBring").isEnabled()
    choose("In Trinsic")
    assert named("storyBring").property("text") == "Switch 2 flags"
    _click(named("storyBring"))
    assert _wait(closed)
    assert {c["number"]: c["on"] for c in screen.changes} == {
        6: True,
        7: True,
    }  # what the later stage switched is taken back

    screen.undo()  # a stage is one step
    assert {c["number"]: c["on"] for c in screen.changes} == {
        6: True,
        9: True,
    } and screen.story["titles"] == ["In Paws", "With Bob"]
    screen.startOver()
    assert screen.changes == [] and screen.story == {}
    for _ in range(3):
        screen.undo()
    assert [c["number"] for c in screen.changes] == [5] and screen.story == {}


def test_a_stage_one_cannot_go_on_from(placed_page, tmp_path):
    game = _Remembering(tmp_path)
    game.stages = _stages()[:2] + (replace(_stages()[2], playable=False),)
    ui = game.shown(placed_page)
    screen, named = ui.ctl.workspace.flags, ui.named
    screen.bringTo(2)
    QCoreApplication.processEvents()
    assert (
        named("flagsStory")
        .property("text")
        .endswith(
            "In Paws.  Only to see what people say: the game can't be finished from there."
        )
    )
    screen.bringTo(0)
    assert screen.story == {"titles": ["In Trinsic"], "playable": True}
    screen.flip(7)  # the last thing that was switched for it
    assert screen.changes == [] and screen.story == {}
    screen.setSave("two")  # Paws is paid there
    game.wait()
    assert [stage["reached"] for stage in screen.stages] == [
        False,
        False,
        True,
    ] and screen.stages[1]["leftOff"] == []
    screen.bringTo(2)
    assert screen.changes == [] and not screen.canUndo
    screen.bringTo(1)
    _click(named("flagsWrite"))
    assert _wait(lambda: screen.save.startswith("new"))
    game.wait()
    assert (
        game.on[screen.save] == {5, 6, 7, 9} and screen.story == {}
    )  # what the save has stays


def test_a_save_without_a_name_and_two_sets_of_flags(placed_page, tmp_path):
    """Ultima VI: its saves are folders without titles, and both sets have a flag 21."""
    from titan.placed import FlagWriter, Thing, numbered
    from titan_desktop.adapter import flavors as fl

    ui, on = None, {("one", "talk"): {21}, ("one", "quest"): set()}

    def of_flags(save, key, name):
        def write(changes, title):
            assert title == ""
            for other in ("talk", "quest"):
                on["one.001", other] = set(on[save, other])
            on["one.001", key] ^= set(changes)
            ui.saves = [
                *ui.saves,
                fl.SaveChoice("one.001", "", "one.001", str(tmp_path / "one.001")),
            ]
            return tmp_path / "one.001"

        things = [
            (
                n,
                Thing(
                    n,
                    f"{name} {n}",
                    role="flag",
                    value=int(n in on.get((save, key), ())),
                ),
            )
            for n in (21, 26)
        ]
        writer = FlagWriter(
            tmp_path / save,
            lambda: "",
            lambda: tmp_path / "one.001",
            write,
            0,
            "Rename it.",
        )
        return {
            "flags": sc.PlacedSet(
                key,
                f"{name} flags",
                {"placed_map": key, "numbers": "", "save": save},
                noun="flag",
                path=str(tmp_path / save),
                writer=writer if save else None,
                open=lambda: numbered(things),
            )
        }

    def settled():
        screen = _laid_out(ui)
        assert _wait(lambda: screen.copy.get("file"))
        QCoreApplication.processEvents()
        return screen

    ui = placed_page(
        lambda save: [of_flags(save, "talk", "Talk"), of_flags(save, "quest", "Quest")],
        "flags",
        "u6",
    )
    ui.ctl.workspace.flags.setSave("one")
    screen, named = settled(), ui.named
    screen.flip(21)
    screen.select("quest")
    settled()
    assert screen.changes == []  # flag 21 of the other set is switched, not this one
    assert (
        named("flagsIntro").property("text") == "What the story remembers in this save."
    )  # titan can't tell who talks differently
    screen.flip(21)
    screen.select("talk")
    settled()
    assert screen.changes == [{"number": 21, "name": "Talk 21", "on": False}]
    assert (
        named("flagsWrite").property("text") == "Write one.001"
        and not named("flagsTitle").isVisible()
    )
    _click(named("flagsWrite"))
    assert _wait(lambda: screen.save == "one.001")
    settled()
    assert on["one.001", "talk"] == set() and on["one", "talk"] == {21}
    assert _texts(ui, "flagsWritten", "flagsThen") == (
        "one.001 is written, and open here now",
        "Rename it.",
    )
    assert screen.changes == []
    screen.select("quest")  # what was switched there goes on in the copy
    settled()
    assert screen.changes == [{"number": 21, "name": "Quest 21", "on": True}]


def test_what_is_switched_waits_while_another_save_is_open(placed_page, tmp_path):
    game = _Remembering(tmp_path, "Not tried yet.")
    ui = game.shown(placed_page)
    screen = ui.ctl.workspace.flags
    screen.flip(6)
    screen.flip(9)
    screen.setTitle("Mine")
    screen.setSave("two")
    game.wait()
    assert screen.changes == []
    screen.flip(9)
    game.on["one"].add(9)  # the game was saved into it again meanwhile
    screen.setSave("one")
    game.wait()
    assert (
        screen.changes == [{"number": 6, "name": "Met Bob", "on": True}]
        and screen.copy["title"] == "Mine"
    )
    QCoreApplication.processEvents()
    assert _texts(ui, "flagsCaution", "flagsTitle") == ("Not tried yet.", "Mine")
    ui.ctl.openGame("u7bg")  # the game is opened again
    assert _wait(
        lambda: (
            ui.ctl.workspace
            and not ui.ctl.workspace.loading
            and ui.ctl.workspace.flags is not screen
        )
    )
    ui.ctl.workspace.selectPage("flags")
    ui.ctl.workspace.flags.setSave("two")
    game.wait()
    assert ui.ctl.workspace.flags.changes == [
        {"number": 9, "name": "Paid toll", "on": False}
    ]


def test_a_save_titan_cannot_read(placed_page):
    broken = sc.PlacedSet(
        "one",
        "Old",
        {"placed_map": "one", "numbers": ""},
        noun="part",
        open=lambda: 1 / 0,
    )
    ui = placed_page(lambda save: [{"saves": broken}], "saves")
    assert (
        ui.named("placedError").property("title") == "titan can't read this save"
        and ui.named("placedError").isVisible()
    )


def test_flags_from_titan_are_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: a new game of Ultima VII with a script that sets a flag, and
    a save that gets a copy with that flag set."""
    import csv
    import io
    import struct
    import zipfile

    base = machine.make("u7bg", tmp_path / "BG")
    static = base / "STATIC"
    code = b"\x13\x43\5\0\x42\6\0\x25"  # sets flag 5, and looks at flag 6
    body = struct.pack("<H3H", 0, 0, 0, 0) + code
    (static / "USECODE").write_bytes(struct.pack("<HH", 0x401, len(body)) + body)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("flaginit", bytes([0, 0, 0, 0, 0, 0, 1]))
    for path in (static / "INITGAME.DAT", base / "exult00bg.sav"):
        path.write_bytes(b"A save".ljust(80, b"\0") + stream.getvalue())
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    screen = _go(ui, "flags")
    assert screen.placedSet["error"] == "" and [
        _entry(screen, row)[::3] for row in range(2)
    ] == [(5, ""), (6, "on")]
    screen.entries.pick(1)
    _laid_out(ui)
    assert _placed_rows(screen)[0][2].startswith("checks it")
    ws.runForm({"output": str(tmp_path / "flag.csv")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    with open(tmp_path / "flag.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [(row["entry"], row["value"], row["note"]) for row in rows] == [
        ("6", "1", ""),
        ("6", "", "checks it"),
    ]

    old = (base / "exult00bg.sav").read_bytes()
    ui.named("savePicker").activated.emit(1)
    _laid_out(ui)
    assert (
        _wait(lambda: screen.copy.get("file") == "exult01bg.sav")
        and screen.changes == []
    )
    screen.flip(5)
    screen.flip(6)
    screen.write()
    assert _wait(lambda: screen.news and screen.save.endswith("exult01bg.sav")), (
        screen.news
    )
    _laid_out(ui)
    assert [_entry(screen, row)[0] for row in range(2)] == [5, 6] and [
        flag.value for flag in screen.entries._rows
    ] == [1, 0]
    assert (
        screen.news["title"] == "A save, changed"
        and (base / "exult00bg.sav").read_bytes() == old
    )


# -- Object types and Places & zones -----------------------------------------------------------
def _known(many=0):
    """What titan knows of the kinds of things and of the places in a game. *many* gives as many
    more kinds."""
    from titan.placed import Thing, numbered

    axe = Thing(
        100,
        "axe",
        role="type",
        note="weapon, 9 damage",
        details={"weight": 3, "worn": "both hands"},
        picture=(100, 0),
    )
    kinds = [
        axe,
        Thing(101, role="type", details={"flags": "solid, water"}),
        *(Thing(500 + n, f"thing {n}", role="type") for n in range(many)),
    ]
    cove = Thing(
        1,
        "Cove",
        (5, 6, 0),
        role="place",
        details={"map": "Main world", "covers": "0, 0 to 9, 9"},
        map="0",
    )
    places = [
        cove,
        Thing(
            2,
            "Hall",
            (1, 2, 0),
            role="place",
            note="a tavern",
            details={"map": "Cave"},
            map="7",
        ),
        Thing(3, "Ship", role="place", details={"pieces": 9}, picture=(102, 0)),
    ]

    def listed(key, title, noun, things):
        return sc.PlacedSet(
            key,
            title,
            {"placed_map": key, "numbers": ""},
            ("TYPES.DAT",),
            noun=noun,
            units="tiles",
            pictures="objects",
            path=f"C:/game/{key}",
            open=lambda: numbered((t.kind, t) for t in things),
        )

    return [
        {
            "types": listed("objects", "Objects", "type", kinds),
            "places": listed("places", "Towns", "town", places),
        }
    ]


def test_what_is_special_about_each_kind_of_thing(placed_page, monkeypatch):
    ui = placed_page(lambda save: _known(many=1500), "types")
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.types, ui.named
    assert (
        ws.screen == "types"
        and ws.selected["name"] == "typeset-export"
        and not named("savePicker").isVisible()
    )
    assert _texts(ui, "screenTitle", "placedFacts") == (
        "Objects",
        "1,502 types  ·  TYPES.DAT",
    )
    assert [_entry(screen, row) for row in range(2)] == [
        (100, "axe", "weapon, 9 damage", ""),
        (101, "", "", ""),
    ]
    assert _texts(ui, "placedTitle", "placedNote", "selection") == (
        "axe",
        "weapon, 9 damage",
        "Type 100 selected",
    )
    assert screen.preview["facts"][1:] == [
        {"name": "Weight", "value": "3"},
        {"name": "Worn", "value": "both hands"},
    ]
    large = named("placedLarge")
    assert _wait(lambda: large.isVisible() and _shows(ui, large, "#ff0000"))
    assert (
        large.height() > 150
        and not named("placedPicture").isVisible()
        and not named("placedRows").isVisible()
    )
    assert not named("openMap").isVisible()

    named("entryFilter").setProperty("text", "water")  # by what is known of it
    _laid_out(ui)
    assert _listed(screen) == [101] and _texts(ui, "placedTitle") == ("Type 101",)
    assert not large.isVisible() and not named("openPicture").isVisible()  # it has none
    started = []
    monkeypatch.setattr(
        ws.job, "start", lambda argv, *rest: started.append(argv) or True
    )
    ws.runForm({})
    assert started[-1][:2] == ["u9", "typeset-export"] and started[-1][-2:] == [
        "--types",
        "101",
    ], started


def test_from_a_kind_of_thing_to_its_sprite(placed_page, monkeypatch):
    from titan_desktop.adapter import pictures as pc
    from titan_desktop.adapter import placed as pl

    sets = (_sprites("people", "People"), _sprites(names="sprite"))
    monkeypatch.setattr(
        sc, "pictures", lambda flavor, data, subject: sc.Listing(sets, None)
    )
    monkeypatch.setattr(
        pl,
        "pictures",
        lambda flavor, config, key: pc.Pictures(sets[1], sets[1].open(), "sprites"),
    )
    ui = placed_page(lambda save: _known(), "places")
    ws, named = ui.ctl.workspace, ui.named
    ws.places.entries.pick(2)
    _laid_out(ui)
    assert (
        _wait(lambda: named("openPicture").isVisible())
        and named("openPicture").property("text") == "Open in Sprites"
    )
    _click(named("openPicture"))  # the page wasn't open before
    _drawn(ui)
    assert (
        ws.screen == "sprites"
        and ws.sprites.key == "objects"
        and ws.sprites.entries.current.number == 102
    )
    ws.sprites.entries.setFilter("110")
    _go(ui, "types")
    _click(named("openPicture"))  # now it is, and a filter hides the sprite
    _drawn(ui)
    assert (
        ws.sprites.entries.current.number == 100
        and named("pictureFilter").property("text") == ""
    )
    ws.sprites.select("people")  # and one may go on from there
    _drawn(ui)
    assert ws.sprites.key == "people" and ws.sprites.entries.current.number == 100


def test_from_a_spell_to_its_icon(placed_page, monkeypatch):
    from titan_desktop.adapter import pictures as pc
    from titan_desktop.adapter import placed as pl

    icons = _sprites(names="icon", noun="icon")
    monkeypatch.setattr(
        sc, "pictures", lambda flavor, data, subject: sc.Listing((icons,), None)
    )
    monkeypatch.setattr(
        pl,
        "pictures",
        lambda flavor, config, key: pc.Pictures(icons, icons.open(), "gumps"),
    )
    ui = placed_page(lambda save: _known(), "types")
    ws, named = ui.ctl.workspace, ui.named
    _laid_out(ui)
    assert (
        _wait(lambda: named("openPicture").isVisible())
        and named("openPicture").property("text") == "Open in Gumps"
    )
    _click(named("openPicture"))
    _drawn(ui)
    assert ws.screen == "gumps" and ws.gumps.entries.current.number == 100


def test_places_and_the_maps_they_are_on(placed_page):
    ui = placed_page(lambda save: _known(), "places")
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.places, ui.named
    assert (
        ws.selected["name"] == "placeset-export" and not named("savePicker").isVisible()
    )
    assert _texts(ui, "screenTitle", "placedFacts") == (
        "Towns",
        "3 towns  ·  TYPES.DAT",
    )
    assert [_entry(screen, row)[1:3] for row in range(3)] == [
        ("Cove", "Main world"),
        ("Hall", "a tavern  ·  Cave"),
        ("Ship", ""),
    ]
    assert [fact["name"] for fact in screen.preview["facts"]] == [
        "Map",
        "Place",
        "Covers",
    ]
    named("entryFilter").setProperty("text", "cave")
    _laid_out(ui)
    assert (
        _texts(ui, "placedTitle", "placedNote") == ("Hall", "a tavern")
        and named("openMap").isVisible()
    )
    _click(named("openMap"))
    assert ws.screen == "maps" and ws.maps.key == "7"


def test_kinds_and_places_are_the_same_in_every_save(placed_page):
    asked = []
    ui = placed_page(
        lambda save: asked.append(save) or [*_known(), *_in_game(save)], "npcs"
    )
    ui.ctl.workspace.npcs.setSave("one")
    _laid_out(ui)
    asked.clear()
    screen = _go(ui, "types")
    assert set(asked) == {""} and screen.key == "objects"
    assert _go(ui, "npcs").save == "one"


def test_types_and_places_from_titan_are_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: Ultima VII's one ground tile, and its towns."""
    import csv

    base = machine.make("u7bg", tmp_path / "BG")
    (base / "STATIC" / "TFA.DAT").write_bytes(b"\1\0\0" + bytes(3 * 1024 + 509))
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ui.window.show()
    screen = _go(ui, "types")
    screen.select("ground")
    _laid_out(ui)
    assert screen.placedSet["error"] == "" and _entry(screen, 0)[:2] == (0, "a shape")
    assert (
        _wait(lambda: screen.placedSet["picturesPage"] == "tiles")
        and ui.named("openPicture").property("text") == "Open in Tiles"
    )
    ws.runForm({"output": str(tmp_path / "ground.csv")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    with open(tmp_path / "ground.csv", encoding="utf-8", newline="") as file:
        assert [(row["entry"], row["name"]) for row in csv.DictReader(file)] == [
            ("0", "a shape")
        ]
    screen = _go(ui, "places")
    assert screen.placedSet["error"] == "" and "Trinsic" in [
        _entry(screen, row)[1] for row in range(screen.entries.count)
    ]


# -- conversations, books, names and scripts -----------------------------------------
def _written(
    key="books", title="Books", texts=None, *, noun="book", short=False, broken=()
):
    """A set of texts, as titan lists it. *texts*: number -> name, and the lines of each."""
    from titan.texts import Text, TextEntry, TextSet

    texts = (
        texts
        if texts is not None
        else {
            n: (f"Tale {n}", [f"Once upon a time, number {n}.", "The end."])
            for n in range(3, 33)
        }
    )

    def read(number):
        if number in broken:
            raise KeyError(number)
        return Text((tuple(map(_line, texts[number][1])),), {"quality": number})

    entries = [
        TextEntry(number, name, "a note" if number % 2 else "")
        for number, (name, _lines) in texts.items()
    ]
    return sc.TextSet(
        key,
        title,
        {"text_set": key, "numbers": ""},
        ("USECODE",),
        noun=noun,
        path=f"C:/U9/{key}.flx",
        open=lambda: TextSet(entries, None if short else read, short=short),
    )


def _line(line):
    from titan.texts import Line

    return line if isinstance(line, Line) else Line(line)


@pytest.fixture
def texts_page(desktop, tmp_path, monkeypatch):
    """Call it with sets of texts: Ultima IX's Books & signs page in a window, showing them, or
    another one."""
    from types import SimpleNamespace

    from titan_desktop.adapter import flavors as fl

    flavor = fl.Flavor(
        "u9",
        "configured",
        "Installed",
        "install",
        "",
        "",
        {},
        (),
        False,
        True,
        "",
        "",
        titan=SimpleNamespace(config={}),
    )
    monkeypatch.setattr(fl, "list_flavors", lambda ids, data: [flavor])
    ui = desktop(tmp_path / "none.toml")

    def show(*sets, page="books"):
        ui.sets = {page: sets}
        monkeypatch.setattr(
            sc,
            "texts",
            lambda flavor, data, subject: sc.Listing(ui.sets.get(subject, ()), None),
        )
        ui.ctl.openGame("u9")
        assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
        ui.ctl.workspace.selectPage(page)
        ui.window.show()
        _read_out(ui)
        assert _wait(
            lambda: not ui.named("primaryButton").isVisible()
        )  # the picker has faded out
        return ui

    return show


def _read_out(ui):
    """Wait until the open page's set, what was found in it and the current text are on show; its
    screen."""
    screen = ui.ctl.workspace.property(ui.ctl.workspace.screen)

    def done():
        current = screen.entries.current
        return (
            not screen.loading
            and screen.textSet.get("reading") is False
            and not screen.searching
            and (
                current is None
                or screen.preview.get("number") == current.number
                and screen._preview["key"] == screen._look_key(screen.item, current)
            )
        )

    assert _wait(done), screen.textSet
    QCoreApplication.processEvents()
    return screen


def _type(ui, words):
    ui.named("entryFilter").setProperty("text", words)
    return _read_out(ui)


def _delegates(ui):
    """What the lines in sight say, by their row."""
    items = ui.named("textLines").property("contentItem").childItems()
    return {
        i.property("index"): i
        for i in items
        if i.property("index") is not None and i.property("line") is not None
    }


def test_books_are_listed_and_read(texts_page, monkeypatch):
    ui = texts_page(
        _written(),
        _written("signs", "Signs", {7: ("Beware", ["Beware!"])}, noun="sign"),
    )
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.books, ui.named
    assert ws.screen == "books" and ws.selected["name"] == "bookset-export"
    assert _texts(ui, "screenTitle", "setCount", "textSetFacts") == (
        "Books",
        "2 sets",
        "30 books  ·  USECODE",
    )
    assert _entry(screen, 0) == (3, "Tale 3", "a note", "") and _entry(screen, 1) == (
        4,
        "Tale 4",
        "",
        "",
    )
    assert _texts(ui, "textTitle", "textNote", "selection") == (
        "Tale 3",
        "a note",
        "Book 3 selected",
    )
    assert (
        screen.preview["facts"] == [{"name": "Quality", "value": "3"}]
        and screen.lines.rowCount() == 2
    )
    assert (
        _wait(lambda: len(_delegates(ui)) == 2) and not named("wholeText").isVisible()
    )

    _click(named("copyText"))
    assert _wait(
        lambda: (
            QGuiApplication.clipboard().text()
            == "Once upon a time, number 3.\nThe end."
        )
    )
    ran = []
    monkeypatch.setattr(
        ws._job, "start", lambda argv, title, *rest: ran.append(argv) or True
    )
    screen.entries.pick(2, False, True)
    assert screen.selectionText == "3 books selected"
    ws.runForm({"output_format": "json"})
    ws.runAll({})
    assert ran == [
        ["u9", "bookset-export", "books", "--books", "3-5", "--format", "json"],
        ["u9", "bookset-export", "books"],
    ]

    screen.select("signs")
    _read_out(ui)
    assert _texts(ui, "screenTitle", "textTitle", "selection") == (
        "Signs",
        "Beware",
        "Sign 7 selected",
    )


def test_the_filter_looks_through_the_texts(texts_page):
    ui = texts_page(_written(), _written("signs", "Signs"))
    named = ui.named
    screen = _type(ui, "number  12")
    assert (
        _listed(screen) == [12]
        and _entry(screen, 0)[2] == "Once upon a time, number 12. The end."
    )
    assert screen.preview["first"] == 0 and screen.lines._lines.row(0)["pieces"] == [
        "Once upon a time, ",
        "number 12",
        ".",
    ]
    assert _wait(lambda: 0 in _delegates(ui))
    [body] = [i for i in _items(_delegates(ui)[0]) if i.property("marks") is not None]
    assert "background-color" in body.property("text")
    assert _type(ui, "tale 3") and _listed(screen) == [3, 30, 31, 32]  # names too
    assert _type(ui, "3 tale") and _listed(screen) == [
        3
    ]  # the words of a name in any order, and whole numbers
    _type(ui, "the end")
    assert len(_listed(screen)) == 30 and screen.preview["first"] == 1
    _type(ui, "8-10")
    assert _listed(screen) == [8, 9, 10] and screen.lines._lines.row(1)["pieces"] == []
    _type(ui, "dragons")
    assert (
        _listed(screen) == []
        and named("entriesEmpty").property("text") == "No book matches “dragons”"
    )
    assert not named("textTitle").isVisible() and not named("export").isEnabled()
    _type(ui, "number 12")
    screen.select("signs")  # another set starts without the filter
    _read_out(ui)
    assert (
        named("entryFilter").property("text") == ""
        and len(_listed(screen)) == 30
        and _entry(screen, 0)[2] == "a note"
    )


def test_names_that_match_show_while_titan_looks_through_the_texts(
    texts_page, monkeypatch
):
    import threading

    from titan_desktop.adapter import texts as tx

    ui = texts_page(_written())
    screen, named = ui.ctl.workspace.books, ui.named
    looked_for, go = [], threading.Event()
    find = tx.Texts.find

    def slow(texts, words, *between):
        looked_for.append(words)
        go.wait(20)
        return find(texts, words, *between)

    monkeypatch.setattr(tx.Texts, "find", slow)
    named("entryFilter").setProperty("text", "e")
    named("entryFilter").setProperty("text", "tale 2")
    QCoreApplication.processEvents()
    assert (
        screen.searching
        and named("searching").isVisible()
        and screen.entries.count == 30
    )  # for a moment
    assert named("searching").property("text") == "Looking through the books…"
    assert _wait(
        lambda: screen.entries.count == 0
    )  # there is no tale 2, whatever is in the books
    assert _wait(
        screen._drawn.is_set
    )  # titan waits while the window draws them, and no longer
    named("entryFilter").setProperty("text", "time, number 2")
    go.set()
    _read_out(ui)
    assert looked_for == [
        "e",
        "time, number 2",
    ]  # one at a time, and only the latest words
    assert _listed(screen) == list(range(20, 30)) and not named("searching").isVisible()


def test_a_conversation_leads_on(texts_page):
    from titan.texts import Line

    talk = [
        Line("Hail.", "said"),
        Line("name", "asked"),
        Line("I am Ann.", "said", 1),
        Line("goes on at “Farewell.”", "does", 1, to=59),
        *(Line(f"line {n}", "said", who="Bo") for n in range(4, 59)),
        Line("Farewell.", "said"),
        Line("name, job", "offers"),
    ]
    ui = texts_page(
        _written("people", "Conversations", {4: ("Ann", talk)}, noun="conversation"),
        page="conversations",
    )
    screen, named = ui.ctl.workspace.conversations, ui.named
    assert not named("setCount").isVisible() and _texts(
        ui, "textTitle", "selection"
    ) == ("Ann", "Conversation 4 selected")
    lines = named("textLines")
    assert _wait(lambda: 3 in _delegates(ui)) and 59 not in _delegates(
        ui
    )  # only those in sight are made
    said = {
        n: next(
            i.property("text") for i in _items(row) if i.property("marks") is not None
        )
        for n, row in _delegates(ui).items()
    }
    assert said[1] == "name" and "Bo: line 4" in said[4]
    links = [
        n
        for n, row in _delegates(ui).items()
        if any(i.objectName() == "textLink" and i.isVisible() for i in _items(row))
    ]
    assert links == [3] and not named("textBack").isVisible()
    link = next(i for i in _items(_delegates(ui)[3]) if i.objectName() == "textLink")
    _tap(ui, link)
    assert _wait(lambda: 59 in _delegates(ui)) and lines.property("contentY") > 0
    assert _wait(lambda: named("textBack").isVisible())
    _click(named("textBack"))
    assert _wait(lambda: 3 in _delegates(ui)) and not named("textBack").isVisible()
    assert screen.preview["number"] == 4


def test_messages_are_whole_in_the_list(texts_page, monkeypatch):
    messages = {
        500000 + n: (f"Thou canst not do that. Reason {n}", []) for n in range(5000)
    }
    ui = texts_page(
        _written("messages", "Messages", messages, noun="message", short=True),
        page="text",
    )
    ws, screen, named = ui.ctl.workspace, ui.ctl.workspace.text, ui.named
    assert (
        named("textSetFacts").property("text") == "5,000 messages  ·  USECODE"
        and not named("textTitle").isVisible()
    )
    screen.entries.pick(1)
    _read_out(ui)
    assert (
        named("wholeText").isVisible()
        and named("wholeText").property("text")
        == "Thou canst not do that. Reason 1\n\na note"
    )
    _type(ui, "reason 77")
    assert _listed(screen) == [500077] and _entry(screen, 0)[2] == "a note"
    ran = []
    monkeypatch.setattr(
        ws._job, "start", lambda argv, title, *rest: ran.append(argv) or True
    )
    ws.runForm({})
    assert ran == [["u9", "textset-export", "messages", "--texts", "500077"]]


def test_texts_titan_cannot_read(texts_page):
    broken = replace(_written("signs", "Signs", noun="sign"), open=lambda: 1 / 0)
    ui = texts_page(_written(broken=(3,)), broken)
    screen, named = ui.ctl.workspace.books, ui.named
    assert named("textError").isVisible() and "damaged" in named("textError").property(
        "text"
    )
    assert not named("copyText").isVisible()
    assert (
        _type(ui, "once upon")
        and 3 not in _listed(screen)
        and len(_listed(screen)) == 29
    )
    screen.select("signs")
    assert _wait(lambda: named("textSetError").isVisible())
    assert named("textSetError").property("title") == "titan can't read these signs"


def test_texts_read_again_keep_the_filter(texts_page):
    ui = texts_page(_written())
    ws = ui.ctl.workspace
    screen = _type(ui, "number 12")
    ui.sets = {
        "books": (
            replace(
                _written(
                    texts={
                        12: ("Tale", ["number 12"]),
                        13: ("Tale", ["number 12, again"]),
                        14: ("x", ["y"]),
                    }
                ),
                stamp=(1, 1),
            ),
        )
    }
    ws.follow(ws.flavor_object, ws._status, None, {})
    assert _wait(lambda: _listed(screen) == [12, 13])
    assert ui.named("entryFilter").property("text") == "number 12"


def test_texts_from_titan_are_searched_and_exported(desktop, tmp_path, machine):
    """The whole way, with titan itself: the names in Ultima VII, and a script."""
    import struct

    base = machine.make("u7bg", tmp_path / "BG")
    code = b"\x1d\0\0\x33\x25"  # says the first text
    body = struct.pack("<H", 6) + b"Hail!\0" + struct.pack("<3H", 0, 0, 0) + code
    (base / "STATIC" / "USECODE").write_bytes(
        struct.pack("<HH", 0x401, len(body)) + body
    )
    toml = tmp_path / "titan.toml"
    toml.write_text(f'[u7bg.game]\nbase = "{base.as_posix()}"\n', encoding="utf-8")
    ui = desktop(toml)
    assert _wait(lambda: ui.ctl._statuses)
    ui.ctl.openGame("u7")
    assert _wait(lambda: ui.ctl.workspace and not ui.ctl.workspace.loading)
    ws = ui.ctl.workspace
    ui.window.show()
    ws.selectPage("scripts")
    screen = _read_out(ui)
    assert [e.number for e in screen.entries._rows] == [
        0x401
    ] and screen.lines.rowCount() > 0
    assert _listed(_type(ui, "hail!")) == [0x401]
    ws.runForm({"output": str(tmp_path / "out")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert ws.job.outcome["category"] == "ok", ws.job.log
    [file] = (tmp_path / "out").iterdir()
    assert "Hail!" in file.read_text(encoding="utf-8")

    ws.selectPage("text")
    screen = _read_out(ui)
    assert (screen.key, _listed(screen)) == ("objects", [0]) and _entry(screen, 0)[
        1
    ] == "a shape"
    ws.runAll({"output": str(tmp_path / "names.csv")})
    assert _wait(lambda: not ws.job.running and ws.job.outcome), ws.job.log
    assert (tmp_path / "names.csv").read_text(encoding="utf-8").splitlines() == [
        "number,text,note",
        "0,a shape,",
    ], ws.job.log
