"""Where titan-desktop keeps its own files. Qt-free so tests can import it.

titan's config (titan.toml) is titan's business and is never stored here.

=========  ======================================  ================================
kind       Windows                                 Linux / macOS
=========  ======================================  ================================
cache      %LOCALAPPDATA%\\titan-desktop\\cache       $XDG_CACHE_HOME/titan-desktop
state      %LOCALAPPDATA%\\titan-desktop\\state       $XDG_STATE_HOME/titan-desktop
output     ~/Documents/titan-desktop/<game>        ~/Documents/titan-desktop/<game>
=========  ======================================  ================================

The cache lives under LOCALAPPDATA rather than %TEMP% because Windows Storage Sense
empties %TEMP% on its own schedule; the cache is still safe to delete at any time.
``TITAN_DESKTOP_HOME`` overrides all three roots (handy for tests and portable use).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "titan-desktop"


def _home_override() -> Path | None:
    value = os.environ.get("TITAN_DESKTOP_HOME")
    return (
        Path(value).expanduser().absolute() if value else None
    )  # titan runs in another folder


def cache_root() -> Path:
    if override := _home_override():
        return override / "cache"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / APP_NAME / "cache"
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / APP_NAME


def state_root() -> Path:
    """Desktop-only preferences (last game, window geometry)."""
    if override := _home_override():
        return override / "state"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / APP_NAME / "state"
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / APP_NAME


def output_root() -> Path:
    """Default working directory for titan commands launched from the desktop."""
    if override := _home_override():
        return override / "output"
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.home()) / APP_NAME


def output_dir(game_id: str) -> Path:
    """The folder a game's jobs run titan in (its current folder)."""
    return output_root() / game_id
