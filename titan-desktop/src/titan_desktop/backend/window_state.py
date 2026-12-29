"""Remember the main window between runs: maximized by default, else the last size and place."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QGuiApplication, QWindow

_MAXIMIZED = "window/maximized"
_GEOMETRY = "window/geometry"  # normal (un-maximized) x, y, width, height


def _on_screen(rect: QRect) -> bool:
    """Enough of the window (its title bar area) is on some screen to grab it."""
    probe = QRect(rect.x(), rect.y(), rect.width(), min(rect.height(), 48))
    return any(
        s.availableGeometry().intersected(probe).width() >= 120
        for s in QGuiApplication.screens()
    )


def show(window: QWindow, settings: QSettings) -> None:
    """Show the window as it was last closed; maximized on first run."""
    saved = settings.value(_GEOMETRY)
    if saved:
        try:
            x, y, w, h = (int(v) for v in saved)
        except (TypeError, ValueError):
            saved = None
        else:
            rect = QRect(
                x, y, max(w, window.minimumWidth()), max(h, window.minimumHeight())
            )
            if _on_screen(rect):
                window.setGeometry(rect)  # also what un-maximizing returns to
            else:
                saved = None
    maximized = str(settings.value(_MAXIMIZED, "true")).lower() == "true"
    if maximized or not saved:
        window.showMaximized()
    else:
        window.showNormal()


def save(window: QWindow, settings: QSettings) -> None:
    states = window.windowStates()
    if states & Qt.WindowState.WindowMinimized:
        return  # closed from the taskbar while minimized: keep what we had
    maximized = bool(
        states & (Qt.WindowState.WindowMaximized | Qt.WindowState.WindowFullScreen)
    )
    settings.setValue(_MAXIMIZED, "true" if maximized else "false")
    if not maximized:  # a maximized geometry is the screen; keep the last normal one
        g = window.geometry()
        settings.setValue(_GEOMETRY, [g.x(), g.y(), g.width(), g.height()])
    settings.sync()
