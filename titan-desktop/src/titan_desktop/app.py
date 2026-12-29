"""Entry point: ``titan-desktop`` / ``python -m titan_desktop``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

QML_DIR = Path(__file__).parent / "qml"
STYLE = "FluentWinUI3"  # Qt >= 6.8; cross-platform WinUI 3 look
WINDOW_BG = "#0D0D10"  # keep in sync with Theme.bgDeep


def _parse(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="titan-desktop", description="Desktop UI for TITAN."
    )
    p.add_argument(
        "-c", "--config", help="titan.toml to use (default: titan's own search order)"
    )
    p.add_argument("--game", help="open this game directly (e.g. u8, u7, u9)")
    p.add_argument(
        "--flavor",
        help="with --game: open this flavor (e.g. exult, mod:sifixes, "
        "u7si/mod:sifixes); default: the flavor picker",
    )
    p.add_argument(
        "--page", help="with --game: open this page (e.g. maps, sprites, all)"
    )
    p.add_argument(
        "--command", help="with --game: select this titan command (e.g. shape-export)"
    )
    p.add_argument(
        "--screenshot",
        metavar="PNG",
        help="render, save a screenshot, and exit (dev/QA)",
    )
    p.add_argument(
        "--delay", type=int, default=2500, help="ms before --screenshot (default 2500)"
    )
    p.add_argument("--size", default="", help="window size WxH, e.g. 1320x840")
    return p.parse_args(argv)


def load_window(controller):
    """The QML engine with the main window loaded. Keep it: the window lives in it."""
    from PySide6.QtQml import QQmlApplicationEngine

    from titan_desktop.backend.pictures import PictureImages
    from titan_desktop.backend.stage import StageImages

    # How long a thread that computes keeps Python to itself while others want it. QML asks the
    # models hundreds of small things for one page of pictures, and waits that long for each
    # while the next pictures are drawn. Less than 1 ms counts as none on Windows, and makes
    # several busy threads many times slower.
    sys.setswitchinterval(0.001)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(QML_DIR))
    engine.addImageProvider("pictures", PictureImages())
    engine.addImageProvider("stage", StageImages())
    engine.rootContext().setContextProperty("app", controller)
    engine.load(str(QML_DIR / "Main.qml"))
    return engine


def main(argv: list[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    import os

    # Windows otherwise sends QML warnings to the debugger, where nobody sees them.
    os.environ.setdefault("QT_FORCE_STDERR_LOGGING", "1")
    if args.screenshot:
        # Render without a visible window. A real window that is covered or minimised
        # stops Qt Quick's render loop -- and with it all animations -- so screenshots
        # of an on-screen window can freeze on the first frame.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if (
            sys.platform == "win32"
        ):  # offscreen has no font database of its own on Windows
            os.environ.setdefault(
                "QT_QPA_FONTDIR",
                os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"),
            )

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QImageReader
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle

    from titan_desktop import platform
    from titan_desktop.backend import window_state
    from titan_desktop.backend.controller import AppController

    QQuickStyle.setStyle(STYLE)
    # Hinted, native glyphs: Qt's default distance-field text looks soft at UI sizes on
    # Windows. Text inside scaled items (picker cards) opts back into Qt rendering.
    QQuickWindow.setTextRenderType(QQuickWindow.TextRenderType.NativeTextRendering)
    QGuiApplication.setApplicationName("titan-desktop")
    QGuiApplication.setApplicationDisplayName("TITAN")
    app = QGuiApplication(sys.argv[:1])
    # Qt refuses to decode images over 256 MB, and a PNG decodes at full size before any
    # scaling: a 10560 x 7232 U8 map showed black. 3.5 GB shows a full-size U7 world (~2.5 GB)
    # and U9 region (~3.1 GB); anything larger gets the Maps page's "too large" notice.
    QImageReader.setAllocationLimit(3584)  # MB
    try:  # Qt >= 6.8: the UI is designed dark-first
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    except AttributeError:
        pass

    controller = AppController(args.config)
    engine = load_window(controller)
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    if args.size or args.screenshot:  # dev/QA: a fixed size, nothing remembered
        if args.size:
            w, h = (int(v) for v in args.size.lower().split("x"))
            window.resize(w, h)
        window.show()
    else:
        window_state.show(window, controller.settings)
        # Not window.closing: PySide6 can't pass its QQuickCloseEvent to a Python slot.
        app.aboutToQuit.connect(lambda: window_state.save(window, controller.settings))
    platform.style_title_bar(window, WINDOW_BG)

    if args.game:
        controller.openGame(args.game)
        state = {"flavor": False, "jumped": False}

        def jump(ws) -> None:
            if args.page:
                ws.selectPage(args.page)
            if args.command:
                ws.selectPage("all")
                ws.setQuery(args.command)
                row = ws.commands.indexOf("name", args.command)
                if row >= 0:
                    ws.selectCommand(row)

        def when_ready() -> None:
            """Flavors and the command tree load in the background; act once they're in."""
            if (
                args.flavor
                and not state["flavor"]
                and controller.picking
                and not controller.flavorsLoading
            ):
                state["flavor"] = True
                rows = [
                    controller.flavors.get(i) for i in range(controller.flavors.count)
                ]
                match = next(
                    (r["id"] for r in rows if args.flavor in (r["id"], r["key"])), None
                )
                if match:
                    controller.openFlavor(match)
            ws = controller.workspace
            if ws is None or state["jumped"] or not (args.page or args.command):
                return
            if ws.loading:
                ws.loadingChanged.connect(when_ready)
                return
            state["jumped"] = True
            jump(ws)

        controller.pickingChanged.connect(when_ready)
        controller.workspaceChanged.connect(when_ready)
        when_ready()

    if args.screenshot:

        def shoot() -> None:
            window.grabWindow().save(args.screenshot)
            app.quit()

        QTimer.singleShot(args.delay, shoot)

    code = app.exec()
    controller.close()
    del engine
    return code


if __name__ == "__main__":
    sys.exit(main())
