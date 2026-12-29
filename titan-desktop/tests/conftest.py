"""Suite-wide test setup."""

import gc
import os
import time
from pathlib import Path

import pytest

from titan_desktop.adapter import player

# No test may reach PyPI: titan's update check (titan._version.latest_release) honours this.
os.environ["TITAN_NO_UPDATE_CHECK"] = "1"


class Machine:
    """What titan finds on the computer by itself. Nothing, until a test adds something."""

    def __init__(self, user_config: Path) -> None:
        self.user_config = user_config  # titan's own
        self.steam: dict[
            str, list[Path]
        ] = {}  # titan id -> folders Steam records for it
        self.usual: dict[str, list[Path]] = {}  # titan id -> usual folders that exist
        self.exult: dict[
            str, Path
        ] = {}  # "BG"/"SI" -> the folder Exult's settings name

    @staticmethod
    def make(game_id: str, root: Path) -> Path:
        """Files at *root* that titan takes for a complete *game_id*."""
        if game_id in ("u7bg", "u7si"):
            from titan.u7.flex import U7FlexArchive

            (root / "STATIC").mkdir(parents=True)
            for name, record in (
                ("SHAPES.VGA", bytes(64)),
                ("PALETTES.FLX", bytes(768)),
                ("TEXT.FLX", b"a shape\0"),
            ):
                archive = U7FlexArchive()
                archive.records = [record]
                archive.save(str(root / "STATIC" / name))
            return root
        from titan.md.install import MD_RESOURCE_NAMES
        from titan.u6.install import U6_RESOURCE_NAMES

        for key, name in {"md": MD_RESOURCE_NAMES, "u6": U6_RESOURCE_NAMES}[
            game_id
        ].items():
            if key != "savegame":
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).touch()
        return root


class SilentEngine:
    """Stands in for the system's players (``adapter.player.Engine``): a clock without a sound."""

    made: list[
        "SilentEngine"
    ] = []  # those that opened a file in this test, the latest last

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.path = Path()
        self.length = 60.0
        self._at, self._since = 0.0, None

    def open(self, path, volume):
        SilentEngine.made.append(self)
        self.path, self.data = path, path.read_bytes()
        self.calls.append(("open", path.name, round(volume, 2)))

    def play(self, start=None):
        self._at, self._since = self._at if start is None else start, time.monotonic()
        self.calls.append(("play", start))

    def pause(self):
        self._at, self._since = self.position(), None
        self.calls.append(("pause",))

    def seek(self, seconds):
        self._at = seconds
        self.calls.append(("seek", seconds))

    def playing(self):
        return self._since is not None and self.position() < self.length

    def position(self):
        return self._at + (
            time.monotonic() - self._since if self._since is not None else 0
        )

    def set_volume(self, volume):
        self.calls.append(("volume", round(volume, 2)))

    def close(self):
        self.calls.append(("close",))


@pytest.fixture(autouse=True)
def tidy_up():
    """The window a test leaves behind goes now, on the thread that made it. Python may collect
    it later on whatever thread is busy, such as the one titan reads a set on, and Qt crashes
    when an object with a running timer is deleted from another thread. (The app deletes a
    closed game's objects itself: ``AppController._close_workspace``.)"""
    yield
    gc.collect()


@pytest.fixture(autouse=True)
def silence(monkeypatch) -> list[SilentEngine]:
    """No test plays a sound: the engines used in it, instead of the system's."""
    monkeypatch.setattr(SilentEngine, "made", [])
    monkeypatch.setattr(player, "engine_for", lambda extension: SilentEngine())
    return SilentEngine.made


@pytest.fixture(autouse=True)
def machine(tmp_path_factory, monkeypatch) -> Machine:
    """Keeps every test away from this computer: its games, titan's real config (a test that
    saves one must never write there) and the desktop's own settings."""
    from titan import _config, _meta, _stores
    from titan.u7 import flavors as u7_flavors
    from titan.u7 import install as u7_install

    root = tmp_path_factory.mktemp("machine")
    monkeypatch.setenv("APPDATA", str(root / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(root / "local"))
    monkeypatch.setenv("TITAN_DESKTOP_HOME", str(root / "desktop"))
    # Linux and macOS keep the same things under the home folder.
    (root / "home").mkdir()
    monkeypatch.setenv("HOME", str(root / "home"))
    for name in ("CONFIG", "DATA", "CACHE", "STATE"):
        monkeypatch.delenv(f"XDG_{name}_HOME", raising=False)
    here = Machine(_config.user_config_path())
    assert root in here.user_config.parents

    def records(game_id, config=None):
        return [
            _meta.InstallSource("steam", "1", game_id, folder, "steam-manifest")
            for folder in here.steam.get(game_id, [])
        ]

    def candidates(game_id, config=None):
        section = (config or {}).get(_meta.get_game(game_id).config_section, {})
        base = section.get("game", {}).get("base")
        return list(
            dict.fromkeys(
                [
                    *([Path(base)] if base else []),
                    *here.steam.get(game_id, []),
                    *here.usual.get(game_id, []),
                ]
            )
        )

    def exult(letter):
        base = here.exult.get(letter)
        return {"base": base, "static": base / "STATIC"} if base else {}

    monkeypatch.setattr(_stores, "matching", records)
    monkeypatch.setattr(_meta, "install_candidates", candidates)
    monkeypatch.setattr(u7_install, "exult_game_paths", exult)
    monkeypatch.setattr(u7_flavors, "exult_game_paths", exult)
    return here
