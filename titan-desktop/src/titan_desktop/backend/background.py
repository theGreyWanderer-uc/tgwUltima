"""Run a function on Qt's thread pool and get the result back on the UI thread."""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from titan_desktop.platform import exact_waits


class _Relay(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any], relay: _Relay) -> None:
        super().__init__()
        self._fn, self._relay = fn, relay

    def run(self) -> None:
        try:
            with exact_waits():
                result = self._fn()
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            self._report(self._relay.failed, f"{exc}\n\n{traceback.format_exc()}")
        else:
            self._report(self._relay.done, result)

    @staticmethod
    def _report(signal, value) -> None:
        try:
            signal.emit(value)
        except RuntimeError:  # the app quit before the task finished: nobody to tell
            pass


_live: set[_Relay] = set()  # keep relays alive until their task reports back


def run_in_background(
    fn: Callable[[], Any],
    on_done: Callable[[Any], None],
    on_error: Callable[[str], None] | None = None,
) -> None:
    relay = _Relay()  # created on the UI thread, so its slots run there
    _live.add(relay)

    def finish(cb, value):
        _live.discard(relay)
        if cb:
            cb(value)

    relay.done.connect(lambda r: finish(on_done, r))
    relay.failed.connect(lambda e: finish(on_error, e))
    QThreadPool.globalInstance().start(_Task(fn, relay))
