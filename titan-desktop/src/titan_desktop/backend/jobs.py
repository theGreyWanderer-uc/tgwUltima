"""Run titan CLI commands as child processes and stream their output to QML.

The child uses the same interpreter as the desktop, so it runs the same titan
build (the editable dev build in ``titanDev``). Each run gets its own results
file (``TITAN_RESULTS_FILE``), so when it ends the runner knows which files it
wrote and what its exit status means (``adapter/outcome.py``).
"""

from __future__ import annotations

import shlex
import sys
import uuid
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QObject,
    QProcess,
    QProcessEnvironment,
    Signal,
    Slot,
)

from titan_desktop import paths
from titan_desktop.adapter import outcome as oc

_LOG_LIMIT = 2_000_000  # characters kept in the console


def python_executable() -> str:
    """The console interpreter: under ``pythonw.exe`` child output would be lost."""
    exe = Path(sys.executable)
    if exe.stem.lower() == "pythonw":
        console = exe.with_name("python" + exe.suffix)
        if console.exists():
            return str(console)
    return str(exe)


def split_args(text: str) -> list[str]:
    """Split a user-typed argument string. Keeps Windows backslashes intact."""
    if sys.platform != "win32":
        return shlex.split(text)
    parts = shlex.split(text, posix=False)
    return [
        p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts
    ]


class JobRunner(QObject):
    runningChanged = Signal()
    logChanged = Signal()
    output = Signal(str)  # incremental chunks, for an efficient console append
    finished = Signal(int)
    outcomeChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._log = ""
        self._command_line = ""
        self._exit_code = 0
        self._results_file: Path | None = None
        self._cancelled = False
        self._outcome: dict = {}

    # -- QML API ---------------------------------------------------------
    @Property(bool, notify=runningChanged)
    def running(self) -> bool:
        return self._proc is not None

    @Property(str, notify=logChanged)
    def log(self) -> str:
        return self._log

    @Property(str, notify=runningChanged)
    def commandLine(self) -> str:
        return self._command_line

    @Property(int, notify=runningChanged)
    def exitCode(self) -> int:
        return self._exit_code

    @Property("QVariantMap", notify=outcomeChanged)
    def outcome(self) -> dict:
        """The last finished run: ``code``, ``category`` (titan's exit-status name),
        ``severity``, ``title``, ``hint`` and ``outputs`` (paths it wrote); {} = none yet."""
        return self._outcome

    @Slot()
    def cancel(self) -> None:
        if self._proc is not None:
            self._cancelled = True
            self._proc.kill()

    @Slot()
    def clear(self) -> None:
        self._log = ""
        self.logChanged.emit()
        self._set_outcome({})

    # -- Python API ------------------------------------------------------
    def start(
        self, titan_args: list[str], cwd: Path, config: str | None = None
    ) -> bool:
        if self._proc is not None:
            return False
        cwd.mkdir(parents=True, exist_ok=True)
        args = ["-m", "titan"] + (["--config", config] if config else []) + titan_args

        proc = QProcess(self)
        proc.setProgram(python_executable())
        proc.setArguments(args)
        proc.setWorkingDirectory(str(cwd))
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        runs = paths.cache_root() / "runs"
        runs.mkdir(parents=True, exist_ok=True)
        self._results_file = runs / f"{uuid.uuid4().hex}.json"
        for key, value in {
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
            "NO_COLOR": "1",
            "TERM": "dumb",
            "COLUMNS": "120",
            oc.results_env(): str(self._results_file),
        }.items():
            env.insert(key, value)
        proc.setProcessEnvironment(env)
        proc.readyReadStandardOutput.connect(self._read)
        proc.finished.connect(self._done)
        proc.errorOccurred.connect(self._error)

        self._proc = proc
        self._exit_code = 0
        self._cancelled = False
        self._set_outcome({})
        self._command_line = "titan " + " ".join(shlex.quote(a) for a in titan_args)
        self._append(f"> {self._command_line}\n  in {cwd}\n\n")
        self.runningChanged.emit()
        proc.start()
        # Close stdin: titan prompts (questionary) then fail fast instead of hanging.
        proc.closeWriteChannel()
        return True

    def _append(self, text: str) -> None:
        self._log = (self._log + text)[-_LOG_LIMIT:]
        self.output.emit(text)
        self.logChanged.emit()

    def _read(self) -> None:
        if self._proc is not None:
            self._append(
                bytes(self._proc.readAllStandardOutput()).decode("utf-8", "replace")
            )

    def _set_outcome(self, value: dict) -> None:
        self._outcome = value
        self.outcomeChanged.emit()

    def _take_outputs(self) -> list[str]:
        """What titan wrote to this run's results file; the file is removed."""
        file, self._results_file = self._results_file, None
        if file is None:
            return []
        outputs = oc.read_results(file)
        file.unlink(missing_ok=True)
        return outputs

    def _done(self, code: int, _status) -> None:
        self._read()
        self._exit_code = code
        self._append(f"\n[exit {code}]\n")
        self._proc = None
        category = "cancelled" if self._cancelled else None
        self._set_outcome(
            oc.outcome(code, self._take_outputs(), category=category).to_qml()
        )
        self.runningChanged.emit()
        self.finished.emit(code)

    def _error(self, err) -> None:
        if err == QProcess.ProcessError.FailedToStart and self._proc is not None:
            self._append(f"\nCould not start {python_executable()}\n")
            self._proc = None
            self._exit_code = -1
            self._take_outputs()
            self._set_outcome(oc.outcome(-1, category="start-failed").to_qml())
            self.runningChanged.emit()
            self.finished.emit(-1)
