"""Adapter tests: run in titanDev, against the editable dev titan."""

from __future__ import annotations

from pathlib import Path

import pytest

from titan_desktop import catalog
from titan_desktop.adapter import commands as cmds
from titan_desktop.adapter import screens
from titan_desktop.adapter import titan_bridge as tb
from titan_desktop.adapter import titan_meta
from titan_desktop.adapter.cache import DiskCache, MemoryLru, build_namespace


SUPPORTED = [g for g in catalog.GAMES if g.cli_group is not None]


def test_catalog_ids_unique_and_groups_exist():
    ids = [g.id for g in catalog.GAMES]
    assert len(ids) == len(set(ids))
    assert [g.year for g in catalog.GAMES] == sorted(g.year for g in catalog.GAMES)
    tree = cmds.load_tree()
    for game in SUPPORTED:
        assert game.cli_group in tree, f"titan has no '{game.cli_group}' group"
        for group in game.shared_groups:
            assert group in tree


def test_catalog_facts_come_from_titan():
    facts = titan_meta.game_facts()
    assert facts, "titan._meta lists no games"
    assert catalog.GAMES == catalog.build_games(facts)
    cards = {g.id for g in catalog.GAMES}
    assert {f.family or f.game for f in facts} <= cards, (
        "titan supports a game with no card"
    )


def test_a_family_shares_one_card():
    u7 = catalog.get("u7")
    assert u7.titan_ids == ("u7bg", "u7si") and u7.game_option is None
    assert u7.part_title("u7si") == "Serpent Isle"
    assert catalog.get("u7bg") is u7 and catalog.get("u7si") is u7  # older settings


def test_every_game_in_a_family_is_named():
    """A game titan puts on another game's card is labelled as itself, not as the card."""
    from titan import _meta

    for meta in _meta.GAMES:
        if meta.family:
            card = catalog.get(meta.family)
            assert meta.id in dict(card.parts), f"{card.title} doesn't name {meta.id}"
    u5 = catalog.get("u5")
    assert u5.part_title("u5laz") == "Lazarus" and u5.blurb


def test_card_without_titan_facts_is_unsupported():
    games = {g.id: g for g in catalog.build_games(())}
    assert all(
        g.cli_group is None and g.blurb == catalog._UNSUPPORTED for g in games.values()
    )
    u8 = {g.id: g for g in catalog.build_games(titan_meta.game_facts())}["u8"]
    assert (u8.cli_group, u8.config_section, u8.platform) == ("u8", "u8", "dos")


def test_platform_versions_share_one_card():
    u3 = catalog.get("u3")
    assert u3.platforms == ("dos", "nes") and u3.titan_ids == ("u3", "u3nes")
    assert u3.cli_group == "u3" and u3.config_section == "u3"
    # both are reached from it: the DOS game's maps and the NES map's conversion
    assert {"map-render", "map-create"} <= {c.name for c in cmds.commands_for(u3)}
    # a workspace is on one of them, and has that one's
    dos, nes = u3.for_part("u3"), u3.for_part("u3nes")
    assert [c.name for c in cmds.commands_for(nes)] == ["map-create"]
    assert {c.name for c in cmds.commands_for(dos)} == {
        c.name for c in cmds.commands_for(u3)
    } - {"map-create"}
    assert (
        dos.config_section == "u3" and nes.config_section is None
    )  # it needs no install
    assert u3.part_title("u3nes") == "NES version" and dict(u3.free)["u3nes"]
    # every game without an install says what there is to do with it
    assert all(text for game in catalog.GAMES for _titan_id, text in game.free)


def test_games_of_a_card_that_have_no_flavor(tmp_path, monkeypatch, machine):
    from titan import _meta
    from titan.errors import TitanError
    from titan_desktop.adapter import flavors as fl

    machine.steam["md"] = [machine.make("md", tmp_path / "steam" / "MD")]
    games = ("md", "u6", "u3nes")
    [found] = fl.list_flavors(games, {})
    assert found.game_id == "md"
    assert fl.list_unlisted(games, [found], {}) == [
        fl.Unlisted("u6", False),
        fl.Unlisted("u3nes", True),
    ]
    machine.usual["u6"] = [machine.make("u6", tmp_path / "U6")]
    assert fl.list_unlisted(games, [found], {})[0] == fl.Unlisted(
        "u6", False, str(tmp_path / "U6")
    )
    monkeypatch.setattr(
        _meta,
        "find_installs",
        lambda *a: (_ for _ in ()).throw(TitanError("unreadable")),
    )
    assert fl.list_unlisted(("u6",), [], {}) == [fl.Unlisted("u6", False)]


def test_a_remake_on_the_games_card_has_its_own_commands():
    u5 = catalog.get("u5")
    assert u5.titan_ids == ("u5", "u5laz") and u5.cli_group == "u5"
    assert u5.for_part("u5").cli_group == "u5" and u5.for_part("") == u5
    lazarus = u5.for_part("u5laz")
    assert (lazarus.id, lazarus.cli_group) == ("u5", "u5laz")
    assert {c.group for c in cmds.commands_for(lazarus)} == {"u5laz"}
    assert {c.group for c in cmds.commands_for(u5)} == {"u5"}
    assert catalog.get("u7").for_part("u7si").cli_group == "u7"


def test_renamed_card_ids_still_resolve():
    assert catalog.get("u3nes") is catalog.get("u3")


def test_unsupported_games_need_nothing_from_titan():
    for game in catalog.GAMES:
        if game.cli_group is None:
            assert (
                game.config_section is None
                and not game.shared_groups
                and not game.shared_root
            )


def test_every_game_gets_commands_with_params():
    subjects = {s.id for s in cmds.subjects("")}
    for game in SUPPORTED:
        commands = cmds.commands_for(game)
        assert commands, game.id
        for c in commands:
            assert (
                c.name and c.subject in subjects and c.action in dict(cmds.actions())
            ), (c.group, c.name)
            for p in c.params:
                assert p.kind in ("argument", "option")


def test_param_types_read_on_any_typer():
    """Typer >= 0.29 has no Parameter.type; the adapter must still find types."""
    se = next(
        c for c in cmds.commands_for(catalog.get("u7bg")) if c.name == "shape-export"
    )
    by_name = {p.name: p for p in se.params}
    assert by_name["file"].kind == "argument" and by_name["file"].required
    assert by_name["shape"].type_name in ("int", "integer")
    assert by_name["indexed"].is_flag


def test_u7_game_option_detected():
    u7 = cmds.commands_for(catalog.get("u7bg"))
    assert any(c.has_game_option for c in u7)


def test_subjects_and_actions_come_from_titan():
    from titan import _meta

    assert cmds.actions() == _meta.ACTIONS
    assert [s.id for s in cmds.subjects("u7")] == [s.id for s in _meta.SUBJECTS]
    sprites = {
        group: next(s for s in cmds.subjects(group) if s.id == "sprites")
        for group in ("u6", "u7")
    }
    assert (sprites["u7"].label, sprites["u7"].section, sprites["u7"].term) == (
        "Sprites",
        "Art",
        "shapes",
    )
    assert sprites["u6"].term == ""
    row = _command("u8", "shape-export").to_qml()
    assert (row["subject"], row["subjectLabel"], row["actionLabel"]) == (
        "sprites",
        "Sprites",
        "Export",
    )
    assert (
        _command("u9", "color-cube-csv").advanced
        and not _command("u9", "palette-export").advanced
    )


def test_status_from_titan_config(tmp_path: Path):
    base = tmp_path / "U6"
    base.mkdir()
    (base / "MAP").write_bytes(b"\0" * 10)
    toml = tmp_path / "titan.toml"
    toml.write_text(
        f'[u6.game]\nbase = "{base.as_posix()}"\n[u6.paths]\nmap = "MAP"\nobjlist = "SAVEGAME/OBJLIST"\n',
        encoding="utf-8",
    )
    cfg = tb.load_config(str(toml))
    assert cfg.path == toml
    st = tb.game_status(catalog.get("u6"), cfg)
    assert st.configured and st.needs_install and st.base == str(base)
    by_key = {p.key: p for p in st.paths}
    assert (by_key["map"].state, by_key["map"].exists) == ("ok", True)
    # A missing save is titan's "NOT FOUND", optional, and shown where titan looked.
    objlist = by_key["objlist"]
    assert (objlist.state, objlist.required, objlist.exists) == (
        "not-found",
        False,
        False,
    )
    assert Path(objlist.path) == base / "SAVEGAME" / "OBJLIST"
    assert st.to_qml()["missing"] == 0
    assert not tb.game_status(catalog.get("u9"), cfg).configured
    [nes] = [f for f in titan_meta.game_facts() if f.id == "u3nes"]
    alone = {g.id: g for g in catalog.build_games((nes,))}["u3"]
    assert not tb.game_status(
        alone, cfg
    ).needs_install  # its commands take the files themselves


def test_a_card_says_when_titan_finds_the_game_itself(tmp_path, monkeypatch, machine):
    from titan import _meta
    from titan.errors import TitanError

    asked = []
    known, find = _meta.known_installs, _meta.find_installs

    def asking(ask):
        def answer(game_id, config=None):
            asked.append(game_id)
            if game_id == "u8":
                raise TitanError("unreadable launcher record")
            return ask(game_id, config)

        return answer

    monkeypatch.setattr(_meta, "known_installs", asking(known))
    monkeypatch.setattr(_meta, "find_installs", asking(find))
    cfg = tb.TitanConfig(None, {"uo": {"game": {"base": str(tmp_path)}}})

    def card(game_id):
        status = tb.card_status(catalog.get(game_id), cfg)
        assert status.to_qml()["guess"] == status.guess
        return [
            name for name in ("configured", "found", "guess") if getattr(status, name)
        ]

    assert card("md") == card("u6") == card("u7") == []
    machine.steam["md"] = [machine.make("md", tmp_path / "steam" / "MD")]
    machine.usual["md"] = [machine.make("md", tmp_path / "MD")]
    machine.usual["u6"] = [machine.make("u6", tmp_path / "U6")]
    (tmp_path / "part of U7" / "STATIC").mkdir(parents=True)
    machine.usual["u7bg"] = [tmp_path / "part of U7"]
    assert card("md") == ["found"]
    assert card("u6") == ["guess"]  # only a usual folder: the user confirms it first
    assert card("u7") == []  # incomplete
    machine.exult["SI"] = machine.make("u7si", tmp_path / "ultima7si")
    assert card("u7") == [
        "found"
    ]  # either part will do, and titan.toml doesn't name it
    assert card("u8") == []  # no answer isn't "found", and doesn't fail the rest
    assert (
        card("uo") == ["configured"] and "uo" not in asked
    )  # titan.toml has it: no search
    assert card("u3") == []  # the DOS game; the NES version needs no install


