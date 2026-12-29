"""Write setup configuration while retaining existing settings and a backup."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional

import tomli_w

from titan._config import migrate_legacy_u8

if TYPE_CHECKING:
    from titan._meta import Installation

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]


def section_lines(config: dict[str, Any]) -> list[str]:
    """Render ``{section: {...}}`` (see :func:`titan._meta.install_config`) as
    TOML lines, preceded by a blank line, for setup to append."""
    return ["", *tomli_w.dumps(config).splitlines()]


def _merge_missing_config(existing: dict[str, Any], generated: dict[str, Any]) -> None:
    """Add missing setup entries without replacing custom settings."""
    for key, value in generated.items():
        if key not in existing:
            existing[key] = value
        elif isinstance(existing[key], dict) and isinstance(value, dict):
            _merge_missing_config(existing[key], value)


def _apply_updates(existing: dict[str, Any], updates: dict[str, Any]) -> None:
    """Apply only the corrections explicitly included in setup's confirmation."""
    for key, value in updates.items():
        if isinstance(value, dict):
            _apply_updates(existing.setdefault(key, {}), value)
        else:
            existing[key] = value


def same_folder(one: object, other: object) -> bool:
    """Whether two paths name one folder, as far as their spelling says."""
    first, second = (
        os.path.normcase(os.path.abspath(Path(str(path)).expanduser()))
        for path in (one, other)
    )
    return first == second


def base_correction(
    install: Installation, config: dict
) -> tuple[dict[str, Any], list[str]]:
    """What changes in its game's section to make *install* the configured one, and
    lines describing it; ``({}, [])`` when it already is.

    A game with more to change than ``[<section>.game] base`` has its own
    ``base_correction(install, config)`` in its install module.
    """
    from titan._meta import _install_provider

    provider, _ = _install_provider(install.game_id)
    hook = getattr(provider, "base_correction", None)
    return (hook or plain_base_correction)(install, config)


def plain_base_correction(
    install: Installation, config: dict, **settings: str
) -> tuple[dict[str, Any], list[str]]:
    """:func:`base_correction` for a game whose install is one folder; *settings* are
    the other ``[<section>.game]`` keys that go with it."""
    from titan._meta import get_game

    section = get_game(install.game_id).config_section  # type: ignore[union-attr]
    previous = config.get(section, {}).get("game", {}).get("base")
    if previous and same_folder(previous, install.root):
        return {}, []
    messages = (
        [f"  Proposed {section} base correction: {previous} -> {install.root}"]
        if previous
        else []
    )
    return {"game": {"base": install.root.as_posix(), **settings}}, messages


def _own_paths(generated: dict, current: dict, update: dict, old: Path) -> None:
    """Add to *update* the *generated* path of every setting in *current* that points
    into the *old* base: the game's files come from the new install, not the old one,
    also where :func:`base_correction` would keep reading the old ones."""
    from titan._config import resolve_config_path

    for key, value in generated.items():
        have = current.get(key)
        if isinstance(value, dict) and isinstance(have, dict):
            nested = update.get(key, {})
            _own_paths(value, have, nested, old)
            if nested:
                update[key] = nested
        elif isinstance(value, str) and isinstance(have, str):
            path = resolve_config_path(have, old)
            if path is not None and path.is_relative_to(old):
                update[key] = value


def configure_install(install: Installation, path: Path) -> Optional[Path]:
    """See :func:`titan._meta.configure_install`."""
    from titan._config import read_config
    from titan._meta import get_game, install_config
    from titan.errors import InvalidDataError

    if not install.valid:
        problems = ", ".join(f"{k} {v}" for k, v in install.problems.items())
        raise InvalidDataError(f"{install.root} has no complete game: {problems}")
    section = get_game(install.game_id).config_section  # type: ignore[union-attr]
    generated = install_config(install)
    config = read_config(path) if path.is_file() else {}
    current = config.get(section, {})
    update, _ = base_correction(install, config)
    previous = current.get("game", {}).get("base")
    if update and previous:
        for table in ("paths", "mods"):
            nested = update.get(table, {})
            old = Path(previous).expanduser()
            _own_paths(
                generated[section].get(table, {}), current.get(table, {}), nested, old
            )
            if nested:
                update[table] = nested
    updates = {section: update} if update else {}
    follow_moved_bases(path, updates)
    backup = write_setup_config(
        path,
        "\n".join(["# titan.toml — created by titan", *section_lines(generated)])
        + "\n",
        updates=updates,
    )
    if install.game_id == "u8":  # as titan setup does: what U8's maps read, extracted
        from titan.u8.install import prepare_working_dirs

        try:
            prepare_working_dirs(read_config(path))
        except (OSError, ValueError):
            pass  # map commands extract it on first use
    return backup


def follow_moved_bases(path: Path, updates: dict[str, Any]) -> list[str]:
    """Add to *updates* the paths that moved along with a corrected base.

    Only absolute paths inside the old base folder that aren't there any more but are
    in the new one (setup records some paths so, e.g. a mod's archive).
    Returns the messages describing them.
    """
    if not updates or not path.is_file():
        return []
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    migrate_legacy_u8(config)
    messages: list[str] = []

    def follow(settings: dict, update: dict, old: Path, new: Path) -> None:
        for key, value in settings.items():
            if isinstance(value, dict):
                nested = update.get(key, {})
                follow(value, nested, old, new)
                if nested:
                    update[key] = nested
            elif isinstance(value, str) and key not in update:
                configured = Path(value).expanduser()
                if configured.is_absolute() and configured.is_relative_to(old):
                    moved = new / configured.relative_to(old)
                    if moved.exists() and not configured.exists():
                        update[key] = moved.as_posix()
                        messages.append(f"    Move {key}: {value} -> {update[key]}")

    for section, update in updates.items():
        new = update.get("game", {}).get("base")
        settings = config.get(section, {})
        old = settings.get("game", {}).get("base")
        if new and old:
            follow(settings, update, Path(old).expanduser(), Path(new))
    return messages


def write_setup_config(
    path: Path,
    generated_text: str,
    *,
    updates: Optional[dict[str, Any]] = None,
    cleanup: Optional[Callable[[dict[str, Any]], object]] = None,
) -> Optional[Path]:
    """Add missing config values; back up the original before rewriting TOML.

    *cleanup* runs on the merged existing config, to drop values only an
    older setup wrote (never ones a user set on purpose).
    """
    generated = tomllib.loads(generated_text)
    backup = None
    if path.exists():
        original = path.read_bytes()
        existing = tomllib.loads(original.decode("utf-8"))
        # titan's original U8-only [game]/[paths] move under [u8] (the .bak
        # keeps the old file). They are the user's U8 settings: detected U8
        # defaults are not added to them (an empty language, say, would move
        # STATIC from <base>/ENGLISH/STATIC to <base>).
        had_u8 = "u8" in existing
        if migrate_legacy_u8(existing) and not had_u8:
            generated.pop("u8", None)
        _merge_missing_config(existing, generated)
        _apply_updates(existing, updates or {})
        if cleanup is not None:
            cleanup(existing)
        text = tomli_w.dumps(existing)
        backup = path.with_name(path.name + ".bak")
        suffix = 1
        while backup.exists():
            backup = path.with_name(f"{path.name}.bak.{suffix}")
            suffix += 1
        backup.write_bytes(original)
    else:
        text = generated_text
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return backup
