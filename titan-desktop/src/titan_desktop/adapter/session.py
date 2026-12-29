"""A live session for one game: open archives and decoded assets stay warm.

Browsing (previews, lists, inspectors) goes through the session in-process using
titan's library API. Long-running jobs (exports, renders) run titan's CLI in a
subprocess instead -- see ``backend/jobs.py`` -- so a crash or an interactive
prompt in titan can never take the UI down.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Callable, Hashable

from titan_desktop.adapter import titan_bridge
from titan_desktop.adapter.cache import DiskCache, MemoryLru, build_namespace
from titan_desktop.catalog import Game


class GameSession:
    def __init__(self, game: Game, cache_root: Path) -> None:
        self.game = game
        namespace = build_namespace(
            titan_bridge.titan_version(), titan_bridge.titan_location()
        )
        self.disk = DiskCache(cache_root / namespace / game.id)
        self.memory: MemoryLru[Any] = MemoryLru()
        self._archives: dict[tuple[str, int, int], Any] = {}
        self._lock = threading.Lock()

    def flex(self, path: str | os.PathLike[str]) -> Any:
        """A titan ``FlexArchive``, opened once and reused until the file changes."""
        p = Path(path).resolve()
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
        with self._lock:
            archive = self._archives.get(key)
            if archive is None:
                from titan.flex import FlexArchive

                archive = FlexArchive.from_file(str(p))
                # Drop stale handles for the same file.
                for old in [k for k in self._archives if k[0] == key[0]]:
                    del self._archives[old]
                self._archives[key] = archive
        return archive

    def cached(self, key: Hashable, factory: Callable[[], Any]) -> Any:
        return self.memory.get_or_create((self.game.id, key), factory)

    @property
    def open_archive_count(self) -> int:
        return len(self._archives)

    def close(self) -> None:
        with self._lock:
            self._archives.clear()
        self.memory.clear()
