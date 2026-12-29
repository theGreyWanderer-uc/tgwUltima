"""Check the built sdist and wheel before they are published.

Run it after ``python -m build``, from the titan-desktop folder.
"""

from __future__ import annotations

import argparse
import tarfile
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import NoReturn

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "titan_desktop"

# Files the tools leave in the source tree; they belong in no package.
LEFTOVER_FOLDERS = {"__pycache__"}
LEFTOVER_SUFFIXES = {".pyc", ".pyo", ".qmlc", ".jsc"}

SDIST_REQUIRED = {"LICENSE", "README.md", "CHANGELOG.md", "pyproject.toml"}
# Everything else at the top of an sdist is a local file that slipped in.
SDIST_ALLOWED = SDIST_REQUIRED | {"PKG-INFO", ".gitignore", "src", "tests"}


def fail(message: str, names: list[str] | None = None) -> NoReturn:
    raise SystemExit("\n".join([message, *(f"  {name}" for name in names or [])]))


def is_leftover(name: str) -> bool:
    path = PurePosixPath(name)
    return path.suffix in LEFTOVER_SUFFIXES or not LEFTOVER_FOLDERS.isdisjoint(
        path.parts
    )


def package_files() -> set[str]:
    """Every file of the package in the source tree, as ``titan_desktop/...``."""
    names = {
        path.relative_to(PACKAGE.parent).as_posix()
        for path in PACKAGE.rglob("*")
        if path.is_file()
    }
    return {name for name in names if not is_leftover(name)}


def verify_wheel(wheel: Path, expected: set[str]) -> None:
    print(f"Verifying wheel: {wheel.name}")
    with zipfile.ZipFile(wheel) as zf:
        names = zf.namelist()
        dupes = sorted(name for name, count in Counter(names).items() if count > 1)
        if dupes:
            fail("Duplicate wheel entries found:", dupes)
        print("  OK: no duplicate entries")

        info = [name for name in names if name.split("/")[0].endswith(".dist-info")]
        packed = set(names) - set(info)
        if missing := sorted(expected - packed):
            fail("Source files missing from the wheel:", missing)
        if extra := sorted(packed - expected):
            fail("Files in the wheel that aren't in the package:", extra)
        print(f"  OK: all {len(expected)} package files, and nothing else")

        if not any(name.endswith("/licenses/LICENSE") for name in info):
            fail("LICENSE missing from the wheel")
        entry_points = next((n for n in info if n.endswith("/entry_points.txt")), None)
        if entry_points is None or "titan-desktop = " not in zf.read(
            entry_points
        ).decode("utf-8"):
            fail("The titan-desktop launcher is missing from the wheel")
        print("  OK: license and launcher present")


def verify_sdist(sdist: Path, expected: set[str]) -> None:
    print(f"Verifying sdist: {sdist.name}")
    with tarfile.open(sdist, "r:gz") as tf:
        members = [member.name for member in tf.getmembers() if member.isfile()]
    # Every name starts with the "titan_desktop-<version>/" folder.
    names = {name.split("/", 1)[1] for name in members}

    needed = SDIST_REQUIRED | {f"src/{name}" for name in expected}
    if missing := sorted(needed - names):
        fail("Files missing from the sdist:", missing)
    print("  OK: the package and its documents present")

    leaks = sorted(
        name
        for name in names
        if name.split("/")[0] not in SDIST_ALLOWED or is_leftover(name)
    )
    if leaks:
        fail("Local files leaked into the sdist:", leaks)
    print("  OK: no local files")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dist-dir",
        default="dist",
        type=Path,
        help="Folder with the built .whl and .tar.gz files.",
    )
    dist = parser.parse_args().dist_dir

    wheels, sdists = sorted(dist.glob("*.whl")), sorted(dist.glob("*.tar.gz"))
    if not wheels:
        fail(f"No wheel found in {dist}")
    if not sdists:
        fail(f"No sdist found in {dist}")

    expected = package_files()
    for wheel in wheels:
        verify_wheel(wheel, expected)
    for sdist in sdists:
        verify_sdist(sdist, expected)
    print("Package verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
