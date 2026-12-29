"""Jobs: a real titan run reports what it wrote and what its exit status means."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault(
        "QT_QPA_FONTDIR",
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"),
    )

import titan_desktop  # noqa: E402,F401  (Windows ICU fix runs before PySide6 loads)
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from titan_desktop import paths  # noqa: E402
from titan_desktop.adapter import outcome as oc  # noqa: E402
from titan_desktop.backend.jobs import JobRunner  # noqa: E402


def _run(job: JobRunner, args: list[str], cwd: Path, config: Path) -> dict:
    loop = QEventLoop()
    job.finished.connect(lambda _code: loop.quit())
    QTimer.singleShot(60000, loop.quit)
    assert job.start(args, cwd, str(config))
    loop.exec()
    assert not job.running, job.log
    return job.outcome


def test_runs_report_outputs_and_exit_meaning(tmp_path, monkeypatch):
    from titan.flex import FlexArchive

    monkeypatch.setenv("TITAN_DESKTOP_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TITAN_DATA", str(tmp_path / "data"))
    QGuiApplication.instance() or QGuiApplication(
        []
    )  # one app for the suite; test_ui needs a GUI one
    config = tmp_path / "titan.toml"
    config.write_text("", encoding="utf-8")
    archive = FlexArchive()
    archive.records = [b"one", b"two"]
    source = tmp_path / "TEST.FLX"
    archive.save(str(source))
    job = JobRunner()

    out = tmp_path / "out"
    done = _run(job, ["flex-extract", str(source), "-o", str(out)], tmp_path, config)
    assert (done["category"], done["severity"], done["code"]) == ("ok", "success", 0), (
        job.log
    )
    written = {Path(p) for p in done["outputs"]}
    assert out in written and any(p.parent == out for p in written)
    assert not list((paths.cache_root() / "runs").iterdir())  # results file cleaned up

    # titan's config error (no U6 install configured) is "fix your setup".
    failed = _run(job, ["u6", "actor-list"], tmp_path, config)
    assert failed["category"] == "config" and failed["code"] == 78, job.log
    assert failed["title"] == "Fix your setup" and failed["outputs"] == []


def test_exit_status_names_come_from_titan():
    from titan.errors import EXIT_CODES

    for name, status in EXIT_CODES.items():
        assert oc.exit_category(status) == name
        assert oc.outcome(status).title  # every titan status has wording
    assert oc.outcome(EXIT_CODES["internal"]).severity == "critical"
    unknown = oc.outcome(42)
    assert unknown.category == "error" and unknown.title == "titan exited with code 42"
    assert oc.outcome(-9, category="cancelled").title == "Cancelled"


def test_read_results_tolerates_missing_or_bad_files(tmp_path):
    assert oc.read_results(tmp_path / "none.json") == []
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert oc.read_results(bad) == []
    good = tmp_path / "good.json"
    good.write_text(
        '{"outputs": ["C:/a", "C:/a/b.png"], "exit_code": 0}', encoding="utf-8"
    )
    assert oc.read_results(good) == ["C:/a", "C:/a/b.png"]
