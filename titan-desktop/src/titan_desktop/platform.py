"""Small OS integrations. Each degrades to a no-op when unsupported."""

from __future__ import annotations

import os
import shutil
import sys
from contextlib import contextmanager
from typing import Iterator

from PySide6.QtCore import QProcess, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QWindow


def style_title_bar(window: QWindow, background: str) -> None:
    """Windows 11: dark caption that matches the app background (DWM attributes)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = wintypes.HWND(int(window.winId()))
        dwm = ctypes.windll.dwmapi

        def set_attr(attr: int, value: int) -> None:
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        set_attr(20, 1)  # DWMWA_USE_IMMERSIVE_DARK_MODE
        c = QColor(background)
        set_attr(
            35, c.red() | (c.green() << 8) | (c.blue() << 16)
        )  # DWMWA_CAPTION_COLOR (COLORREF)
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


@contextmanager
def exact_waits() -> Iterator[None]:
    """Windows rounds every short wait up to its clock's tick, 16 ms, unless a program asks for
    better: so did the UI thread's wait for Python, each time QML asked for a value while titan
    computed. Asked for only while it does, as it takes power."""
    timer = None
    if sys.platform == "win32":
        import ctypes

        timer = ctypes.windll.winmm
        timer.timeBeginPeriod(1)  # Windows counts them, so several threads may ask
    try:
        yield
    finally:
        if timer is not None:
            timer.timeEndPeriod(1)


def open_file(path: str) -> bool:
    """Open *path* with the program the system has for its kind."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def open_in_terminal(program: str, args: list[str], cwd: str) -> bool:
    """Start an interactive console program (e.g. ``titan setup``) in a new terminal window."""
    if sys.platform == "win32":
        # QProcess.startDetached never opens a console window on Windows: the child
        # shares the parent's console, or gets a hidden one under pythonw. Ask for a
        # new console explicitly, and pause at the end so the result stays readable.
        import subprocess

        shell = os.environ.get("COMSPEC", "cmd.exe")
        line = subprocess.list2cmdline([program, *args])
        try:
            subprocess.Popen(
                f'"{shell}" /s /c "{line} & echo. & pause"',
                cwd=cwd,
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
        except OSError:
            return False
        return True

    terminals = [
        os.environ.get("TERMINAL", ""),
        "x-terminal-emulator",
        "gnome-terminal",
        "konsole",
        "xfce4-terminal",
        "kitty",
        "alacritty",
        "xterm",
    ]
    for term in filter(None, terminals):
        path = shutil.which(term)
        if not path:
            continue
        name = os.path.basename(path)
        sep = (
            ["--"]
            if name == "gnome-terminal"
            else ["-x"]
            if name == "xfce4-terminal"
            else ["-e"]
        )
        ok, _pid = QProcess.startDetached(path, sep + [program] + args, cwd)
        if ok:
            return True
    return False