def test_setup_lists_the_folders_titan_finds(tmp_path, machine):
    def parts(card, **data):
        return tb.setup_parts(catalog.get(card), tb.TitanConfig(None, data))

    steam = machine.make("md", tmp_path / "steam" / "MD")
    usual = machine.make("md", tmp_path / "MD")
    machine.steam["md"], machine.usual["md"] = [steam], [usual]
    both = [
        {"root": str(steam), "source": "Steam", "used": False},
        {"root": str(usual), "source": "", "used": False},
    ]
    (part,) = parts("md")
    assert (part["gameId"], part["title"], part["current"], part["options"]) == (
        "md",
        catalog.get("md").subtitle,
        "",
        both,
    )
    (part,) = parts("md", md={"game": {"base": str(usual)}})
    assert (part["current"], part["gone"], part["options"]) == (
        str(usual),
        "",
        both[:1],
    )
    (part,) = parts("md", md={"game": {"base": str(tmp_path / "gone")}})
    assert (part["current"], part["gone"], part["options"]) == (
        str(tmp_path / "gone"),
        "folder not found",
        both,
    )

    # Ultima VII: one entry per game. A folder only Exult names isn't in titan's config yet.
    bg = machine.make("u7bg", tmp_path / "ultima7bg")
    machine.exult["BG"], machine.usual["u7bg"] = bg, [bg]
    first, second = parts("u7")
    assert (first["title"], first["current"], first["options"]) == (
        "The Black Gate",
        "",
        [{"root": str(bg), "source": "", "used": True}],
    )
    assert (second["title"], second["current"], second["options"]) == (
        "Serpent Isle",
        "",
        [],
    )


def test_titan_saves_the_folder_chosen_for_a_game(tmp_path, machine):
    target = tmp_path / "new" / "titan.toml"  # neither exists yet
    game = machine.make("md", tmp_path / "MD")
    assert tb.use_install("md", str(game), target) == (True, str(game))
    cfg = tb.load_config(str(target))
    assert tb.card_status(catalog.get("md"), cfg).base == str(game)

    # What can't be used says why, and changes nothing.
    saved = target.read_bytes()
    (tmp_path / "empty").mkdir()
    (machine.make("u7bg", tmp_path / "partly") / "STATIC" / "SHAPES.VGA").unlink()
    for game_id, folder, why in (
        ("md", "empty", "titan doesn't find the game in"),
        ("md", "gone", "titan doesn't find the game in"),
        ("u7bg", "partly", "isn't complete: shapes ("),
    ):
        ok, text = tb.use_install(game_id, str(tmp_path / folder), target)
        assert not ok and why in text, text
    assert target.read_bytes() == saved
    target.write_text("[md.game\n", encoding="utf-8")
    ok, text = tb.use_install("md", str(game), target)
    assert (
        not ok
        and str(target) in text
        and target.read_text(encoding="utf-8") == "[md.game\n"
    )
    assert not machine.user_config.exists()


def test_a_problem_names_the_card_it_is_about(tmp_path):
    toml = tmp_path / "titan.toml"
    gone = (tmp_path / "gone").as_posix()
    toml.write_text(f'[u7si.game]\nbase = "{gone}"\n', encoding="utf-8")
    (issue,) = [i for i in tb.config_issues(str(toml)) if i.setup]
    assert issue.game_id == "u7si" and catalog.card_of(issue.game_id) is catalog.get(
        "u7"
    )
    assert catalog.card_of("u5laz") is catalog.get("u5") and catalog.card_of("") is None


def test_a_configured_game_that_is_gone(tmp_path: Path):
    toml = tmp_path / "titan.toml"
    si = tmp_path / "SERPENT"
    (si / "STATIC").mkdir(parents=True)
    (tmp_path / "other").mkdir()
    toml.write_text(
        "".join(
            f'[{section}.game]\nbase = "{(tmp_path / folder).as_posix()}"\n'
            for section, folder in (
                ("u6", "gone"),
                ("md", "other"),
                ("uo", "gone"),
                ("u7bg", "gone"),
                ("u7si", "SERPENT"),
            )
        )
        + '[u6.paths]\nmap = "MAP"\n[u7si.paths]\nstatic = "STATIC"\n',
        encoding="utf-8",
    )
    cfg = tb.load_config(str(toml))
    u6 = tb.card_status(catalog.get("u6"), cfg)
    assert (
        u6.configured
        and u6.gone == "folder not found"
        and u6.base == str(tmp_path / "gone")
    )
    assert [p.key for p in u6.paths] == [
        "map"
    ]  # titan's "root" isn't one of the game's files
    assert u6.to_qml()["gone"] == "folder not found"
    assert tb.card_status(catalog.get("md"), cfg).gone == "not the game's folder"
    assert tb.card_status(catalog.get("uo"), cfg).gone == "folder not found"
    # One part of a card is enough to work with (the report names the other).
    u7 = tb.game_status(catalog.get("u7"), cfg)
    assert u7.gone == "" and u7.base == str(si)
    issues = tb.config_issues(str(toml))
    assert {i.title for i in issues if i.setup} >= {
        "u6: game folder not found",
        "uo: game folder not found",
    }


def test_a_flavor_that_is_gone_says_so(tmp_path: Path):
    from titan_desktop.adapter import flavors as fl

    base = (tmp_path / "gone").as_posix()
    data = {"u6": {"game": {"base": base}, "paths": {"map": "MAP", "look": "LOOK.LZD"}}}
    row = next(
        f for f in fl.list_flavors(["u6"], data) if f.key == "configured"
    ).to_qml()
    assert (row["gone"], row["problems"]) == ("folder not found", 2)


@pytest.mark.parametrize(
    "text", ["u6 = 5", "[u6.game]\nbase = 5", "[u6.game", 'search = "D:/Games"']
)
def test_a_config_titan_cannot_use_is_named(tmp_path: Path, text: str):
    toml = tmp_path / "titan.toml"
    toml.write_text(text, encoding="utf-8")
    with pytest.raises(tb.ConfigUnreadable) as caught:
        tb.load_config(str(toml))
    assert caught.value.file == toml and str(toml) in str(caught.value)
    assert "rename it and run `titan setup`" in str(caught.value)


def test_a_flavor_is_found_again_in_a_newer_list():
    from titan_desktop.adapter import flavors as fl

    def flavor(key, root, kind="install", game_id="uo"):
        return fl.Flavor(game_id, key, key, kind, "", "", {}, (), True, False, root, "")

    steam, other = (
        flavor("steam:1", "C:/Games/UO"),
        flavor("folder:x", "C:/Games/Other"),
    )
    configured = flavor("configured", "C:/Games/UO")
    assert fl.same_flavor(steam, [other, steam]) is steam
    assert (
        fl.same_flavor(steam, [other, configured]) is configured
    )  # titan setup saved it
    assert (
        fl.same_flavor(configured, [other, steam]) is steam
    )  # and its entry was removed
    named = flavor("client:ea", "C:/Games/UO", "client")
    assert fl.same_flavor(steam, [named]) is named
    # titan.toml moved its install elsewhere: still "the configured one"
    assert (
        fl.same_flavor(configured, [steam, moved := flavor("configured", "D:/UO")])
        is moved
    )
    # not the same: another game there, two entries there, or another mod of the same install
    assert fl.same_flavor(steam, [flavor("x", "C:/Games/UO", game_id="u8")]) is None
    assert (
        fl.same_flavor(steam, [named, flavor("client:b", "C:/Games/UO", "client")])
        is None
    )
    assert (
        fl.same_flavor(
            flavor("mod:a", "C:/Games/UO", "mod"),
            [steam, flavor("mod:b", "C:/Games/UO", "mod")],
        )
        is None
    )
    assert fl.same_flavor(steam, []) is None


def test_status_follows_titans_own_game_rules(tmp_path: Path):
    # U7 (Exult fallbacks) and UO ([uo.game] install) decide in titan, not here.
    base = tmp_path / "U7"
    (base / "STATIC").mkdir(parents=True)
    toml = tmp_path / "titan.toml"
    toml.write_text(
        f'[u7bg.game]\nbase = "{base.as_posix()}"\n[u7bg.paths]\nstatic = "STATIC"\n'
        'gamedat = "GAMEDAT"\n[uo.game]\ninstall = "nope"\n',
        encoding="utf-8",
    )
    cfg = tb.load_config(str(toml))
    u7 = {p.key: p for p in tb.game_status(catalog.get("u7bg"), cfg).paths}
    assert u7["static"].state == "ok" and not u7["static"].detected
    assert (u7["gamedat"].kind, u7["gamedat"].state) == ("save", "not-found")
    uo = tb.game_status(catalog.get("uo"), cfg)
    assert not uo.configured and "nope" in uo.problem


def test_status_maps_titans_install_answer(monkeypatch):
    from titan import _meta

    install = _meta.Installation(
        "u8",
        Path("C:/U8"),
        resources={
            "fixed": Path("C:/U8/STATIC/FIXED.DAT"),
            "usecode": Path("C:/U8/U.FLX"),
            "shapes": Path("C:/data/shapes"),
            "palette": Path("C:/U8/P.PAL"),
        },
        problems={
            "shapes": "NOT EXTRACTED",
            "palette": "INVALID: 12 bytes",
            "glob": "NOT FOUND",
        },
        configured=frozenset({"fixed", "shapes", "palette", "glob"}),
    )
    monkeypatch.setattr(
        _meta, "configured_install", lambda game_id, config=None: install
    )
    cfg = tb.TitanConfig(None, {"u8": {"paths": {"glob": "STATIC/GLOB.FLX"}}})
    st = tb.game_status(catalog.get("u8"), cfg)
    by_key = {p.key: (p.state, p.exists, p.detected, p.required) for p in st.paths}
    assert by_key == {
        "fixed": ("ok", True, False, True),
        "usecode": ("ok", True, True, True),  # found by titan, not in titan.toml
        "shapes": ("not-extracted", False, False, False),
        "palette": ("invalid", False, False, True),
        "glob": ("not-found", False, False, True),
    }
    assert next(p for p in st.paths if p.key == "palette").detail == "INVALID: 12 bytes"
    assert Path(next(p for p in st.paths if p.key == "glob").path) == Path(
        "C:/U8/STATIC/GLOB.FLX"
    )
    assert (
        st.to_qml()["missing"] == 2
    )  # palette and glob; a working folder isn't counted


