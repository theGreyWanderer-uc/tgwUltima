"""The main window starts maximized, then comes back as it was last closed."""

from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault(
        "QT_QPA_FONTDIR",
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"),
    )

import titan_desktop  # noqa: E402,F401  (Windows ICU fix runs before PySide6 loads)
from PySide6.QtCore import QCoreApplication, QRect, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QWindow  # noqa: E402

from titan_desktop.backend import window_state  # noqa: E402


def _window() -> QWindow:
    w = QWindow()
    w.setMinimumWidth(980)
    w.setMinimumHeight(640)
    return w


def _maximized(w: QWindow) -> bool:
    QCoreApplication.processEvents()
    return bool(w.windowStates() & Qt.WindowState.WindowMaximized)


def test_first_run_maximized_then_remembers_normal_size(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    screen = app.primaryScreen().availableGeometry()

    first = _window()
    window_state.show(first, settings)
    assert _maximized(first)
    window_state.save(first, settings)
    first.close()

    second = _window()
    window_state.show(second, settings)
    assert _maximized(second)
    second.showNormal()
    rect = QRect(screen.x() + 40, screen.y() + 30, 1000, 700)
    second.setGeometry(rect)
    QCoreApplication.processEvents()
    window_state.save(second, settings)
    second.close()

    third = _window()
    window_state.show(third, settings)
    assert not _maximized(third)
    assert third.geometry() == rect
    third.close()


def test_off_screen_geometry_falls_back_to_maximized(tmp_path):
    QGuiApplication.instance() or QGuiApplication([])
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings.setValue("window/maximized", "false")
    settings.setValue("window/geometry", [-50000, -50000, 1000, 700])

    w = _window()
    window_state.show(w, settings)
    assert _maximized(w)
    w.close()
