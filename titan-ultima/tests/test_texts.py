"""What is written and said in each game: titan.texts, the lists of texts
(titan._meta.list_texts) and the commands every game has for them."""

from __future__ import annotations

import csv
import json
import struct
from dataclasses import replace
from pathlib import Path

import pytest
import typer.main

from tests.engine_fixtures import FIRST_TALK, engine_folder
from tests.md_fixtures import martian_library, resource_library
from tests.script_fixtures import u7_function, u8_class, u8_engine, u8_text
from tests.test_archives import _flex
from tests.test_dungeon_siege import make_tank
from tests.test_palette_list import workspace as workspace
from tests.test_people import _configured as _install
from tests.test_pictures import _lzw, _tiledata
from tests.test_placed import _configured as _placed_install
from tests.test_placed import (
    BREAD,
    KEY,
    SACK,
    WALL,
    _lazarus,
    _options,
    _run,
    _uw1_ark,
    _uw2_ark,
)
from tests.test_story import _conversation, _u7_story, _u9_story
from tests.test_talk import ANN, LAZARUS, SHAK_SAYS, _shak_program
from tests.test_u6_book import _make_book_dat
from tests.test_u6_look import _make_records
from tests.test_u8_cached_state import state_flex
from tests.test_u9_books import _record as _u9_book
from tests.test_u9_text import _marker, _string
from tests.test_uo_spells import cliloc
from titan import _config, _meta, _results, _stores
from titan.cli import app
from titan.errors import InvalidDataError, TitanError
from titan.texts import (
    PAGE_BREAK,
    Line,
    Text,
    TextEntry,
    TextSet,
    export_text_table,
    export_texts,
    text_data,
    text_rows,
)
from titan.u5laz.lazarus import GAME_FILES
from titan.u7.archive_targets import ArchiveTarget
from titan.u7.flag_uses import find_callers, find_flag_uses
from titan.u7.function_names import flavor_usecode
from titan.u7.placed_list import World, flavor_world
from titan.u7.text_list import _portrait_names
from titan.u7.usecode import _UCSYMTBL_MAGIC
from titan.u7.world import WorldQueryParams
from titan.u8.credits import decrypt_credit_text
from titan.u9.flx_writer import write_flx
from titan.u9.text_keys import KEY_SEPARATOR, key_bucket, key_crc
from titan.uw2.strings import GameStrings

COMMANDS = {
    "books": ("bookset", "--books"),
    "text": ("textset", "--texts"),
    "conversations": ("talkset", "--talks"),
    "scripts": ("scriptset", "--scripts"),
}
GAMES = ("u5laz", "u6", "se", "md", "uw1", "uw2", "u7bg", "u7si", "u8", "uo", "u9")


# -- titan.texts -----------------------------------------------------------------------------


def _read(index: int) -> Text:
    if index == 9:
        raise KeyError("page")
    return Text(
        (
            (Line("The Book of\nTruth"),),
            (
                Line("Hail.", "said", who="Ann"),
                Line("name", "asked", 1),
                Line("goes on", "does", 2, to=1),
            ),
        ),
        {"quality": 4},
    )


def _library() -> TextSet:
    entries = (TextEntry(4, "Truth: a book", "old"), TextEntry(9, "Torn"))
    return TextSet(entries, _read)


def test_a_text_as_a_whole() -> None:
    text = _library().read(4)
    assert text.plain == (
        f"The Book of\nTruth\n\n{PAGE_BREAK}\n\nAnn: Hail.\n    > name\n        [goes on]"
    )
    assert (
        Text(((Line("a", "offers"), Line("b", "when")),)).plain == "[answers: a]\n[b]"
    )
    # Of what is written over several lines, each is as deep.
    assert Text(((Line("a\n\nb", depth=1),),)).plain == "    a\n\n    b"


def test_a_set_of_texts() -> None:
    texts = _library()
    assert len(texts) == 2 and 4 in texts and 5 not in texts
    assert texts.entry(9).name == "Torn"
    with pytest.raises(IndexError):
        texts.read(5)
    with pytest.raises(InvalidDataError, match="text 9 is damaged"):
        texts.read(9)
    names = TextSet((TextEntry(1, "a sword"), TextEntry(2, "a shield")), short=True)
    assert names.read(2).plain == "a shield"


def test_looking_for_words() -> None:
    texts = _library()
    # Words can be on two lines; a damaged text is looked for by its name.
    assert [(hit.index, hit.excerpt) for hit in texts.find("book of  TRUTH")] == [
        (4, "The Book of Truth Hail. name goes on")
    ]
    assert [(hit.index, hit.excerpt) for hit in texts.find("torn")] == [(9, "Torn")]
    assert [hit.index for hit in texts.find("a book")] == [4]  # in its name
    assert list(texts.find("  ")) == [] and list(texts.find("no such")) == []
    long = TextSet(
        (TextEntry(1, "x"),),
        lambda index: Text(((Line("word " * 30 + "here " + "word " * 30 + "here"),),)),
    )
    [hit] = long.find("here")
    assert hit.count == 2
    assert hit.excerpt.startswith("...word") and hit.excerpt.endswith("word...")