def test_status_tells_install_files_from_optional_paths(tmp_path: Path, monkeypatch):
    # titan's data folder, not the real %LOCALAPPDATA%\Titan; and a current folder
    # with no extraction, so titan's legacy current-folder fallback stays out of it.
    data = tmp_path / "data"
    monkeypatch.setenv("TITAN_DATA", str(data))
    monkeypatch.chdir(tmp_path)
    base = tmp_path / "U8"
    (base / "ENGLISH" / "STATIC").mkdir(parents=True)
    (data / "u8" / "shapes").mkdir(parents=True)
    toml = tmp_path / "titan.toml"
    toml.write_text(
        f'[u8.game]\nbase = "{base.as_posix()}"\n[u8.paths]\n'
        'fixed = "FIXED.DAT"\nshapes = "shapes"\nglobs = "globs"\n'
        'savegame = "cloud_saves/SAVEGAME"\nnonfixed = "3"\n',
        encoding="utf-8",
    )
    cfg = tb.load_config(str(toml))
    status = tb.game_status(catalog.get("u8"), cfg)
    by_key = {p.key: p for p in status.paths}
    kinds = {k: (p.kind, p.required) for k, p in by_key.items() if not p.detected}
    assert kinds == {
        "fixed": ("install-file", True),
        "shapes": ("working-dir", False),
        "globs": ("working-dir", False),
        "savegame": ("save-dir", False),
        "nonfixed": ("save", False),
    }
    # titan resolves working folders into its shared data folder.
    assert (
        Path(by_key["shapes"].path) == data / "u8" / "shapes"
        and by_key["shapes"].exists
    )
    assert Path(by_key["globs"].path) == data / "u8" / "globs"
    assert by_key["globs"].state == "not-extracted" and not by_key["globs"].exists
    assert by_key["fixed"].state == "not-found"
    quick = tb.quick_status(catalog.get("u8"), cfg)
    assert quick.configured and not quick.complete and not quick.paths


def test_memory_lru_evicts():
    lru: MemoryLru[int] = MemoryLru(max_items=2)
    for k in "abc":
        lru.get_or_create(k, lambda k=k: ord(k))
    assert len(lru) == 2
    calls = []
    lru.get_or_create("a", lambda: calls.append(1) or 0)
    assert calls == [1]  # "a" was evicted and recreated


def test_disk_cache_roundtrip(tmp_path: Path):
    cache = DiskCache(tmp_path)
    p = cache.get_or_create("k", ".txt", lambda t: t.write_text("x"))
    assert p.read_text() == "x"
    assert cache.get_or_create("k", ".txt", lambda t: pytest.fail("cache miss")) == p


def test_cache_namespace_separates_builds():
    assert build_namespace("0.7.9", "/a") != build_namespace("0.7.9", "/b")


def test_default_config_target_is_titans_user_config():
    import titan._config as config

    target = tb.default_config_target()
    assert target == Path(config.user_config_path())
    assert target in [
        Path(p) for p in config.config_search_paths()
    ]  # titan finds it again


def test_release_info_compares_with_titans_latest(monkeypatch):
    import titan._version as v

    assert tb.release_info() == ("", "")  # conftest turns titan's update check off
    # raising=False: titan 0.8.0 has no update check, so these add it for the test.
    monkeypatch.setattr(v, "TITAN_VERSION", "0.8.0")
    monkeypatch.setattr(
        v, "is_newer", lambda latest, current: latest != current, raising=False
    )
    monkeypatch.setattr(v, "latest_release", lambda **_: "0.8.0", raising=False)
    assert tb.release_info() == ("current", "0.8.0")
    monkeypatch.setattr(v, "latest_release", lambda **_: "0.9.0")
    assert tb.release_info() == ("outdated", "0.9.0")
    monkeypatch.setattr(v, "latest_release", lambda **_: None)  # offline, never checked
    assert tb.release_info() == ("", "")


def test_titan_with_an_older_contract_is_refused(monkeypatch):
    from titan import _meta

    assert tb.titan_contract() >= tb.CONTRACT
    monkeypatch.setattr(_meta, "CONTRACT", tb.CONTRACT - 1)
    with pytest.raises(tb.TitanMissing, match="too old"):
        tb.load_config()
    monkeypatch.delattr(_meta, "CONTRACT")  # releases up to 0.8.0
    assert tb.titan_contract() == 0


def _command(group: str, name: str) -> cmds.Command:
    return next(c for c in cmds.load_tree()[group] if c.name == name)


def test_given_params_reads_options_flags_and_positionals():
    c = _command("u7", "map-render")
    given = c.given_params(["STATIC", "--full", "-o", "out.png", "--game=si"])
    assert {"full", "output", "game"} <= given
    assert "out.png" not in given and len(given & {p.name for p in c.params}) == len(
        given
    )


def test_prompting_commands_go_to_a_terminal():
    browse = _command("u8", "save-browse")
    font = _command("u7", "font-create")
    shape_export = _command("u7", "shape-export")
    assert browse.interactive and browse.prompts([]) and browse.prompts(["-o", "x"])
    assert font.prompts([]) and not font.prompts(["--config", "font.toml"])
    assert not font.prompts(["--help"])
    assert not shape_export.interactive and not shape_export.prompts([])
    assert _command("", "setup").to_qml()["interactive"]


def test_params_carry_titan_kinds():
    meanings = {p.name: p.meaning for p in _command("u8", "map-render").params}
    assert meanings["nonfixed"] == "save"
    assert meanings["palette"] == "palette"
    assert meanings["output"] == "output-file"
    assert meanings["fixed"] == "install-file"


def test_commands_carry_titan_results():
    render = _command("u8", "map-render")
    assert render.results == ["image"]
    assert render.to_qml()["results"] == ["image"]
    assert _command("u7", "shape-export").results == ["files"]


def test_wizards_carry_titan_recipes():
    font = _command("u7", "font-create")
    shape_export = _command("u7", "shape-export")
    assert not shape_export.has_recipe and shape_export.recipe() is None
    assert font.has_recipe and font.to_qml()["hasRecipe"]
    spec = font.recipe()
    assert spec.param == "config" and spec.field("target.slot").type == "int"
    assert _command("u7", "shape-create").recipe().field("source.path").required


def test_list_saves_from_titan(tmp_path):
    saves = tmp_path / "SAVEGAME"
    saves.mkdir()
    (saves / "OBJLIST").write_bytes(b"")
    config = {"md": {"game": {"base": str(tmp_path)}}}
    found = titan_meta.list_saves(catalog.get("md").titan_id, config)
    assert [s.path for s in found] == [saves]
    assert titan_meta.list_saves("uo", {}) is None  # titan has no UO save listing


def test_form_values_become_arguments():
    render = _command("u8", "map-render")
    flags = {p.name: p for p in render.params if p.is_flag}
    flag = next(iter(flags))
    argv = render.form_argv(
        {"output": "out.png", flag: True, "nonfixed": "", "unknown": "x"}
    )
    assert argv[argv.index("--output") + 1] == "out.png"  # the long spelling, not -o
    assert cmds.Command.long_opt(flags[flag]) in argv
    assert "" not in argv and "x" not in argv  # empty and unknown values are left out
    assert render.form_argv({}) == []


def test_option_sets_come_from_titan():
    render = _command("u8", "map-render")
    assert render.set_of("no_roof") == "Render exclusions"
    assert render.set_of("grid") == "" and render.children_of("grid") == ["grid_size"]
    params = {p.name: p for p in render.params}
    assert "birdseye" in params["view"].choices  # a Choice now, so a dropdown


def test_choice_options_list_their_values():
    render = _command("u7", "map-render")
    params = {p.name: p for p in render.params}
    assert params["resolution"].choices == ["full", "75", "50", "25"]
    assert params["resolution"].default == ""  # titan decides: 25% for the full world
    assert params["game"].choices == ["bg", "si"]
    assert params["view"].choices == ["classic", "flat", "steep"]
    assert params["superchunk"].choices == []  # a plain text option
    assert render.form_argv({"resolution": "50"}) == ["--resolution", "50"]
    assert params["exclude"].multiple and "no_water" in params["exclude"].choices
    argv = render.form_argv({"exclude": ["no_water", "no_building"]})
    assert argv == [
        "--exclude",
        "no_water",
        "--exclude",
        "no_building",
    ]  # once per value


def _two_configs(tmp_path, monkeypatch):
    """A main (user) config and an older copy in the folder the desktop starts from."""
    from titan._config import user_config_path

    home, appdata = tmp_path / "home", tmp_path / "appdata"
    home.mkdir()
    monkeypatch.chdir(home)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("APPDATA", str(appdata))
    main = user_config_path()  # in one or the other, by platform
    main.parent.mkdir(parents=True)
    main.write_text('[u8.game]\nbase = "main"\n', encoding="utf-8")
    for name in (
        "main",
        "old copy",
    ):  # both have the game, so its folder isn't a problem
        (home / name).mkdir()
        (home / name / "FIXED.DAT").touch()
    copy = home / "titan.toml"
    copy.write_text('[u8.game]\nbase = "old copy"\n', encoding="utf-8")
    return main, copy


def test_the_desktop_reads_the_main_config_not_its_start_folders(tmp_path, monkeypatch):
    main, copy = _two_configs(tmp_path, monkeypatch)
    cfg = tb.load_config()
    assert cfg.path == main and cfg.data["u8"]["game"]["base"] == "main"
    assert tb.load_config(str(copy)).path == copy  # -c still wins
    main.unlink()
    assert tb.load_config().path == copy  # with no main config, titan's search order


