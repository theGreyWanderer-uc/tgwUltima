"""What a finished titan run means: its exit status and the files it wrote.

titan names each exit status (``titan.errors.EXIT_CODES``: ``"config"``,
``"invalid-data"``, ``"internal"``, ...) and, when ``TITAN_RESULTS_FILE`` is set,
writes the paths a run produced (``titan._results``). The meaning comes from
titan; only the wording and the suggested action are the desktop's.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def results_env() -> str:
    """The variable that tells titan where to write a run's results."""
    from titan._results import RESULTS_ENV

    return RESULTS_ENV


# category -> (severity, title, hint). Severity is the InfoBar's.
_WORDING: dict[str, tuple[str, str, str]] = {
    "ok": ("success", "Done", ""),
    "error": (
        "caution",
        "titan reported a problem",
        "See titan's output for what went wrong.",
    ),
    "usage": (
        "caution",
        "Check the arguments",
        "titan didn't accept the command line.",
    ),
    "invalid-data": (
        "caution",
        "Not valid input",
        "A file isn't the format this command reads.",
    ),
    "file-not-found": (
        "caution",
        "A file wasn't found",
        "Check the paths in the arguments.",
    ),
    "unsupported": (
        "caution",
        "Not supported",
        "titan can't do this with this input yet.",
    ),
    "internal": (
        "critical",
        "titan hit a bug",
        "The traceback in titan's output says where. Please report it.",
    ),
    "output-exists": (
        "caution",
        "Output already exists",
        "titan won't overwrite it. Remove it, or use the command's --force.",
    ),
    "io": (
        "caution",
        "Couldn't read or write a file",
        "Check the file is closed elsewhere and the folder is writable.",
    ),
    "config": (
        "caution",
        "Fix your setup",
        "titan's config doesn't point at what this needs. Re-run titan setup.",
    ),
    "cancelled": ("info", "Cancelled", ""),
    "start-failed": (
        "critical",
        "titan didn't start",
        "The Python interpreter couldn't be run.",
    ),
}


@dataclass(frozen=True)
class Outcome:
    code: int
    category: str  # titan's EXIT_CODES name, or "cancelled" / "start-failed" / "error"
    severity: str
    title: str
    hint: str
    outputs: list[str] = field(default_factory=list)  # paths titan says the run wrote

    def to_qml(self) -> dict:
        return asdict(self)


def exit_category(code: int) -> str:
    """titan's name for an exit status; ``"error"`` for one titan doesn't name."""
    from titan.errors import EXIT_CODES

    names = {status: name for name, status in EXIT_CODES.items()}
    return names.get(code, "error")


def read_results(path: Path) -> list[str]:
    """The outputs titan wrote to *path*; ``[]`` when it wrote none (or no file)."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    outputs = document.get("outputs") if isinstance(document, dict) else None
    return [str(p) for p in outputs] if isinstance(outputs, list) else []


def outcome(
    code: int, outputs: list[str] | None = None, *, category: str | None = None
) -> Outcome:
    """The outcome of a run that exited with *code*; *category* overrides titan's name
    (``"cancelled"`` when the user stopped it, ``"start-failed"``)."""
    name = category or exit_category(code)
    severity, title, hint = _WORDING.get(name, _WORDING["error"])
    if name == "error" and code not in (0, 1):
        title = f"titan exited with code {code}"
    return Outcome(code, name, severity, title, hint, list(outputs or []))