def test_texts_as_files(tmp_path: Path) -> None:
    texts = _library()
    with pytest.raises(InvalidDataError):
        export_texts(texts, tmp_path / "strict")
    problems = []
    [path] = export_texts(
        texts,
        tmp_path / "out",
        report=lambda entry, error: problems.append(entry.index),
    )
    assert problems == [9] and path.name == "0004_Truth_a_book.txt"
    assert path.read_text(encoding="utf-8") == texts.read(4).plain + "\n"


def test_texts_as_tables(tmp_path: Path) -> None:
    texts = _library()
    rows = list(text_rows(texts, [4]))
    assert [(row["page"], row["line"], row["kind"], row["to"]) for row in rows] == [
        (1, 0, "", None), (2, 1, "said", None), (2, 2, "asked", None), (2, 3, "does", 1),
    ]  # fmt: skip
    path = tmp_path / "deep" / "table.csv"
    assert export_text_table(texts, path, [4, 4]) == 1
    with path.open(encoding="utf-8", newline="") as table:
        read = list(csv.DictReader(table))
    assert len(read) == 4 and read[1]["who"] == "Ann" and read[3]["to"] == "1"
    assert read[0]["text"] == "The Book of\nTruth"

    path = tmp_path / "table.json"
    assert export_text_table(texts, path, [4], json_format=True) == 1
    [found] = json.loads(path.read_text(encoding="utf-8"))
    assert found == json.loads(json.dumps(text_data(texts, [4])))[0]
    assert (found["number"], found["note"], found["details"]) == (
        4,
        "old",
        {"quality": 4},
    )
    assert found["pages"][1][0] == {
        "text": "Hail.", "kind": "said", "depth": 0, "who": "Ann", "to": None,
    }  # fmt: skip

    names = TextSet((TextEntry(1, "schön", "adjective"),), short=True)
    assert text_data(names, [1]) == [
        {"number": 1, "text": "schön", "note": "adjective"}
    ]
    export_text_table(names, path)
    assert path.read_text(encoding="utf-8").splitlines() == [
        "number,text,note", "1,schön,adjective",
    ]  # fmt: skip


# -- made-up installs ------------------------------------------------------------------------

BOOK = """
    push_eventid
    pushi 1
    cmpeq
    jne out
    push_itemref
    callis 20 1
    pop 0
    push_itemref
    pushi 1
    calli 85 2
    push 0
    pushi 2
    cmpeq
    jne out
    addsi "~The Tale~~Once upon a time...*The end."
    say
out:
    ret
"""


def _u7_texts(base: Path, config: dict, config_path: Path, si: bool) -> None:
    _u7_story(base, base / f"exult00{'si' if si else 'bg'}.sav", config, config_path)
    # The two games number the engine's functions apart.
    book, ann = BOOK, ANN
    if si:
        book = book.replace("callis 20 ", "callis 28 ").replace(
            "calli 85 ", "calli 106 "
        )
        ann = "    push_eventid\n    pushi 9\n    cmpeq" + ann.split("cmpeq", 1)[1]
        ann = ann.replace("calli 3 2", "pushi 0\n calli 3 3")
    shout = '    addsi "@Ale here!@"\n    say\n    ret'
    (base / "STATIC" / "USECODE").write_bytes(
        u7_function(BREAD, book)
        + u7_function(0x401, ann, (0x90A, 0x9FF))
        + u7_function(0x9FF, shout, takes=0)
    )


def _u8_texts(base: Path) -> None:
    pointer = b"\x6b\x40\x06"
    bark = pointer + u8_engine(0x49, 8) + b"\x65\x04\x6e\xf8"
    look = b"\x5a\0" + u8_text("The Art of Flame") + bark + b"\x79"
    use = (
        b"\x5a\0"
        + u8_text("Burn.*All of it.")
        + pointer
        + u8_engine(0x6E, 8)
        + b"\x50\x79"
    )
    devon = b"\x5a\0" + u8_text("I am Devon.") + bark + b"\x50\x79"
    names = bytes(4 + 13 * 10) + b"BOOK\0".ljust(13, b"\0")
    names = names.ljust(4 + 13 * 1025, b"\0") + b"DEVON".ljust(13, b"\0")
    classes: list[bytes] = [b""] * 1026
    classes[10], classes[1025] = u8_class({0: look, 1: use}), u8_class({1: devon})
    (base / "USECODE").mkdir(exist_ok=True)
    (base / "USECODE" / "EUSECODE.FLX").write_bytes(state_flex([b"", names, *classes]))
    plain = b"+Written by\n&\n}Ann\n+Drawn by\n}Bo\n"
    # What makes the file readable makes it unreadable again.
    hidden = decrypt_credit_text(plain).encode("latin-1")
    assert decrypt_credit_text(hidden) == plain.decode()
    (base / "STATIC" / "ECREDITS.DAT").write_bytes(hidden)