def test_config_drift_comes_from_titan_and_titan_fixes_it(tmp_path, monkeypatch):
    main, copy = _two_configs(tmp_path, monkeypatch)
    issues = tb.config_issues()
    assert [(i.kind, i.file, i.fixable) for i in issues] == [
        ("shadowed", str(copy), True)
    ]
    assert issues[0].to_qml()["title"]
    assert (
        tb.config_issues(str(main)) == []
    )  # an explicit config has nothing shadowing it
    done = tb.fix_config([issues[0].key])
    assert done and not copy.exists() and (copy.parent / "titan.toml.old").is_file()
    assert tb.config_issues() == []


def test_the_export_folder_is_titans(tmp_path, monkeypatch):
    from titan import _config

    monkeypatch.setenv(_config.DATA_ENV, str(tmp_path))
    assert tb.export_folder("u8", "map-render") == str(
        tmp_path / "u8" / "exports"
    )  # not made yet
    (tmp_path / "u8" / "exports" / "map-render").mkdir(parents=True)
    assert tb.export_folder("u8", "map-render") == str(
        tmp_path / "u8" / "exports" / "map-render"
    )


def test_palettes_come_from_titan_with_their_colours(monkeypatch):
    from titan import _meta

    from titan_desktop.adapter import flavors as fl, screens

    good = _meta.PaletteInfo(
        "slot:0",
        "Day",
        ((0, 128, 255), (1, 2, 3)),
        {"file": "x", "index": "0"},
        ("Slot 0",),
        roles={1: "transparent"},
        cycles=(_meta.PaletteCycle(0, 2, "fire"),),
        frames=({}, {0: (1, 2, 3)}),
        frame_ms=100,
    )
    bad = _meta.PaletteInfo("slot:1", "Dusk", error="too short")
    monkeypatch.setattr(_meta, "list_palettes", lambda flavor, config: [good, bad])
    monkeypatch.setattr(
        _meta, "all_palettes_args", lambda flavor, config: {"file": "x", "index": ""}
    )
    flavor = fl.Flavor("u7bg", "k", "T", "install", "", "", {}, (), False, True, "", "")
    listing = screens.palettes(flavor, {})
    assert listing.all_args == {"file": "x", "index": ""}
    assert listing.items[0].detail() == {
        "key": "slot:0",
        "title": "Day",
        "notes": ["Slot 0"],
        "error": "",
        "colors": ["#0080ff", "#010203"],
        "roles": {"1": "transparent"},
        "cycles": [{"start": 0, "end": 1, "name": "fire"}],
        "frames": [{}, {"0": "#010203"}],
        "frameMs": 100,
    }
    assert listing.items[1].to_qml()["error"] == "too short"
    monkeypatch.setattr(_meta, "list_palettes", lambda flavor, config: [good])
    assert screens.palettes(flavor, {}).all_args is None  # one palette: Export does it
    assert screens.palette_command("u7bg") == ("u7", "palette-export")
    assert (
        screens.palette_command("u3nes") is None and screens.palette_command("") is None
    )


def test_archives_come_from_titan(monkeypatch):
    from titan import _meta

    from titan_desktop.adapter import flavors as fl, screens

    good = _meta.ArchiveInfo(
        "static/shapes.vga",
        "SHAPES.VGA",
        Path("STATIC/SHAPES.VGA"),
        "flex",
        1024,
        4_000_000,
        {"file": "x", "archive_format": ""},
        ("Sprites",),
    )
    bad = _meta.ArchiveInfo(
        "static/faces.vga", "FACES.VGA", Path("STATIC/FACES.VGA"), "", error="cut off"
    )
    monkeypatch.setattr(_meta, "list_archives", lambda flavor, config: [good, bad])
    flavor = fl.Flavor("u7bg", "k", "T", "install", "", "", {}, (), False, True, "", "")
    listing = screens.archives(flavor, {})
    first, second = listing.items
    assert (first.title, first.kind, first.size, first.path) == (
        "SHAPES.VGA",
        "Flex",
        4_000_000,
        str(Path("STATIC/SHAPES.VGA")),
    )
    assert (
        first.args == {"file": "x", "archive_format": ""}
        and first.to_qml()["error"] == ""
    )
    assert second.to_qml()["error"] == "cut off" and second.kind == ""
    assert listing.all_args is None  # each archive is exported by itself
    assert screens.archive_command("u7bg") == ("u7", "archive-extract")
    assert (
        screens.archive_command("u3nes") is None and screens.archive_command("") is None
    )


def test_an_archives_entries_and_what_they_hold(tmp_path):
    from titan.u9.flx_writer import write_flx

    path = tmp_path / "misctext.flx"
    write_flx(
        path,
        {
            0: "You lock the gates.\0".encode("utf-16-le"),
            2: bytes(range(256)) * 20,
            3: b"a long letter " * 6000,
        },
        count=5,
    )
    archive = screens.ArchiveChoice(
        "k", "misctext.flx", {"file": str(path)}, path=str(path)
    )
    contents = screens.archive_contents(archive)
    assert contents.slots == 5
    assert [(e.number, e.size) for e in contents.entries] == [
        (0, 40),
        (2, 5120),
        (3, 84_000),
    ]
    text, data, letter = (screens.entry_preview(archive, e) for e in contents.entries)
    assert text["isText"] and text["body"].strip("\0") == "You lock the gates."
    assert (text["number"], text["size"], text["cut"], text["narrow"]) == (
        0,
        "40 B",
        "",
        "",
    )
    assert not data["isText"] and data["cut"] == "The first 4.0 KB"
    lines = data["body"].splitlines()
    assert len(lines) == 256 and lines[4] == (
        "000040  40 41 42 43 44 45 46 47 48 49 4A 4B 4C 4D 4E 4F  @ABCDEFGHIJKLMNO"
    )
    assert data["narrow"].splitlines()[8] == "000040  40 41 42 43 44 45 46 47  @ABCDEFG"
    assert letter["cut"] == "The first 64.0 KB" and len(letter["body"]) == 64 * 1024
    # The file is free again after each look: nothing holds it open.
    path.rename(tmp_path / "moved.flx")


def test_a_packed_entry_says_how_large_it_is_unpacked(tmp_path):

    # An Underworld 2 archive with one packed block: its size, then two times eight runs of 18.
    block = (288).to_bytes(4, "little") + (b"\0" + b"\xed\xff" * 8) * 2
    head = (1).to_bytes(2, "little") + bytes(4)
    table = b"".join(
        n.to_bytes(4, "little") for n in (6 + 16, 2, len(block), len(block))
    )
    path = tmp_path / "LEV.ARK"
    path.write_bytes(head + table + block)
    archive = screens.ArchiveChoice("k", "LEV.ARK", {"file": str(path)}, path=str(path))
    (entry,) = screens.archive_contents(archive).entries
    preview = screens.entry_preview(archive, entry)
    assert entry.size == len(block) and preview["size"] == "288 B unpacked", preview


def test_sizes_read_as_people_write_them():
    from titan_desktop.adapter.screens import hex_dump, size_text

    assert [size_text(n) for n in (0, 1023, 1024, 150_000, 5 << 20, 2048 << 20)] == [
        "0 B",
        "1023 B",
        "1.0 KB",
        "146 KB",
        "5.0 MB",
        "2,048 MB",
    ]
    assert (
        hex_dump(b"") == "" and hex_dump(b"\x00A") == "000000  00 41" + " " * 44 + ".A"
    )


# -- sprites, tiles, gumps and story pictures ------------------------------------------------------------------
def _picture_set(draw, count=3, **more):
    """A set as titan lists it, with *count* pictures that *draw* draws."""
    from titan.pictures import Picture, PictureSet

    opened = PictureSet(
        [Picture(n, f"thing {n}", 2, "From a mod" if n else "") for n in range(count)],
        draw,
    )
    return screens.PictureSet(
        "objects", "Objects", {"picture_set": "objects"}, open=lambda: opened, **more
    )


def _frame(width, height, color=(255, 0, 0, 255), anchor=None, name=""):
    from PIL import Image
    from titan.pictures import Frame

    return Frame(Image.new("RGBA", (width, height), color), anchor, name)


