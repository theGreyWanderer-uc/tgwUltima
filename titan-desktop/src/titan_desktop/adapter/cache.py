"""Two cache tiers for decoded titan assets.

* :class:`MemoryLru` -- hot objects (decoded frames, palettes) for the live session.
* :class:`DiskCache` -- rendered artefacts (PNGs, JSON) that survive restarts.

Disk entries are namespaced by titan version *and* titan location, so the release
build and an editable dev build (``titanDev``) never share
decoded output, even when both report the same version string.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Callable, Generic, Hashable, TypeVar

V = TypeVar("V")


class MemoryLru(Generic[V]):
    """The items used last, up to *max_items*; with *weigh* (bytes, say) also up to
    *max_weight* together. The newest one always stays."""

    def __init__(
        self,
        max_items: int = 512,
        *,
        max_weight: int = 0,
        weigh: Callable[[V], int] | None = None,
    ) -> None:
        self._max = max_items
        self._max_weight = max_weight
        self._weigh = weigh or (lambda _value: 0)
        self._weight = 0
        self._items: OrderedDict[Hashable, V] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> V | None:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            return self._items.get(key)

    def get_or_create(self, key: Hashable, factory: Callable[[], V]) -> V:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        value = factory()  # outside the lock: decoding can be slow
        with self._lock:
            old = self._items.pop(key, None)  # another thread's, made meanwhile
            self._weight += self._weigh(value) - (
                self._weigh(old) if old is not None else 0
            )
            self._items[key] = value
            while len(self._items) > 1 and (
                len(self._items) > self._max or self._weight > self._max_weight
            ):
                self._weight -= self._weigh(self._items.popitem(last=False)[1])
        return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._weight = 0

    def __len__(self) -> int:
        return len(self._items)


def build_namespace(titan_version: str, titan_location: str) -> str:
    digest = hashlib.sha1(titan_location.encode("utf-8")).hexdigest()[:8]
    return f"titan-{titan_version or 'unknown'}-{digest}"


class DiskCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path_for(self, key: str, suffix: str = "") -> Path:
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return self.root / digest[:2] / f"{digest}{suffix}"

    def get_or_create(
        self, key: str, suffix: str, write: Callable[[Path], None]
    ) -> Path:
        """Return the cached file for *key*, calling ``write(tmp_path)`` on a miss."""
        target = self.path_for(key, suffix)
        if target.exists():
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".part")
        write(tmp)
        tmp.replace(target)  # atomic on both Windows and POSIX
        return target