def _u9_texts(base: Path) -> None:
    static = base / "static"
    said = {
        0: _marker("\\u9\\Source\\Usecode\\ConvoLib\\MiscNPC\\OldAnn.cpp"),
        1: _string("Who art thou?"),
        2: _string("I am Ann."),
        3: _string("I met Ann."),
        4: _string("Nobody knows who says this."),
        5: _marker("\\u9\\Source\\Usecode\\ConvoLib\\Minoc\\Minoc.cpp"),
    }
    write_flx(static / "text.flx", said, count=8)
    write_flx(static / "misctext.flx", {2: _string("The gate is locked.")}, count=4)
    book = _u9_book("1: The Tale", "`f2Once\r\n`f1upon a time")
    write_flx(static / "BOOKS-EN.FLX", {0: book}, count=4)
    write_flx(static / "BOOKS-DE.FLX", {0: _u9_book("1: Die Sage", "Es war")}, count=4)
    keys = {1: "Avatar : Who art thou?", 2: "Ann : I am Ann.", 3: "UI : I met Ann."}
    buckets: list[bytes] = [b""] * 7
    for index, key in keys.items():
        assert KEY_SEPARATOR in key
        bucket = key_bucket(key.encode(), len(buckets))
        buckets[bucket] += struct.pack("<3I", bucket, key_crc(key.encode()), index)
    (static / "text.dat").write_bytes(
        struct.pack("<i", len(buckets))
        + b"".join(struct.pack("<I", len(b) // 12) + b for b in buckets)
    )


def _uo_texts(base: Path) -> None:
    entries = {500000: "Hail, ~1_NAME~", 500001: ""}
    data = cliloc(entries)
    (base / "Cliloc.enu").write_bytes(data)
    (base / "Cliloc.deu").write_bytes(data.replace(b"Hail", b"Heil"))
    (base / "tiledata.mul").write_bytes(
        _tiledata({3: ("grass", 1)}, {4: "deck%s% of cards"})
    )
    words = b"".join(
        struct.pack(">HH", number, len(text)) + text
        for number, text in ((7, b"*vendor*"), (7, b"*seller*"), (8, b"*bank*"))
    )
    (base / "speech.mul").write_bytes(words)
    names = (b"\1Alchemy\0", b"\0Anatomy\0")
    (base / "Skills.mul").write_bytes(b"".join(names))
    (base / "Skills.idx").write_bytes(
        struct.pack("<3I", 0, len(names[0]), 0)
        + struct.pack("<3I", len(names[0]), len(names[1]), 0)
    )


def _texts_install(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with something to read in it."""
    base = workspace / "game"
    if game_id == "u5laz":
        import tomli_w

        monkeypatch.setattr(_stores, "drives", lambda: [])
        monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
        lore = 'SetString( "varLoreBookTitle", "The \\"Tale\\"" );\n'
        lore += 'stringTool.Append( varContent$, "Once\\n\\nupon" );\n'
        lore += 'stringTool.Append( varContent$, " a time." );\n'
        scripts = {
            "world/global/lorebooks/lore_laz-tale.skrit": lore,
            "world/global/conversations/conversation_ann_npc.skrit": LAZARUS,
            "world/global/conversations/convo_guard.skrit": "void old$() { }",
        }
        templates = '[t:template,n:ann_npc] { [common] { screen_name = "Ann"; } }\n'
        templates += '[t:template,n:ale] { [common] { screen_name = "Ale"; } }\n'
        told = {name: text.encode() for name, text in scripts.items()}
        lazarus = _lazarus(workspace, templates, art=told)
        krug = '[t:template,n:krug] { [common] { screen_name = "Krug"; } }'
        theirs = {
            "world/contentdb/templates/regular/krug.gas": krug.encode(),
            "world/global/skrits/walk.skrit": b"void Walk$() { }",
        }
        make_tank(base / GAME_FILES["logic"][0], theirs)
        config_path = workspace / "titan.toml"
        config_path.write_text(tomli_w.dumps({game_id: lazarus}), encoding="utf-8")
        config = _config.load_config(str(config_path))
        return config_path, config, _meta.list_flavors(game_id, config)[0]
    if game_id == "uo":
        config_path, config, flavor = _placed_install(game_id, workspace, monkeypatch)
        _uo_texts(base)
        return config_path, config, flavor
    config_path, config, flavor = _install(game_id, workspace, monkeypatch)
    names = _make_records([(4, "loa/f\\ves of bread"), (9, "sword")])
    if game_id == "u6":
        (base / "BOOK.DAT").write_bytes(_make_book_dat(["<[E> tale*The &end.", ""]))
        (base / "LOOK.LZD").write_bytes(_lzw(names))
        from tests.test_archives import _library as library

        (base / "CONVERSE.A").write_bytes(library({0: _conversation()}, sized=False))
    elif game_id == "md":
        folder = base / "MARTIAN"
        (folder / "MDTEXT.LZC").write_bytes(martian_library([b"&A tale&\0"]))
        (folder / "SCENETXT.LZC").write_bytes(martian_library([b"Once^upon a time\0"]))
        (folder / "LOOK.LZC").write_bytes(resource_library(names))
        talk: list[bytes | None] = [None] * 5
        (folder / "TALK.LZC").write_bytes(martian_library([*talk, _conversation()]))
    elif game_id == "se":
        folder = engine_folder(base, game_id)
        scene = [b"Once^upon\0", b"*END*\0", b"~a time.&\0".replace(b"~", b'"'), None]
        (folder / "MIDGAME4.LZC").write_bytes(martian_library([*scene]))
        (folder / "LOOK.LZC").write_bytes(resource_library(names))
        talks = [*[None] * (5 - FIRST_TALK[game_id]), _conversation()]
        (folder / "TALK.LZC").write_bytes(martian_library(talks))
    elif game_id in ("uw1", "uw2"):
        things = [""] * 512
        things[KEY], things[SACK] = "a_key", "a_sack&sacks"
        blocks = {
            1: ["Hail!"], 3: ["The Tale\n\nOnce upon a time"], 4: things, 8: ["Rest in peace"],
            7: ["?"] * 17 + ["Shak"], 0x0C00: ["_._._.", "The end"], 0x0E01: [*SHAK_SAYS],
        }  # fmt: skip
        monkeypatch.setattr(
            "titan._uw_texts.GameStrings.from_file", lambda path: GameStrings(blocks)
        )
        pack = _uw2_ark if game_id == "uw2" else _uw1_ark
        ark = pack({0: b"", 1: _shak_program(), 256: _shak_program()})
        (base / "DATA" / "CNV.ARK").write_bytes(ark)
    elif game_id in ("u7bg", "u7si"):
        _u7_texts(base, config, config_path, game_id == "u7si")
    elif game_id == "u8":
        _u8_texts(base / "ENGLISH")
    elif game_id == "u9":
        _u9_story(base)
        _u9_texts(base)
    return config_path, config, flavor


def _open(
    game_id: str, config: dict, flavor: _meta.Flavor
) -> dict[tuple[str, str], TextSet]:
    return {(i.subject, i.key): i.open() for i in _meta.list_texts(flavor, config)}


BOOKS = {
    "u5laz": "Once\n\nupon a time.",
    "u6": f"THE tale\n\n{PAGE_BREAK}\n\nThe end.",
    "md": '"A tale"',
    "uw1": "The Tale\n\nOnce upon a time",
    "uw2": "The Tale\n\nOnce upon a time",
    "u7bg": f"The Tale\n\nOnce upon a time...\n\n{PAGE_BREAK}\n\nThe end.",
    "u7si": f"The Tale\n\nOnce upon a time...\n\n{PAGE_BREAK}\n\nThe end.",
    "u8": "Burn.\nAll of it.",
    "u9": "Once\nupon a time",
}
_IOLO = (5, "Iolo", "a bard.")
_NOBODY = (256, "Conversation 256", "those of the kind without a name")
_UW = {
    "books:books": [(0, "The Tale Once upon a time", "")],
    "books:signs": [(0, "Rest in peace", "")],
    "text:objects": [(128, "a sack", "plural: sacks"), (256, "a key", "")],
    "text:messages": [(0, "Hail!", "")],
    "text:talk": [*((n, "?", "") for n in range(17)), (17, "Shak", "")],
    "text:scenes": [(3072, "... The end", "")],
    "conversations:people": [(1, "Shak", ""), _NOBODY],
    "scripts:people": [(1, "Shak", ""), _NOBODY],
}
_U7 = {
    "books:books": [(2, "The Tale Once upon a time... The end.", "")],
    "conversations:people": [(0x401, "Ann", "")],
    "scripts:usecode": [
        (BREAD, "bread", "for all that look like it"), (0x401, "Ann", ""),
        (0x9FF, "Function 09FF", "called by Ann"),
    ],
    "text:objects": [
        (WALL, "wall", ""), (275, "path", ""), (BREAD, "bread", ""), (522, "chest", ""),
        (529, "slime", ""), (644, "gold coin", "/gold coin//s"),
    ],
}  # fmt: skip
_LOOK = [
    (4, "loaf of bread", "tiles 0 to 4, plural: loaves of bread"),
    (9, "sword", "tiles 5 to 9"),
]
_GLOBAL = "world/global"
WRITTEN: dict[str, dict[str, list[tuple[int, str, str]]]] = {
    "u5laz": {
        "books:books": [(0, 'The "Tale"', "")],
        "text:objects": [(0, "Ale", "ale"), (1, "Ann", "ann_npc")],
        "text:dungeon-siege": [(2, "Krug", "krug")],
        "conversations:people": [(0, "Ann", "ann_npc")],
        "scripts:skrit": [
            (0, "conversation_ann_npc", f"{_GLOBAL}/conversations"),
            (1, "convo_guard", f"{_GLOBAL}/conversations"),
            (2, "lore_laz-tale", f"{_GLOBAL}/lorebooks"),
        ],
        "scripts:dungeon-siege": [(3, "walk", f"{_GLOBAL}/skrits")],
    },
    "u6": {
        "books:books": [(0, "THE tale The end.", "")],
        "text:objects": _LOOK,
        "conversations:people": [_IOLO],
    },
    "md": {
        "books:books": [(0, '"A tale"', "")],
        "text:objects": _LOOK,
        "text:scenes": [(0, "Once upon a time", "")],
        "conversations:people": [_IOLO],
    },
    "se": {
        "text:objects": _LOOK,
        "text:scenes": [(4, "The great drum", "")],
        "conversations:people": [_IOLO],
    },
    "uw1": _UW,
    "uw2": _UW,
    "u7bg": _U7,
    "u7si": _U7,
    "u8": {
        "books:books": [(0, "The Art of Flame", "")],
        "text:objects": [(10, "The Art of Flame", "class BOOK")],
        "conversations:people": [(1025, "Devon", "")],
        "scripts:usecode": [(10, "Book", "for all that look like it"), (1025, "Devon", "")],
        "text:credits": [(0, "Written by", ""), (1, "Drawn by", "")],
    },
    "uo": {
        "text:messages": [(500000, "Hail, ~1_NAME~", "")],
        "text:objects": [(4, "deck of cards", "")],
        "text:ground": [(3, "grass", "")],
        "text:skills": [(0, "Alchemy", "has a button"), (1, "Anatomy", "")],
        "text:words": [(7, "vendor, seller", ""), (8, "bank", "")],
        "text:messages-deu": [(500000, "Heil, ~1_NAME~", "")],
    },
    "u9": {
        "books:books": [(1, "The Tale", "")],
        "books:books-de": [(1, "Die Sage", "")],
        "text:messages": [(2, "The gate is locked.", "")],
        "text:objects": [(1, "chest", ""), (2, "apple", ""), (3, "lever", ""), (4, "oak", "")],
        "conversations:people": [(0, "Old Ann", "Misc NPC")],
        "scripts:triggers": [
            (2, "lever", "write shared datum"), (3, "lever", ""),
            (5, "Trigger 5", "write shared datum"),
        ],
    },
}  # fmt: skip


@pytest.mark.parametrize("game_id", GAMES)
def test_what_is_written_in_a_game(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _texts_install(game_id, workspace, monkeypatch)
    game = _meta.get_game(game_id)
    infos = _meta.list_texts(flavor, config)
    assert game is not None and {i.subject for i in infos} == set(game.text_subjects)
    found = {}
    for info in infos:
        texts = info.open()
        long = info.subject != "text" or info.key in ("scenes", "credits")
        assert texts.short != long, info.key
        rows = [(entry.index, entry.name, entry.note) for entry in texts.entries]
        if rows:
            found[f"{info.subject}:{info.key}"] = rows
    assert found == WRITTEN[game_id]
    keys = [(info.subject, info.key) for info in infos]
    assert len(set(keys)) == len({(i.subject, i.title) for i in infos}) == len(keys)


@pytest.mark.parametrize("game_id", BOOKS)
def test_a_book_as_one_reads_it(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _texts_install(game_id, workspace, monkeypatch)
    books = _open(game_id, config, flavor)["books", "books"]
    assert books.read(books.entries[0].index).plain == BOOKS[game_id]


def test_what_the_texts_say_of_themselves(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _texts_install("u9", workspace, monkeypatch)
    sets = _open("u9", config, flavor)
    ann = sets["conversations", "people"].read(0)
    assert ann.plain.splitlines() == [
        "Avatar: Who art thou?", "Ann: I am Ann.", "Journal: I met Ann.",
        "Nobody knows who says this.",
    ]  # fmt: skip
    assert dict(ann.details) == {"in": "Misc NPC", "order": "as the game stores them"}
    lever = sets["scripts", "triggers"].read(2)
    assert lever.plain == "write shared datum: flag 2 = 1"
    assert dict(lever.details) == {"run_by": "lever (Britannia)"}


# -- the commands ----------------------------------------------------------------------------


def test_every_game_has_the_commands() -> None:
    assert {game.id for game in _meta.GAMES if game.texts} == {"akalabeth", *GAMES}
    root = typer.main.get_command(app)
    for subject, (start, option) in COMMANDS.items():
        for game in _meta.GAMES:
            commands = root.commands[game.cli_group].commands  # type: ignore[attr-defined]
            path = _meta.text_command(game.id, subject)
            assert (path is None) != (f"{start}-export" in commands), game.id
            assert (path is None) != _meta.has_texts(game.id, subject)
            if path is None:
                continue
            assert path == (game.cli_group, f"{start}-export")
            for name in ("list", "export"):
                params = {p.name: p for p in commands[f"{start}-{name}"].params}
                more = {"output"} if name == "export" else {"find"}
                more |= {"game", "mod"} if game.game_option else set()
                assert set(params) - {"help"} == {
                    "text_set", "numbers", "output_format",
                } | more, (game.id, subject)  # fmt: skip
                assert params["numbers"].opts == [option]
                info = _meta.command_meta(game.cli_group, f"{start}-{name}")
                assert info is not None and info.subject == subject
                assert info.action == ("view" if name == "list" else name)
                assert info.params["output_format"] == "format"
                if name == "export":
                    kind = "output-file" if subject == "text" else "output-dir"
                    assert info.params["output"] == kind


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_it(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, texts' numbers in ``numbers``."""
    config_path, config, flavor = _texts_install(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    monkeypatch.setattr("titan._cli_texts.flavor_for", lambda game, mod: flavor)
    for info in _meta.list_texts(flavor, config):
        texts = info.open()
        if not texts.entries:
            continue
        last = texts.entries[-1].index
        path = _meta.text_command(game_id, info.subject)
        assert path is not None and info.args["numbers"] == ""
        command = [*path, info.args["text_set"], *_options(game_id)]
        option = [COMMANDS[info.subject][1], f"{last}"]
        result = _run(config_path, *command, *option, "--format", "json")
        assert result.exit_code == 0, result.output
        file = json.loads(results.read_text(encoding="utf-8"))["outputs"][-1]
        assert Path(file).name == f"{info.key}.json"
        rows = json.loads(Path(file).read_text(encoding="utf-8"))
        assert rows == json.loads(json.dumps(text_data(texts, [last])))
        if info.subject == "text":
            continue
        result = _run(config_path, *command)
        assert result.exit_code == 0, result.output
        files = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        files = [file for file in files if file.endswith(".txt")]
        assert len(files) == len(texts), files
        written = Path(files[-1]).read_text(encoding="utf-8")
        assert written == texts.read(last).plain + "\n"


def test_the_lists_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _texts_install("u7bg", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_texts.flavor_for", lambda game, mod: flavor)

    def shown(*argv: str, code: int = 0) -> str:
        result = _run(config, "u7", *argv, "--game", "bg")
        assert result.exit_code == code, result.output
        return result.output

    assert shown("bookset-list").splitlines()[:2] == [
        "Set      Holds", "books    Books; USECODE",
    ]  # fmt: skip
    [people] = json.loads(shown("talkset-list", "--format", "json"))
    assert people == {"key": "people", "title": "Conversations", "notes": ["USECODE"]}
    text = shown("textset-list", "names of things")
    assert "Names of things \N{EM DASH} 6 names" in text and "    377  bread\n" in text
    assert shown("textset-list", "objects", "--texts", "377,378") == "    377  bread\n"

    text = shown("bookset-list", "books", "--books", "2")
    assert text.startswith("Book 2: The Tale Once upon a time")
    assert "  quality: 2\n" in text and text.endswith("The end.\n")
    book = json.loads(
        shown("bookset-list", "books", "--books", "2", "--format", "json")
    )
    assert [row["text"] for row in book["texts"][0]["pages"][1]] == ["The end."]
    listed = json.loads(shown("bookset-list", "books", "--format", "json"))["texts"]
    assert listed == [
        {"number": 2, "name": "The Tale Once upon a time... The end.", "note": ""}
    ]


def test_looking_for_words_in_a_game(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _texts_install("uw1", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_texts.flavor_for", lambda game, mod: flavor)

    def shown(*argv: str, code: int = 0) -> str:
        result = _run(config, "uw1", *argv)
        assert result.exit_code == code, result.output
        return result.output

    text = shown("textset-list", "--find", "HAIL")
    assert text == "messages     0  Hail!\nFound in 1 text.\n"
    text = shown("talkset-list", "people", "--find", "farewell")
    assert "    1  Shak: ..." in text and text.endswith("Found in 2 conversations.\n")
    [hit] = json.loads(shown("bookset-list", "--find", "peace", "--format", "json"))
    assert hit == {
        "set": "signs", "number": 0, "name": "Rest in peace", "excerpt": "Rest in peace",
        "count": 1,
    }  # fmt: skip
    assert "None of the scripts has 'dragons'" in shown(
        "scriptset-list", "--find", "dragons"
    )


def test_what_isnt_there(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _, flavor = _texts_install("u6", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_texts.flavor_for", lambda game, mod: flavor)
    for argv, why in {
        ("bookset-list", "signs"): "no set called 'signs' (there is books)",
        ("bookset-list", "--books", "0"): "say which set the numbers are from",
        ("bookset-export", "books", "--books", "7"): "there is no book 7",
        ("talkset-list", "people", "--talks", "x"): "--talks",
    }.items():
        result = _run(config, "u6", *argv)
        said = " ".join(result.output.replace("\u2502", " ").split())
        assert result.exit_code == 2 and why in said, said
    (workspace / "game" / "BOOK.DAT").unlink()
    assert _run(config, "u6", "bookset-list").output.split() == ["Set", "Holds"]
    result = _run(config, "u6", "bookset-export", "books")
    assert result.exit_code == 78 and "books and signs weren't found" in result.output


def test_a_mods_texts_go_into_a_folder_of_their_own(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _texts_install("u7bg", workspace, monkeypatch)
    modded = replace(flavor, args={**flavor.args, "mod": "keys"})
    monkeypatch.setattr("titan._cli_texts.flavor_for", lambda game, mod: modded)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    for command, inside in {
        ("bookset-export", "books"): "bookset-export/bg/keys/books",
        ("textset-export", "objects"): "textset-export/bg/keys",
    }.items():
        result = _run(config, "u7", *command, "--game", "bg", "--mod", "keys")
        assert result.exit_code == 0, result.output
        file = json.loads(results.read_text(encoding="utf-8"))["outputs"][-1]
        assert Path(file).parent.as_posix().endswith(inside)


def _modded(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[dict, _meta.Flavor, _meta.Flavor, Path]:
    """The Black Gate, a mod of it, and the empty folder for the mod's files. Bob talks too."""
    _, config, base = _texts_install("u7bg", workspace, monkeypatch)
    static = workspace / "game" / "STATIC" / "USECODE"
    bob = u7_function(0x402, ANN, (0x90A, 0x9FF))
    static.write_bytes(static.read_bytes() + bob)
    patch = workspace / "game" / "mods" / "keys" / "patch"
    patch.mkdir(parents=True)
    mod = _meta.ModInfo("keys", "Keys", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    args = {**base.args, "mod": "keys"}
    modded = replace(base, key="mod:keys", kind="mod", engine="exult", args=args)
    return config, base, modded, patch


def _listed(
    flavor: _meta.Flavor, config: dict, subject: str
) -> dict[str, tuple[str, list[int]]]:
    return {
        info.key: (info.title, [entry.index for entry in info.open().entries])
        for info in _meta.list_texts(flavor, config, subject=subject)
    }


def test_a_mods_conversations_and_scripts_are_apart_from_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, base, modded, patch = _modded(workspace, monkeypatch)
    talks = {"people": ("Conversations", [0x401, 0x402])}
    scripts = {"usecode": ("Usecode", [BREAD, 0x401, 0x402, 0x9FF])}
    # A mod without scripts of its own has the game's.
    for flavor in (base, modded):
        assert _listed(flavor, config, "conversations") == talks
        assert _listed(flavor, config, "scripts") == scripts
    changed = ANN.replace("Hail, stranger", "Hail, friend")
    (patch / "usecode").write_bytes(
        u7_function(0x401, changed, (0x90A, 0x9FF))
        + u7_function(0x403, ANN, (0x90A, 0x9FF))
    )
    assert _listed(modded, config, "conversations") == {
        "people": ("Conversations", [0x401, 0x403]),
        "unchanged": ("From The Black Gate", [0x402]),
    }
    assert _listed(modded, config, "scripts") == {
        "usecode": ("Usecode", [0x401, 0x403]),
        "unchanged": ("From The Black Gate", [BREAD, 0x402, 0x9FF]),
    }
    assert _listed(base, config, "conversations") == talks
    own, left = _meta.list_texts(modded, config, subject="conversations")
    assert own.path == patch / "usecode"
    assert left.path == workspace / "game" / "STATIC" / "USECODE"
    assert "Hail, friend" in own.open().read(0x401).plain
    # An Exult game is all its own.
    game = replace(modded, kind="exult-game")
    assert _listed(game, config, "conversations") == {
        "people": ("Conversations", [0x401, 0x402, 0x403])
    }


def test_a_mods_books_are_apart_from_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, base, modded, patch = _modded(workspace, monkeypatch)
    games = _listed(base, config, "books")
    assert games["books"] == ("Books", [2]) and len(games) == 5
    more = """out:
        push 0
        pushi 3
        cmpeq
        jne end
        addsi "Mine."
        say
    end:
        ret"""
    (patch / "usecode").write_bytes(
        u7_function(BREAD, BOOK.replace("out:\n    ret", more))
    )
    # The mod's function has the game's book too. Of signs and the like it has none.
    assert _listed(modded, config, "books") == {
        "books": ("Books", [3]),
        "unchanged": ("From The Black Gate", [2]),
    }
    own, left = _meta.list_texts(modded, config, subject="books")
    assert own.open().read(3).plain == "Mine." and "Changed by the mod" in own.notes
    assert [entry.note for entry in left.open().entries] == ["book"]
    # A mod that writes nothing has the game's.
    (patch / "usecode").write_bytes(u7_function(BREAD, BOOK) + u7_function(0x403, ANN))
    assert _listed(modded, config, "books") == games
    assert {info.path for info in _meta.list_texts(modded, config, "books")} == {
        workspace / "game" / "STATIC" / "USECODE"
    }


def test_a_mods_damaged_scripts_dont_hide_its_other_texts(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, modded, patch = _modded(workspace, monkeypatch)
    (patch / "usecode").write_bytes(_UCSYMTBL_MAGIC + b"\xff" * 8)
    sets = _meta.list_texts(modded, config)
    assert [info.key for info in sets if info.subject == "conversations"] == ["people"]
    for info in sets:
        if info.subject == "text":
            info.open()
        else:
            with pytest.raises(InvalidDataError):
                info.open()


def test_who_calls_a_few_functions(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The quick way finds what reading all of the scripts does."""
    _, config, flavor = _texts_install("u7bg", workspace, monkeypatch)
    world = flavor_world(flavor, config)
    assert world is not None
    usecode = flavor_usecode(world)
    callers = find_flag_uses(usecode)[1]
    assert callers[0x9FF] == {0x401}
    for functions in ([0x9FF], [0x90A, 0x9FF], [BREAD], list(callers)):
        assert find_callers(usecode, functions) == {
            number: callers[number] for number in functions if number in callers
        }


def test_a_mods_own_portraits_have_no_names(tmp_path: Path) -> None:
    folder = str(tmp_path)

    def named(custom: bool = False) -> tuple[bool, bool]:
        params = WorldQueryParams(folder, game="bg", custom_game=custom)
        target = ArchiveTarget("a mod", tmp_path, tmp_path)
        names = _portrait_names(World(target, tmp_path, tmp_path, None, params))
        return 277 in names, 286 in names

    assert named() == (True, True)
    assert named(custom=True) == (False, False)  # it has none of the game's pictures
    _flex(tmp_path / "faces.vga", {5: b"a person", 286: b"somebody else"})
    assert named() == (True, False)
    (tmp_path / "faces.vga").write_bytes(b"no pictures")
    assert named() == (False, False)


# -- files that are missing or damaged -------------------------------------------------------


@pytest.mark.parametrize(
    ("game_id", "gone", "missing"),
    [
        ("u6", "CONVERSE.A", {"conversations"}),
        ("md", "MARTIAN/MDPAL", {"books", "text", "conversations"}),
        ("md", "MARTIAN/MDTEXT.LZC", {"books"}),
        ("se", "SAVAGE/TALK.LZC", {"conversations"}),
        ("se", "SAVAGE/SEPAL", {"text", "conversations"}),
        ("uw1", "DATA/CNV.ARK", {"conversations", "scripts"}),
        ("uw2", "DATA/STRINGS.PAK", {"books", "text", "conversations", "scripts"}),
        ("u7bg", "STATIC/USECODE", {"books", "conversations", "scripts"}),
        ("u8", "ENGLISH/USECODE/EUSECODE.FLX", {"books", "conversations", "scripts"}),
        ("u9", "static/text.flx", {"conversations"}),
        ("u9", "static/TRIGGERS.FLX", {"scripts"}),
    ],
)
def test_what_is_listed_without_a_file(
    game_id: str, gone: str, missing: set[str], workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _, config, flavor = _texts_install(game_id, workspace, monkeypatch)
    before = {info.subject for info in _meta.list_texts(flavor, config)}
    (workspace / "game" / gone).unlink()
    after = {info.subject for info in _meta.list_texts(flavor, config)}
    assert before - after == missing


@pytest.mark.parametrize(
    ("game_id", "damaged", "sets"),
    [
        ("u6", "CONVERSE.A", {"conversations:people"}),
        ("md", "MARTIAN/MDTEXT.LZC", {"books:books"}),
        ("se", "SAVAGE/MIDGAME4.LZC", {"text:scenes"}),
        ("uw1", "DATA/CNV.ARK", {"conversations:people", "scripts:people"}),
        ("u8", "ENGLISH/USECODE/EUSECODE.FLX", {"books:books", "scripts:usecode"}),
        ("uo", "Cliloc.enu", {"text:messages"}),
        ("u9", "static/TRIGGERS.FLX", {"scripts:triggers"}),
    ],
)
def test_a_damaged_file_stops_only_its_own_sets(
    game_id: str, damaged: str, sets: set[str], workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _, config, flavor = _texts_install(game_id, workspace, monkeypatch)
    (workspace / "game" / damaged).write_bytes(b"\x07\x01\xff")
    failed = set()
    for info in _meta.list_texts(flavor, config):
        try:
            info.open()
        except (TitanError, OSError):
            failed.add(f"{info.subject}:{info.key}")
    assert sets <= failed, failed