def test_pictures_come_from_titan(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from titan import _meta

    path = tmp_path / "SHAPES.VGA"
    path.write_bytes(b"12345")
    args = {"picture_set": "objects", "numbers": "", "palette_name": ""}
    sets = [
        _meta.PictureSetInfo(
            "objects",
            "Objects",
            path,
            lambda: None,
            palette="slot:0",
            args=args,
            notes=("SHAPES.VGA",),
        ),
        _meta.PictureSetInfo("icons", "Icons", tmp_path / "gone", lambda: None),
        _meta.PictureSetInfo(
            "ground", "Ground", path, lambda: None, subject="tiles", noun="tile"
        ),
        _meta.PictureSetInfo(
            "menu",
            "Main menu",
            path,
            lambda: None,
            palette=_meta.OWN_PALETTE,
            subject="gumps",
            noun="gump",
        ),
    ]
    palettes = [
        _meta.PaletteInfo("slot:0", "Day", ((1, 2, 3),) * 256),
        _meta.PaletteInfo("slot:9", "Bad", error="cut off"),
    ]
    monkeypatch.setattr(
        _meta,
        "list_pictures",
        lambda flavor, config, subject: [s for s in sets if s.subject == subject],
    )
    monkeypatch.setattr(_meta, "list_palettes", lambda flavor, config: palettes)
    monkeypatch.setattr(_meta, "all_palettes_args", lambda flavor, config: None)
    flavor = SimpleNamespace(titan=object())
    objects, icons = screens.pictures(flavor, {}, "sprites").items
    [ground] = screens.pictures(flavor, {}, "tiles").items
    [menu] = screens.pictures(flavor, {}, "gumps").items
    assert (ground.key, ground.noun, objects.noun) == ("ground", "tile", "sprite")
    assert (menu.noun, [p.key for p in menu.palettes]) == ("gump", ["slot:0"])
    assert menu.palette not in {
        p.key for p in menu.palettes
    }  # the page says "The game's own"
    assert (objects.key, objects.title, objects.notes, objects.args) == (
        "objects",
        "Objects",
        ("SHAPES.VGA",),
        args,
    )
    assert objects.path == str(path) and objects.stamp[1] == 5
    assert [p.key for p in objects.palettes] == [
        "slot:0"
    ]  # one that can't be read isn't offered
    assert icons.palettes == () and icons.stamp == (0, 0)
    path.write_bytes(b"123456")
    assert (
        screens.pictures(flavor, {}, "sprites").items[0] != objects
    )  # the file changed: read it again
    assert screens.picture_command("u7si", "sprites") == ("u7", "sprite-export")
    assert screens.picture_command("u7si", "tiles") == ("u7", "tileset-export")
    assert (
        screens.picture_command("u8", "tiles") is None
    )  # its ground is made of shapes
    assert screens.picture_command("u8", "gumps") == ("u8", "gumpset-export")
    assert screens.picture_command("u6", "scenes") == ("u6", "sceneset-export")
    assert (
        screens.picture_command("u8", "scenes") is None
    )  # its story is told with films
    assert screens.picture_command("u7si", "fonts") == ("u7", "fontset-export")
    assert (
        screens.picture_command("u3nes", "sprites") is None
        and screens.picture_command("", "sprites") is None
    )


def test_a_pictures_frames_share_their_anchor():
    from titan_desktop.adapter import pictures as pc

    frames = [
        _frame(4, 2, (0, 0, 0, 0), (0, 1)),
        _frame(1, 1, anchor=(1, 0)),
        _frame(3, 6, anchor=(1, 5), name="open"),
    ]
    pictures = pc.open_set(_picture_set(lambda number, palette: frames))
    assert [(s.number, s.name, s.frames, s.note) for s in pictures.entries][:2] == [
        (0, "thing 0", 2, ""),
        (1, "thing 1", 2, "From a mod"),
    ]
    shown = pc.preview(pictures, pictures.entries[1])
    assert [(f["x"], f["y"], f["width"], f["height"]) for f in shown["frames"]] == [
        (1, 4, 4, 2),
        (0, 5, 1, 1),
        (0, 0, 3, 6),
    ]
    assert (shown["width"], shown["height"]) == (5, 6)
    assert (
        shown["frames"][2]["name"] == "open" and shown["frames"][2]["anchor"] == "1, 5"
    )
    # An empty frame and a font's one-pixel space say nothing about the picture.
    assert shown["start"] == 2 and shown["note"] == "From a mod"

    pictures = pc.open_set(_picture_set(lambda number, palette: [_frame(3, 3)]))
    assert pc.preview(pictures, pictures.entries[0])["frames"][0]["anchor"] == ""


def test_pictures_are_drawn_once_and_again_in_another_palette():
    from titan_desktop.adapter import pictures as pc

    drawn = []

    def draw(number, palette):
        drawn.append((number, palette and palette.colors[1]))
        if number == 2:
            raise ValueError("cut off")
        return [_frame(2, 2, (*palette.colors[1], 255) if palette else (9, 9, 9, 255))]

    night = screens.PaletteChoice("slot:2", "Night", colors=("#000000", "#0000ff"))
    pictures = pc.open_set(_picture_set(draw, palette="slot:0", palettes=(night,)))
    shelf = pc.Shelf()
    day, dark = shelf.put(pictures), shelf.put(pictures, "slot:2")
    assert day != dark
    for _ in range(2):
        assert shelf.image(f"{day}/1/0").getpixel((0, 0)) == (9, 9, 9, 255)
        assert shelf.image(f"{dark}/1/first").getpixel((0, 0)) == (0, 0, 255, 255)
    assert drawn == [(1, None), (1, (0, 0, 255))]
    for address in (
        f"{day}/1/7",
        f"{day}/99/0",
        f"{day}/x/0",
        f"{day}/2/0",
        f"{day}",
        "",
        "77/1/0",
    ):
        assert shelf.image(address) is None, address
    assert "cut off" in pc.preview(pictures, pictures.entries[2])["error"]
    shelf.take_off([day])
    assert shelf.image(f"{day}/1/0") is None and shelf.image(f"{dark}/1/0") is not None


def test_large_pictures_have_thumbnails_without_empty_edges():
    """What a paper doll wears is a small thing on a picture as large as the doll."""
    from PIL import Image
    from titan_desktop.adapter import pictures as pc

    def draw(number, palette):
        size = (64, 64) if number == 0 else (260, 237)
        frame = _frame(*size, (0, 0, 0, 0))
        if number < 2:
            frame.image.paste(Image.new("RGBA", (5, 4), (255, 0, 0, 255)), (40, 30))
        return [frame]

    shelf = pc.Shelf()
    token = shelf.put(pc.open_set(_picture_set(draw)))
    sizes = [
        (shelf.image(f"{token}/{n}/first").size, shelf.image(f"{token}/{n}/0").size)
        for n in range(2)
    ]
    assert sizes == [((64, 64), (64, 64)), ((5, 4), (260, 237))]
    assert (
        shelf.image(f"{token}/2/first").size == (1, 1)
        and shelf.image(f"{token}/2/0") is None
    )  # there's nothing on it


def test_what_was_drawn_stays_within_its_memory(monkeypatch):
    from titan_desktop.adapter import pictures as pc

    monkeypatch.setattr(pc, "KEPT_BYTES", 1000)
    drawn = []
    pictures = pc.open_set(
        _picture_set(
            lambda number, palette: drawn.append(number) or [_frame(10, 10)], 5
        )
    )  # 400 bytes
    for number in (0, 1, 0, 2, 0, 1):
        pictures.draw(number)
    assert drawn == [0, 1, 2, 1]  # 1 made room for 2; 0, looked at again, stayed
    lru: MemoryLru[int] = MemoryLru(max_weight=10, weigh=lambda value: value)
    assert [lru.get_or_create(n, lambda n=n: n) for n in (4, 50)] == [4, 50]
    assert (
        len(lru) == 1 and lru.get(50) == 50 and lru.get(4) is None
    )  # too large alone: kept anyway


def _font(characters, broken=""):
    """A font with these characters: each, also the space, is a square of 4 pixels that stands on
    the line."""
    from titan.errors import InvalidDataError
    from titan.pictures import Font, Picture

    def draw(code, palette):
        if chr(code) in broken:
            raise InvalidDataError(f"character {code} is cut off")
        return [
            _frame(
                4,
                4,
                (*palette.colors[1], 255) if palette else (255, 255, 255, 255),
                (0, 4),
            )
        ]

    opened = Font(
        [Picture(ord(c), c if c != " " else "space") for c in characters],
        draw,
        height=6,
        advance=lambda code: 5,
        space=3,
    )
    night = screens.PaletteChoice("night", "Night", colors=("#000000", "#0000ff"))
    return screens.PictureSet(
        "font",
        "Font",
        noun="character",
        palette="day",
        palettes=(night,),
        open=lambda: opened,
    )


def test_a_text_is_written_in_a_font():
    from titan_desktop.adapter import pictures as pc

    font = pc.open_set(_font("abc ", broken="c"))
    assert (
        font.line_height == 6
        and pc.open_set(_picture_set(lambda number, palette: [])).line_height == 0
    )
    written = font.write("ab\nz a zé")
    assert (
        written.missing == "zé"
    )  # each of them once; a new line and a space are no characters to have
    shelf = pc.Shelf()
    picture = shelf.image(f"{shelf.put(written)}/0/0")
    assert picture.size == (3 + 5 + 5 + 4, 10) and picture.getpixel((0, 0)) == (
        255,
        255,
        255,
        255,
    )
    assert font.write("a", "night").drawn.frames[0].image.getpixel((0, 0)) == (
        0,
        0,
        255,
        255,
    )
    assert (
        "cut off" in font.write("abc").drawn.error
        and not font.write("abc").drawn.frames
    )


def test_a_font_shows_itself_when_nothing_is_written():
    from titan_desktop.adapter import pictures as pc

    assert pc.open_set(_font(map(chr, range(32, 127)))).write("").text == pc.SAMPLE
    capitals = pc.open_set(_font(sorted(set(pc.SAMPLE.upper()))))
    assert capitals.write("").text == pc.SAMPLE.upper()
    digits = pc.open_set(_font("0123 ")).write("")
    assert (digits.text, digits.missing) == ("0123", "") and digits.drawn.frames


# -- what is on the maps -----------------------------------------------------------------------
def _things():
    """A chest with a bag in it, an egg, a lever, and three coins with no name."""
    from titan.placed import Thing

    key = Thing(
        641, "key", frame=2, details={"opens": 7, "worn": True}, picture=(641, 2)
    )
    bag = Thing(802, "bag", role="container", contents=(key, Thing(377, "bread")))
    return [
        Thing(
            800,
            "chest",
            (10, 20, 0),
            1,
            role="container",
            contents=(Thing(644, note="40 of them"), bag),
            picture=(800, 1),
            does="opens the gate",
            details={
                "quality": 5,
                "hit_chance_percent": 75,
                "weight": 0.30000000000000004,
            },
        ),
        Thing(
            275,
            "monster egg",
            (5, 6.5, 2),
            role="egg",
            note="2 slimes",
            contents=(Thing(529, "slime"),),
        ),
        Thing(787, "lever", (1, 2, 3), does="closes the gate"),
        Thing(644, place=(7, 8, 0)),
        Thing(644),
    ]


def _placed_set(view, **more):
    from titan import placed

    return screens.PlacedSet(
        "0",
        "Main world",
        {"placed_map": "0"},
        open=lambda: getattr(placed, view)(_things()),
        **more,
    )


def test_what_is_on_maps_comes_from_titan(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from titan import _meta

    path = tmp_path / "INITGAME.DAT"
    path.write_bytes(b"12345")
    asked = []

    def listed(flavor, config, subject, save):
        asked.append((subject, save))
        args = {"placed_map": "0", "numbers": "", "save": save or ""}
        return [
            _meta.PlacedSetInfo(
                "0",
                "Main world",
                path,
                lambda: "opened",
                subject=subject,
                noun="egg",
                units="tiles",
                pictures="objects",
                portraits="faces",
                args=args,
                notes=("INITGAME.DAT",),
            )
        ]

    folder = tmp_path / "SAVEGAME"
    folder.mkdir()
    (folder / "OBJLIST").write_bytes(b"123")
    monkeypatch.setattr(_meta, "list_placed", listed)
    monkeypatch.setattr(_meta, "flavor_config", lambda flavor, config: {"of": flavor})
    monkeypatch.setattr(_meta, "resolve_save", lambda game_id, save, config: folder)
    flavor = SimpleNamespace(game_id="u6", titan=object())
    [new] = screens.placed(flavor, {}, "eggs").items
    [saved] = screens.placed(flavor, {}, "eggs", "live").items
    assert asked == [("eggs", None), ("eggs", "live")]
    assert screens.placed(flavor, {}, "eggs", "live").items == (saved,)
    (folder / "OBJLIST").write_bytes(
        b"1234"
    )  # the game saved again, into the same folder
    assert screens.placed(flavor, {}, "eggs", "live").items != (saved,)
    assert (new.key, new.title, new.noun, new.units, new.pictures) == (
        "0",
        "Main world",
        "egg",
        "tiles",
        "objects",
    )
    assert new.portraits == "faces"
    assert (
        new.notes == ("INITGAME.DAT",)
        and new.path == str(path)
        and new.stamp[1] == 5
        and new.open() == "opened"
    )
    assert (
        new.args["save"] == "" and saved.args["save"] == "live" and saved != new
    )  # so the map is read again
    assert screens.placed_command("u7si", "objects") == ("u7", "objectset-export")
    assert screens.placed_command("uw1", "containers") == ("uw1", "containerset-export")
    assert screens.placed_command("u9", "eggs") == ("u9", "eggset-export")
    assert screens.placed_command("uo", "eggs") is None  # its maps have none
    assert screens.placed_command("u6", "schedules") == ("u6", "scheduleset-export")
    assert screens.placed_command("uo", "monsters") is None
    assert screens.placed_command("u8", "saves") == ("u8", "saveset-export")
    assert (
        screens.placed_command("md", "flags") == ("md", "flagset-export")
        and screens.placed_command("uw1", "flags") is None
    )
    assert screens.placed_command("uw2", "types") == ("uw2", "typeset-export")
    assert (
        screens.placed_command("u7si", "places") == ("u7", "placeset-export")
        and screens.placed_command("u6", "places") is None
    )
    assert (
        screens.placed_command("u3nes", "objects") is None
        and screens.placed_command("", "objects") is None
    )


def test_the_places_of_a_kind_of_object():
    from titan_desktop.adapter import placed as pl

    opened = pl.open_set(_placed_set("by_kind"))
    lines = {line.number: line for line in opened.entries}
    assert [(line.name, line.count) for line in opened.entries][:3] == [
        ("bag", 1),
        ("bread", 1),
        ("chest", 1),
    ]
    coins = pl.preview(opened, lines[644], "tiles")
    assert (coins["number"], coins["name"], coins["facts"], coins["rowsTitle"]) == (
        644,
        "",
        [],
        "In 3 places (tiles)",
    )
    assert [coins["rows"].row(n)["title"] for n in range(3)] == [
        "10, 20, 0",
        "7, 8, 0",
        "not on the map",
    ]
    assert coins["rows"].row(0) == {
        "title": "10, 20, 0",
        "text": "in chest  ·  40 of them",
        "depth": 0,
        "picture": "",
        "wrap": False,
    }
    assert not coins["pictured"]
    chest = pl.preview(opened, lines[800], "tiles")
    assert (
        chest["picture"] == "800/1"
        and chest["pictured"]
        and chest["rowsTitle"] == "In 1 place (tiles)"
    )
    assert (
        chest["rows"].row(0)["text"]
        == "opens the gate  ·  quality 5  ·  hit chance 75%  ·  weight 0.3"
    )


def test_what_is_in_a_container():
    from titan_desktop.adapter import placed as pl

    opened = pl.open_set(_placed_set("containers"))
    chest, bag = opened.entries
    assert (chest.name, chest.count, chest.note) == ("chest", 2, "#644, bag")
    assert (
        "key" in chest.search and "key" in bag.search
    )  # also what is deep inside, to be found by it
    shown = pl.preview(opened, chest, "tiles")
    assert (
        shown["rowsTitle"] == "Holds 4 things"
        and shown["note"] == "opens the gate"
        and shown["picture"] == "800/1"
    )
    assert [(f["name"], f["value"]) for f in shown["facts"]] == [
        ("Place", "10, 20, 0 (tiles)"),
        ("Kind", "800"),
        ("Frame", "1"),
        ("Quality", "5"),
        ("Hit chance", "75%"),
        ("Weight", "0.3"),
    ]
    rows = [shown["rows"].row(n) for n in range(len(shown["rows"]))]
    assert [(r["title"], r["depth"], r["text"], r["picture"]) for r in rows] == [
        ("#644", 0, "40 of them", ""),
        ("bag", 0, "", ""),
        ("key", 1, "opens 7  ·  worn", "641/2"),
        ("bread", 1, "", ""),
    ]
    assert pl.preview(opened, bag, "tiles")["facts"][:2] == [
        {"name": "Place", "value": "10, 20, 0 (tiles)"},
        {"name": "In", "value": "chest"},
    ]


def test_what_an_egg_does():
    from titan_desktop.adapter import placed as pl

    opened = pl.open_set(_placed_set("eggs"))
    chest, egg, lever = opened.entries  # what sets something off is among them
    assert (chest.name, chest.note, lever.name, lever.note) == (
        "chest",
        "opens the gate",
        "lever",
        "closes the gate",
    )
    shown = pl.preview(opened, egg, "metres")
    assert (shown["note"], shown["rowsTitle"]) == ("2 slimes", "Brings 1 thing")
    assert shown["facts"][0] == {"name": "Place", "value": "5, 6.5, 2 (metres)"}
    assert (
        pl.preview(opened, lever, "tiles")["rowsTitle"],
        len(pl.preview(opened, lever, "tiles")["rows"]),
    ) == ("", 0)


def test_the_sprites_of_placed_things(monkeypatch):
    from types import SimpleNamespace

    from titan import _meta
    from titan_desktop.adapter import pictures as pc
    from titan_desktop.adapter import placed as pl

    opened = _picture_set(lambda number, palette: [_frame(2, 2, (9, 9, 9, 255))]).open()
    sets = [
        _meta.PictureSetInfo(
            "people", "People", Path("x"), lambda: pytest.fail("not this one")
        ),
        _meta.PictureSetInfo("objects", "Objects", Path("x"), lambda: opened),
    ]
    monkeypatch.setattr(
        _meta,
        "list_pictures",
        lambda flavor, config, subject: sets if subject == "sprites" else [],
    )
    flavor = SimpleNamespace(titan=object())
    shelf = pc.Shelf()
    token = shelf.put(pl.pictures(flavor, {}, "objects"))
    assert shelf.image(f"{token}/1/0").getpixel((0, 0)) == (9, 9, 9, 255)
    assert (
        pl.pictures(flavor, {}, "gone") is None
        and pl.pictures(flavor, {}, "objects").subject == "sprites"
    )

    # What the ground is made of has its pictures among the tiles.
    tiles = [
        _meta.PictureSetInfo(
            "ground", "Ground", Path("x"), lambda: opened, subject="tiles"
        )
    ]
    # What the game shows on the screen while a spell lasts is among the gumps.
    icons = [
        _meta.PictureSetInfo(
            "icons", "Icons", Path("x"), lambda: opened, subject="gumps"
        )
    ]
    of = {"sprites": sets, "tiles": tiles, "gumps": icons}
    monkeypatch.setattr(
        _meta, "list_pictures", lambda flavor, config, subject: of[subject]
    )
    assert pl.pictures(flavor, {}, "ground").subject == "tiles"
    assert pl.pictures(flavor, {}, "icons").subject == "gumps"


def test_somebody_and_what_they_carry_or_do():
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import placed as pl

    def person(name, where="", place=None, contents=(), **more):
        return Thing(
            9,
            name,
            place,
            role="person",
            details={"map": where} if where else {},
            map=where.lower(),
            contents=contents,
            **more,
        )

    def open_people(*people):
        return pl.open_set(
            screens.PlacedSet(
                "people", "People", open=lambda: numbered(enumerate(people, 3))
            )
        )

    sword = Thing(5, "sword", details={"readied": "hand", "template": "sword_01"})
    opened = open_people(
        person(
            "Ann",
            "Town",
            (1, 2, 0),
            (sword,),
            note="baker",
            portrait=(7, 0),
            picture=(9, 0),
        ),
        person("Bo", "Cave"),
        person("Cy"),
    )
    ann, bo, cy = opened.entries
    assert [line.note for line in opened.entries] == [
        "baker  ·  Town",
        "Cave",
        "",
    ]  # they are on several maps
    assert all(word in ann.search for word in ("Ann", "baker", "Town", "sword"))
    shown = pl.preview(opened, ann, "tiles")
    assert (shown["portrait"], shown["picture"], shown["map"], shown["rowsTitle"]) == (
        "7/0",
        "9/0",
        "town",
        "Carries 1 thing",
    )
    assert shown["facts"][:2] == [
        {"name": "Map", "value": "Town"},
        {"name": "Place", "value": "1, 2, 0 (tiles)"},
    ]
    assert (
        shown["rows"].row(0)["text"] == "readied hand"
    )  # its template is for the export
    assert [f["name"] for f in pl.preview(opened, bo, "tiles")["facts"]] == [
        "Map",
        "Kind",
    ]
    assert pl.preview(opened, bo, "tiles")["rowsTitle"] == "Carries nothing"
    assert pl.preview(opened, cy, "tiles")["facts"][0] == {
        "name": "Place",
        "value": "not on any map",
    }
    [alone] = open_people(person("Ann", "Town", note="baker")).entries
    assert alone.note == "baker"  # there is just one map
    opened = open_people(person("Ann", "Town"))
    assert (
        pl.preview(opened, opened.entries[0], "tiles")["rowsTitle"] == ""
    )  # what they carry isn't known

    def step(name, when="", place=None, **details):
        return Thing(1, name, place, role="step", when=when, details=details)

    walk = step("walk", "08:05", (5, 6, 0), map="Town", point=7, seconds=10)
    steps = (
        Thing(
            1,
            "At work",
            role="step",
            note="walk, rest",
            contents=(walk, step("walk", point=9), step("do Rest", sequence=2)),
        ),
        step("sleep", "20:00", (7, 8, 0), map="Cave"),
    )
    opened = open_people(person("Ann", "Town", contents=steps, note="walk, sleep"))
    shown = pl.preview(opened, opened.entries[0], "tiles")
    assert shown["rowsTitle"] == "Does 4 things" and [
        f["name"] for f in shown["facts"]
    ] == ["Map", "Kind"]
    rows = [shown["rows"].row(n) for n in range(len(shown["rows"]))]
    assert [(r["depth"], r["title"], r["text"]) for r in rows] == [
        (0, "At work", ""),
        (1, "08:05  walk", "at 5, 6, 0  ·  seconds 10"),
        (1, "walk", "point 9"),
        (1, "do Rest", ""),
        (0, "20:00  sleep", "at 7, 8, 0 in Cave"),
    ]


def test_a_kind_of_thing_and_what_holds_for_all_of_them():
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import placed as pl

    known = {
        "weight": 1.5,
        "can_be_taken": True,
        "can_be_read": False,
        "flags": "solid, water",
        "size": "3 x 1",
        "hit_chance_percent": 50,
    }
    things = [
        Thing(
            7,
            "bow",
            role="type",
            note="weapon, 5 damage",
            details=known,
            picture=(7, 0),
        ),
        Thing(9, role="type"),
    ]
    opened = pl.open_set(
        screens.PlacedSet(
            "objects", "Objects", open=lambda: numbered((t.kind, t) for t in things)
        )
    )
    bow, nameless = opened.entries
    assert (bow.number, bow.name, bow.note, bow.count) == (
        7,
        "bow",
        "weapon, 5 damage",
        0,
    )
    assert (nameless.number, nameless.name) == (
        9,
        "",
    )  # the page has its number already
    # To be found by what is known of it, but not by its numbers: 3 means the third kind.
    assert "Can be taken" in bow.search and "solid, water" in bow.search
    assert not any(word in bow.search for word in ("Can be read", "3 x 1", "1.5", "50"))
    shown = pl.preview(opened, bow, "tiles")
    assert (
        shown["note"],
        shown["picture"],
        shown["large"],
        shown["rowsTitle"],
        len(shown["rows"]),
    ) == ("weapon, 5 damage", "7/0", True, "", 0)
    assert [(f["name"], f["value"]) for f in shown["facts"]] == [
        ("Number", "7"),
        ("Weight", "1.5"),
        ("Can be taken", "yes"),
        ("Can be read", "no"),
        ("Flags", "solid, water"),
        ("Size", "3 x 1"),
        ("Hit chance", "50%"),
    ]  # nothing about a place: it has none


def test_a_place_and_the_map_it_is_on():
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import placed as pl

    def place(name, where="", at=None, **details):
        return Thing(
            1,
            name,
            at,
            role="place",
            details={"map": where, **details} if where else details,
            map=where.lower(),
        )

    def open_places(*places):
        return pl.open_set(
            screens.PlacedSet(
                "towns", "Towns", open=lambda: numbered(enumerate(places))
            )
        )

    cove = place("Cove", "World", (5, 6, 0), covers="0, 0 to 9, 9", people="Ann, Bo")
    opened = open_places(cove, place("Hall", "Cave", (1, 1, 0)), place("Ship"))
    assert [line.note for line in opened.entries] == [
        "World",
        "Cave",
        "",
    ]  # they are on several maps
    assert "Ann, Bo" in opened.entries[0].search
    shown = pl.preview(opened, opened.entries[0], "tiles")
    assert (shown["map"], shown["large"], shown["picture"]) == ("world", True, "")
    assert [(f["name"], f["value"]) for f in shown["facts"]] == [
        ("Map", "World"),
        ("Place", "5, 6, 0 (tiles)"),
        ("Covers", "0, 0 to 9, 9"),
        ("People", "Ann, Bo"),
    ]
    assert pl.preview(opened, opened.entries[2], "tiles")["facts"] == []
    assert [line.note for line in open_places(cove, cove).entries] == ["", ""]


def test_what_a_monster_may_have():
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import placed as pl

    has = [
        Thing(
            1,
            "coin",
            note="4, 25% of the time",
            details={"chance_percent": 25, "amount": "4"},
        ),
        Thing(
            2,
            "gem",
            note="always",
            details={"chance_percent": 100, "amount": "1", "charges": 3},
        ),
    ]
    ghost = Thing(
        70,
        "ghost",
        role="monster",
        note="health 5",
        details={"health": 5},
        contents=tuple(has),
    )
    opened = pl.open_set(
        screens.PlacedSet("monsters", "Monsters", open=lambda: numbered([(70, ghost)]))
    )
    shown = pl.preview(opened, opened.entries[0], "")
    assert shown["rowsTitle"] == "May have 2 things" and shown["facts"] == [
        {"name": "Health", "value": "5"}
    ]
    assert [shown["rows"].row(n)["text"] for n in (0, 1)] == [
        "4, 25% of the time",
        "always  ·  charges 3",
    ]


def test_a_flag_and_what_uses_it():
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import placed as pl

    talked = Thing(
        10,
        "Ann",
        role="use",
        does="turns it on",
        details={"when_told": "name, job", "says": "I bake.", "function": "0400"},
    )
    lever = Thing(
        3,
        "lever",
        (5, 6, 7),
        role="use",
        note="checks it",
        details={"trigger": 9, "map": "Cave"},
        map="7",
    )
    flags = [
        Thing(
            5,
            "Met Ann",
            role="flag",
            value=1,
            details={"symbol": "MET_ANN"},
            contents=(talked, lever),
        ),
        Thing(
            6,
            "Flag 6",
            role="flag",
            value=3,
            details={"used": "by none of the game's scripts"},
        ),
        Thing(7, "Checked by lever", role="flag", value=0, contents=(lever,)),
        Thing(8, "Flag 8", role="flag"),
    ]
    opened = pl.open_set(
        screens.PlacedSet(
            "global", "Global flags", open=lambda: numbered((f.kind, f) for f in flags)
        )
    )
    met, other, off, unknown = opened.entries
    assert [(line.value, line.value_text, line.note) for line in opened.entries] == [
        (1, "on", ""),
        (3, "3", ""),
        (0, "off", ""),
        (None, "", ""),
    ]
    assert all(
        word in met.search
        for word in ("Met Ann", "lever", "MET_ANN", "name, job", "I bake.")
    )
    assert (
        "0400" not in met.search and "Cave" not in met.search
    )  # a word that finds every flag there finds none
    shown = pl.preview(opened, met, "tiles")
    assert [(f["name"], f["value"]) for f in shown["facts"]] == [
        ("Now", "on"),
        ("Symbol", "MET_ANN"),
    ]
    assert shown["rowsTitle"] == "2 uses in the game's scripts" and not shown["screen"]
    assert [shown["rows"].row(n) for n in (0, 1)] == [
        {
            "title": "Ann",
            "text": "turns it on  ·  when told name, job  ·  function 0400  ·  “I bake.”",
            "depth": 0,
            "picture": "",
            "wrap": True,
        },
        {
            "title": "lever",
            "text": "checks it  ·  trigger 9  ·  at 5, 6, 7 in Cave",
            "depth": 0,
            "picture": "",
            "wrap": True,
        },
    ]
    shown = pl.preview(opened, other, "tiles")
    assert shown["rowsTitle"] == "" and [f["value"] for f in shown["facts"]] == [
        "3",
        "by none of the game's scripts",
    ]
    assert pl.preview(opened, off, "tiles")["facts"][0]["value"] == "off"
    assert (
        pl.preview(opened, unknown, "tiles")["facts"][0]["value"]
        == "not known without a save"
    )


def test_bringing_the_story_to_a_stage():
    from titan.placed import StoryStage, Thing, numbered
    from titan_desktop.adapter import flags as fg

    on = {1, 6}  # in the save
    known = [Thing(n, f"Flag {n}", role="flag", value=int(n in on)) for n in range(8)]
    stages = [
        StoryStage("A", "Begun.", {1: True, 2: True}, {5: "He still gives it."}),
        StoryStage("Aside", "Joined.", {1: True, 2: True, 3: True}, {}, optional=True),
        StoryStage(
            "B",
            "Went on.",
            {1: True, 2: True, 4: True, 6: False, 99: True},
            {5: "He still gives it.", 1: "Why not?"},
            ("Gold.",),
            playable=False,
        ),
    ]
    flags = fg.open_set(
        screens.PlacedSet(
            "global",
            "Global flags",
            open=lambda: numbered(((f.kind, f) for f in known), stages=stages),
        )
    )
    assert fg.brought_to(flags, {}, (), 0) == ({2: True}, (0,))  # 1 is on
    assert fg.brought_to(flags, {}, (), 2) == (
        {2: True, 4: True, 6: False},
        (2,),
    )  # no save has a flag 99
    later = fg.brought_to(flags, {2: True, 7: True}, (0,), 2)
    assert later == (
        {7: True, 2: True, 4: True, 6: False},
        (2,),
    )  # what was switched by hand stays
    assert fg.brought_to(flags, *later, 0) == ({7: True, 2: True}, (0,))  # back again
    both = fg.brought_to(flags, *later, 1)
    assert both == (
        {7: True, 2: True, 3: True, 4: True, 6: False},
        (1, 2),
    )  # an optional one goes with any
    assert fg.brought_to(flags, *both, 0) == ({7: True, 2: True, 3: True}, (0, 1))
    rows = fg.stages(flags, *later)
    assert [(row["title"], row["reached"], row["switches"]) for row in rows] == [
        ("A", True, 2),
        ("Aside", False, 1),
        ("B", True, 0),
    ]
    assert rows[2] == {
        "title": "B",
        "about": "Went on.",
        "playable": False,
        "optional": False,
        "leftOff": ["He still gives it."],
        "missing": ["Gold."],
        "reached": True,
        "switches": 0,
    }  # 1 is on in the save: that is past


def test_the_parts_of_a_save():
    from titan.pictures import Picture, PictureSet
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import placed as pl

    game = Thing(
        0,
        "The game",
        (1, 2, 0),
        role="game",
        note="day 3",
        details={"map": "Town", "game_time": "day 3"},
        map="town",
    )
    ann = Thing(9, "Ann", (1, 2, 0), role="person", details={"map": "Town"}, map="town")
    notes = Thing(
        0,
        "Notebook",
        role="text",
        contents=(
            Thing(0, "Bread & butter", role="text", when="day 2", details={"flag": 5}),
            Thing(0, "Key 4", role="text"),
        ),
    )
    screen = PictureSet(
        [Picture(0, "")], lambda number, colors: [_frame(4, 2, (9, 9, 9, 255))]
    )
    opened = pl.open_set(
        screens.PlacedSet(
            "one",
            "A save",
            open=lambda: numbered(enumerate([game, ann, notes]), screen),
        )
    )
    assert opened.map == "town" and opened.screen.draw(0).frames[0].image.size == (4, 2)
    assert [(line.name, line.note) for line in opened.entries] == [
        ("The game", "day 3"),
        ("Ann", ""),
        ("Notebook", ""),
    ]
    assert "butter" in opened.entries[2].search
    shown = pl.preview(opened, opened.entries[0], "tiles")
    assert (shown["screen"], shown["note"], shown["map"], shown["rowsTitle"]) == (
        True,
        "",
        "town",
        "",
    )  # the time is said once
    assert [(f["name"], f["value"]) for f in shown["facts"]] == [
        ("Map", "Town"),
        ("Place", "1, 2, 0 (tiles)"),
        ("Game time", "day 3"),
    ]
    assert not pl.preview(opened, opened.entries[1], "tiles")["screen"]
    shown = pl.preview(opened, opened.entries[2], "tiles")
    assert (shown["rowsTitle"], shown["facts"]) == ("2 entries", [])
    assert [
        (row["title"], row["text"], row["wrap"])
        for row in map(shown["rows"].row, (0, 1))
    ] == [("day 2", "Bread & butter  ·  flag 5", True), ("Key 4", "", True)]


def test_a_list_narrowed_to_what_counts():
    from titan_desktop.adapter.placed import Line
    from titan_desktop.backend.entries import EntryList

    hidden = set()
    entries = EntryList(
        narrow=lambda line: line.number not in hidden,
        section=lambda line: line.name[:1],
    )
    entries.set_entries(tuple(Line(n, f"flag {n}") for n in range(5)))
    assert (entries.count, entries.current.number) == (5, 0)
    assert entries.data(entries.index(0), entries._SECTION) == "f"
    told, again = [], []
    entries.dataChanged.connect(
        lambda first, last, _roles: told.append((first.row(), last.row()))
    )
    entries.modelReset.connect(lambda: again.append(True))
    entries.touch({1, 2, 4, 9})
    assert (told, again) == (
        [(1, 2), (4, 4)],
        [],
    )  # they look different, and are all still there
    hidden.update((0, 2))
    entries.touch({2})
    assert (
        entries.count,
        entries.total,
        entries.current.number,
        entries.chosenCount,
        again,
    ) == (3, 5, 1, 1, [True])
    entries.setFilter("flag 3")
    assert [e.number for e in entries.chosen] == [3] and entries.count == 1
    entries.set_entries((Line(0, "flag 0"),))
    assert (entries.count, entries.current, entries.chosenCount) == (0, None, 0)
    hidden.clear()
    entries.filter_again()
    assert entries.current.number == 0


def _remembered():
    """A game's flags as titan lists them where it knows most: towns, people and what they say."""
    from titan.placed import FlagTalk, Reaction, Said, Thing, numbered

    def flag(number, name, value, portrait=None, **details):
        return number, Thing(
            number, name, role="flag", value=value, portrait=portrait, details=details
        )

    talk = FlagTalk(
        {
            5: (
                Reaction(
                    "Ann",
                    1,
                    Said("“Who art thou?”"),
                    Said("“Hello again.”", "the conversation ends"),
                ),
                Reaction(
                    "Bob",
                    2,
                    Said(),
                    Said(topics=("Ann", "bread")),
                    "job",
                    "Broke it is off",
                    (7, 0),
                ),
                Reaction(
                    "Bob",
                    2,
                    Said(),
                    Said(topics=("bread", "butter")),
                    "job",
                    "Broke it is off",
                    (7, 0),
                ),
            ),
            8: (
                Reaction("Ann", 1, Said(topics=("oven",)), Said()),
                Reaction("Cat", 3, Said("“Meow.”"), Said()),
            ),
        },
        {"Ann": "“I bake.”"},
    )
    return numbered(
        [
            flag(9, "Broke it", 1, town="Paws"),
            flag(8, "Saw oven", 0, (4, 0), town="Trinsic", person="Ann"),
            flag(2, "Town hall", 0, town="Trinsic"),
            flag(6, "Met Bob", 0, town="Trinsic", person="Bob"),
            flag(
                5,
                "Met Ann",
                0,
                (4, 0),
                town="Trinsic",
                person="Ann",
                symbol="MET_ANN",
                about="Set when Ann has said her name.",
            ),
        ],
        towns=("Trinsic", "Paws", "Nowhere"),
        talk=lambda: talk,
    )


def test_flags_by_town_and_person():
    from titan_desktop.adapter import flags as fg

    flags = fg.open_set(screens.PlacedSet("global", "Global flags", open=_remembered))
    assert [(flag.number, flag.town, flag.person) for flag in flags.entries] == [
        (5, "Trinsic", "Ann"),
        (8, "Trinsic", "Ann"),
        (6, "Trinsic", "Bob"),
        (2, "Trinsic", ""),
        (9, "Paws", ""),
    ]
    assert (
        flags.grouped and flags.valued and flags.towns == ("Trinsic", "Paws", "Nowhere")
    )
    assert flags.sections[flags.entries[0].section] == {
        "name": "Ann",
        "portrait": "4/0",
        "town": "Trinsic",
    }
    assert flags.sections[flags.entries[4].section] == {
        "name": "",
        "portrait": "",
        "town": "Paws",
    }
    assert "Ann" in flags.entries[0].search and "her name" in flags.entries[0].search
    shown = fg.preview(flags, flags.entries[0], "tiles")
    assert shown["about"] == "Set when Ann has said her name."
    assert [(fact["name"], fact["value"]) for fact in shown["facts"]] == [
        ("Town", "Trinsic"),
        ("Person", "Ann"),
        ("Symbol", "MET_ANN"),
    ]


def test_flags_titan_knows_less_of():
    from titan.placed import Thing, numbered
    from titan_desktop.adapter import flags as fg

    things = [
        (n, Thing(n, f"Flag {n}", role="flag", value=value))
        for n, value in ((7, 3), (6, None))
    ]
    flags = fg.open_set(
        screens.PlacedSet("quest", "Quest flags", open=lambda: numbered(things))
    )
    assert (
        [flag.number for flag in flags.entries] == [7, 6]
        and not flags.grouped
        and flags.sections == {}
    )
    assert flags.valued and flags.talk is None and flags.towns == ()
    assert [fg.preview(flags, flag, "")["facts"] for flag in flags.entries] == [
        [{"name": "Now", "value": "3"}],
        [{"name": "Now", "value": "not known without a save"}],
    ]
    assert (
        fg.reactions(None, 7) == {"lines": [], "topics": []}
        and fg.concerned(None, [7]) == []
    )


def test_what_people_say_with_a_flag_off_and_on():
    from titan_desktop.adapter import flags as fg

    talk = _remembered().talk()
    nothing = {"says": "", "does": ""}
    assert fg.reactions(talk, 5) == {
        "lines": [
            {
                "who": "Ann",
                "portrait": "",
                "note": "",
                "off": {"says": "“Who art thou?”", "does": ""},
                "on": {"says": "“Hello again.”", "does": "The conversation ends"},
            }
        ],
        "topics": [
            {
                "who": "Bob",
                "portrait": "7/0",
                "note": "asked about “job”, if Broke it is off",
                "on": True,
                "topics": ["Ann", "bread", "butter"],
            }
        ],
    }  # what one person can be asked is said once
    found = fg.reactions(talk, 8)
    assert [(row["who"], row["on"], row["topics"]) for row in found["topics"]] == [
        ("Ann", False, ["oven"])
    ]
    assert found["lines"][0]["on"] == nothing
    assert fg.concerned(talk, [5, 8, 9]) == ["Ann", "Bob", "Cat"]
    assert (
        all(map(fg.can_write, ("u6", "u7bg", "u7si")))
        and not fg.can_write("u8")
        and not fg.can_write("")
    )


def test_the_copy_of_a_save_that_would_be_written(tmp_path):
    from titan.placed import FlagWriter
    from titan_desktop.adapter import flags as fg

    def writer(title, longest=20, full=False):
        def next_path():
            if full:
                raise ValueError("all 100 are taken")
            return tmp_path / "game01.sav"

        return FlagWriter(
            tmp_path / "game00.sav",
            lambda: title,
            next_path,
            lambda values, name: tmp_path / f"{name}{len(values)}",
            longest,
            "Load it.",
            "Not tried yet.",
        )

    assert fg.copy_to_write(writer("In Paws")) == {
        "title": "In Paws, changed",
        "longest": 20,
        "caution": "Not tried yet.",
        "file": "game01.sav",
        "error": "",
    }
    assert (
        fg.copy_to_write(writer("On the way to Trinsic"))["title"]
        == "On the way, changed"
    )
    assert fg.copy_to_write(writer("In Paws, changed"))["title"] == "In Paws, changed"
    assert fg.copy_to_write(writer(""))["title"] == "Changed"
    assert fg.copy_to_write(writer("", 0))["title"] == ""  # saves of the game have none
    found = fg.copy_to_write(writer("In Paws", full=True))
    assert (found["file"], found["error"]) == ("", "all 100 are taken")
    assert fg.write(writer(""), {5: True}, "New") == str(tmp_path / "New1")
