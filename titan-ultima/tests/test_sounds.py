"""Numbered sounds and songs (titan.audio), each game's sets of them
(titan._meta.list_sounds) and the commands every game has for them."""

from __future__ import annotations

import csv
import io
import json
import struct
import wave
from pathlib import Path

import pytest
import typer.main
from typer.testing import CliRunner

from tests.md_fixtures import martian_library
from tests.moving_fixtures import u7_scenes
from tests.test_dungeon_siege import make_tank
from tests.test_midi import FIRST, SECOND, VOICES, midi, notes, programs, xmidi
from tests.test_palette_list import _configured as _palette_install
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import _lzw, _mul, _u7_file
from tests.test_u5_lazarus import make_game, make_lazarus
from tests.test_u8_cli import _build_flx
from tests.test_u9_sound import _build_record
from tests.test_uo_map import _uop
from titan import _config, _meta, _results, _stores
from titan.audio import (
    Sound,
    SoundFile,
    SoundSet,
    export_sounds,
    file_name,
    file_seconds,
    wav_file,
)
from titan.cli import app
from titan.errors import InvalidDataError
from titan.midi import Song, gm_program
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.u7.scene_parts import RECORDING, read_scene_parts
from titan.u7.shape_archive import find_archive
from titan.u7.sound import VocDecoder
from titan.u9.flx_writer import write_flx
from titan.uw2.strings import GameStrings

GAMES = ["u5laz", "u6", "se", "md", "uw1", "u7bg", "u7si", "uw2", "u8", "uo", "u9"]
WITHOUT_SOUNDS = ("u6", "md", "se")

RATE = 8000
WAV = wav_file(b"\x80" * 4000, RATE).data
"""Half a second."""


def _voc(samples: int = 4000) -> bytes:
    """A Creative Voice file of 8,000 samples a second."""
    block = bytes([256 - 125, 0]) + b"\x80" * samples
    head = b"Creative Voice File\x1a".ljust(26, b"\0")
    return head + b"\x01" + len(block).to_bytes(3, "little") + block + b"\0"


def _mp3(size: int = 16000) -> bytes:
    """A second at 128 kbit/s, by its first frame."""
    return b"\xff\xfb\x90\x00".ljust(size, b"\0")


def _ogg(seconds: float) -> bytes:
    page = b"OggS" + bytes(2)
    first = page + bytes(20) + b"\x01vorbis" + bytes(5) + struct.pack("<I", RATE)
    return first + bytes(40) + page + struct.pack("<q", int(seconds * RATE)) + bytes(12)


def _sonarc(samples: int = 4000) -> bytes:
    """An Ultima VIII sound whose only frame is silence: it can't be read."""
    head = struct.pack("<IH", samples, RATE).ljust(0x20, b"\0")
    return head + struct.pack("<2H", 24, samples) + bytes(20)


SONG = midi(b"\0\xc1\x58\0\x91\x3c\x40\x83\x60\x81\x3c\0\0\xff\x2f\0")
"""A trumpet of the MT-32 for half a second."""
TITLED = midi(b"\0\xff\x03\x093.21 Dawn\0\x91\x3c\x40\x83\x60\xff\x2f\0")


# -- titan.audio -----------------------------------------------------------------------------


def _made_up() -> SoundSet:
    """A bow, a nameless song and one that is damaged."""

    def read(index: int, gm: bool) -> SoundFile:
        if index == 12:
            raise struct.error("too short")
        return (
            SoundFile(b"gm" if gm else b"mt", "mid")
            if index == 7
            else wav_file(b"\0", 1)
        )

    sounds = [Sound(3, "Bow, drawn", 1.0, "mine"), Sound(7), Sound(12, "broken")]
    return SoundSet(sounds, read)


def test_a_set_knows_its_sounds() -> None:
    sounds = _made_up()
    assert len(sounds) == 3 and 7 in sounds and 4 not in sounds
    assert sounds.sound(3).name == "Bow, drawn"
    assert (sounds.read(7).data, sounds.read(7, gm=True).data) == (b"mt", b"gm")
    for call in (sounds.sound, sounds.read):
        with pytest.raises(IndexError, match="no sound 4"):
            call(4)
    with pytest.raises(InvalidDataError, match="sound 12 is damaged"):
        sounds.read(12)


def test_export_writes_files_and_a_table_of_them(tmp_path: Path) -> None:
    damaged = []
    files = export_sounds(
        _made_up(), tmp_path / "out", report=lambda s, error: damaged.append(s.index)
    )
    assert [file.name for file in files] == [
        "0003_Bow_drawn.wav",
        "0007.mid",
        "sounds.csv",
    ]
    assert damaged == [12]
    with files[-1].open(encoding="utf-8", newline="") as stream:
        rows = [tuple(row.values()) for row in csv.DictReader(stream)]
    assert rows == [
        ("0003_Bow_drawn.wav", "3", "Bow, drawn", "1.00", "mine"),
        ("0007.mid", "7", "", "", ""),
    ]
    [song, _table] = export_sounds(_made_up(), tmp_path / "gm", [7], gm=True)
    assert song.read_bytes() == b"gm"
    with pytest.raises(IndexError):
        export_sounds(_made_up(), tmp_path, [4])
    with pytest.raises(InvalidDataError):
        export_sounds(_made_up(), tmp_path, [12])


@pytest.mark.parametrize(
    "name, expected",
    [
        ("", "0003"),
        ("Bow Twang", "0003_Bow_Twang"),
        ("What? \"I'll\" - /go\\..", "0003_What_Ill_-_go"),
        ("Caf\u00e9 \u4e2d", "0003_Cafe"),
        ("I have given so much and asked only for the devotion", "0003_I_have_given_so_much_and_asked_only_for"),
        ("x" * 60, "0003_" + "x" * 40),
    ],
)  # fmt: skip
def test_files_are_called_after_the_sounds(name: str, expected: str) -> None:
    assert file_name(Sound(3, name)) == expected
    assert file_name(Sound(3), digits=5) == "00003"


def test_how_long_a_file_lasts(tmp_path: Path) -> None:
    """From its headers alone, on disk or not."""
    tag = bytearray(_mp3())
    tag[36:48] = b"Xing" + struct.pack(">2I", 1, 100)  # frames of 1152 samples
    id3 = b"ID3\x03\0\0\0\0\x01\x00" + b"\xff\xfb\x90\0".ljust(128, b"\0")
    stereo = wav_file(bytes(8000), 1000, channels=2, width=2).data
    for data, extension, seconds in (
        (WAV, "wav", 0.5),
        (stereo, "wav", 2),
        (_mp3(), "mp3", 1),
        (bytes(tag), "mp3", 100 * 1152 / 44100),
        (id3 + _mp3(), "mp3", 1),
        (b"\xff\xf3\x40\x00".ljust(8000, b"\0"), "mp3", 2),  # MPEG 2, 32 kbit/s
        (_ogg(2.5), "ogg", 2.5),
        (SONG, "mid", 0.5),
        (b"", "wav", None),
        (b"RIFF1234WAVE", "wav", None),
        (b"MThd", "mid", None),
        (bytes(50), "mp3", None),
        (b"OggS", "ogg", None),
        (b"", "txt", None),
    ):
        path = tmp_path / f"sound.{extension}"
        path.write_bytes(data)
        for found in (file_seconds(SoundFile(data, extension)), file_seconds(path)):
            assert found == (
                None if seconds is None else pytest.approx(seconds, abs=0.01)
            )


# -- made-up installs --------------------------------------------------------------------------


def _timbres(*sounds: tuple[int, int, bytes]) -> bytes:
    """A library of the AIL drivers: program, bank and name of each."""
    table, body = b"", b""
    for program, bank, name in sounds:
        table += struct.pack("<BBI", program, bank, 6 * len(sounds) + 2 + len(body))
        body += struct.pack("<H", 12) + name.ljust(10, b"\0")
    return table + b"\0\xff" + body


def _exult(workspace: Path, static: Path) -> Path:
    """Exult's data folder with recordings, and the game's names for its effects."""
    data = workspace / "exult"
    (data / "music").mkdir(parents=True)
    for name in ("exult_bg.flx", "exult_si.flx"):
        _u7_file(data / name, {0: b"x"})
    if (static / "XMIDI.MT").exists():
        effect = xmidi(FIRST)
        at = effect.index(b"EVNT")
        effects = {1: effect[:at] + b"TIMB\0\0\0\4\1\0\x1d\x3f" + effect[at:]}
        packs, songs = ("sqsfxsi.flx", "jmsisfx.flx"), ("si02", "endcr01", "04bg")
    else:
        effects = {1: b"Bow Twang ".ljust(246, b"\1")}
        packs, songs = (
            ("sqsfxbg.flx", "jmsfx.flx"),
            ("04bg", "end01bg", "si02", "exult"),
        )
    _u7_file(static / "MT32SFX.DAT", effects)
    for name in packs:
        _u7_file(data / name, {1: WAV, 4: WAV})
    for name in songs:
        (data / "music" / f"{name}.ogg").write_bytes(_ogg(3))
    return data


def _tanks(workspace: Path) -> dict:
    game = make_game(workspace / "game")
    folder = make_lazarus(workspace / "lazarus") / "resources"
    sound = "sound/"
    make_tank(
        game / GAME_FILES["sound"][0],
        {
            sound + "effects/s_e_bow.wav": WAV,
            sound + "effects/s_e_hit.wav": WAV,
            sound + "effects/readme.txt": b"no sound",
            sound + "music/s_m_dawn.mp3": _mp3(),
        },
    )
    make_tank(game / GAME_FILES["voices"][0], {sound + "voices/s_v_hello.mp3": _mp3()})
    for name in ("britannia_sound", "lazarus_sound"):
        make_tank(
            folder / LAZARUS_FILES[name],
            {sound + "effects/s_e_bow.wav": wav_file(bytes(RATE), RATE).data},
            priority=2,
        )
    return {"game": {"base": str(game)}, "paths": {"lazarus": str(folder.parent)}}


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with sounds in it, as the config file names it."""
    if game_id == "u5laz":
        import tomli_w

        monkeypatch.setattr(_stores, "drives", lambda: [])
        monkeypatch.setattr("titan.u5laz.install._installer_folders", lambda: [])
        config_path = workspace / "titan.toml"
        text = tomli_w.dumps({game_id: _tanks(workspace)})
        config_path.write_text(text, encoding="utf-8")
        config = _config.load_config(str(config_path))
        return config_path, config, _meta.list_flavors(game_id, config)[0]
    config_path, config, flavor = _palette_install(game_id, workspace)
    base = workspace / "game"
    if game_id == "u6":
        part = b"\x83\0" + bytes(11) + b"\x70\0\x10\x81\x82\x1e\xf0"
        (base / "STONES.M").write_bytes(_lzw(part))
        (base / "BRIT.M").write_bytes(_lzw(part))
        (base / "MIDI.DAT").write_text(VOICES, encoding="latin-1", newline="")
    elif game_id == "md":
        folder = base / "MARTIAN"
        (folder / "MUSIC.LZC").write_bytes(martian_library([SONG, None, TITLED]))
        (folder / "MDD_MUS.LZC").write_bytes(martian_library([TITLED]))
        own = b"\1" + b"Frog      ".ljust(246, b"\1") + bytes([0x58 + 1])
        (folder / "MD.TIM").write_bytes(martian_library([own]))
    elif game_id == "se":
        folder = base / "SAVAGE"
        (folder / "MUSIC.LZC").write_bytes(martian_library([SONG, None, TITLED]))
        own = b"\1" + b"Frog      ".ljust(246, b"\1") + bytes([0x58 + 1])
        (folder / "SAVAGE.TIM").write_bytes(martian_library([own]))
    elif game_id in ("uw1", "uw2"):
        (base / "CUTS").mkdir()
        folder = base / "SOUND"
        folder.mkdir()
        scene = struct.pack("<8h", 5, 1, 13, 250, 1, 3, 13, 250)
        (base / "CUTS" / "CS011.N00").write_bytes(scene)
        (base / "DATA" / "STRINGS.PAK").write_bytes(b"")
        strings = GameStrings({0xC00 + 0o11: ["", "``^`Treachery'  and_doom!^''\n"]})
        monkeypatch.setattr(
            "titan._uw_sounds.GameStrings.from_file", lambda path: strings
        )
        effect = 0 if game_id == "uw2" else 63
        (folder / "UW.MT").write_bytes(
            _timbres((0x1D, 63, b"Frog"), (7, 1, b"Splash"), (effect, 9, b"no"))
        )
        speech, music, adlib = (
            ("", "UW", "AW") if game_id == "uw1" else ("BSP", "UWR", "UWA")
        )
        (folder / f"{speech}03.VOC").write_bytes(_voc())
        (folder / f"{speech}10.VOC").write_bytes(_voc(8000))
        (folder / f"{music}01.XMI").write_bytes(xmidi(FIRST))
        (folder / f"{adlib}01.XMI").write_bytes(xmidi(SECOND))
        if game_id == "uw2":
            (folder / "SP02.VOC").write_bytes(_voc())
            (folder / "UW00.VOC").write_bytes(_voc())
            table = b"\3" + b"".join(bytes([n]) + bytes(7) for n in (0, 1, 7))
            (folder / "SOUNDS.DAT").write_bytes(table)
    elif game_id in ("u7bg", "u7si"):
        static = base / "STATIC"
        spoken = "U7SPEECH.SPC" if game_id == "u7bg" else "SISPEECH.SPC"
        _u7_file(static / spoken, {1: _voc(), 2: b"no recording", 5: _voc(8000)})
        if game_id == "u7bg":
            (static / "INTROSND.DAT").write_bytes(_voc())
            film = b"FLIC", b"flic1", b"a film"
            said = b"VOCF", b"voc2", _voc()
            scenes = u7_scenes(film, said, (b"VOCF", b"other", _voc(8000)))
            (static / "ENDGAME.DAT").write_bytes(scenes)
            own = b"\1" + b"Frog      ".ljust(246, b"\1") + bytes([0x58 + 1])
            _u7_file(static / "U7VOICE.FLX", {0: own})
            _u7_file(static / "MT32MUS.DAT", {4: SONG, 5: b"", 6: SONG})
            _u7_file(static / "ADLIBMUS.DAT", {4: SONG})
            _u7_file(static / "INTRORDM.DAT", {0: SONG})
            _u7_file(static / "INTROADM.DAT", {0: SONG})
            silent = b"\xc9\x05\xff\x2f\0"
            songs = xmidi(silent, FIRST, SECOND, FIRST, SECOND)
            (static / "ENDSCORE.XMI").write_bytes(songs)
        else:
            said = (b"VOCF", b"thndr", _voc()), (b"VOCF", b"win3", _voc())
            (static / "INTRO.DAT").write_bytes(u7_scenes(*said))
            (static / "XMIDI.MT").write_bytes(_timbres((0x1D, 63, b"Frog")))
            _u7_file(static / "MT32MUS.DAT", {0: xmidi(FIRST), 2: xmidi(SECOND)})
            _u7_file(static / "ADLIBMUS.DAT", {0: xmidi(FIRST)})
            _u7_file(static / "MAINSHP.FLX", {0: b"a picture", 27: SONG, 28: SONG})
            (static / "R_VALOR.XMI").write_bytes(xmidi(FIRST))
            (static / "A_VALOR.XMI").write_bytes(xmidi(FIRST))
        data = _exult(workspace, static)
        name = "bg_flx" if game_id == "u7bg" else "si_flx"
        config.setdefault("exult", {})["paths"] = {
            name: (data / f"exult_{name[:2]}.flx").as_posix()
        }
        import tomli_w

        config_path.write_text(tomli_w.dumps(config), encoding="utf-8")
        flavor = _meta.Flavor(
            game_id, "exult", "Exult", "engine", flavor.install, "exult",
            args={"game": game_id[2:]},
        )  # fmt: skip
    elif game_id == "u8":
        folder = base / "ENGLISH" / "SOUND"
        folder.mkdir()
        names = b"BOWTWANGSPLASH\0\0"
        effects = _build_flx(b"", [names, _sonarc(), _sonarc(8000)])
        (folder / "SOUND.FLX").write_bytes(effects)
        said = b"Who dares?\0 I am Hydros. \0"
        (folder / "E80.FLX").write_bytes(_build_flx(b"", [said, _sonarc(), _sonarc()]))
        (folder / "E666.FLX").write_bytes(_build_flx(b"", [b"Hurry.\0", _sonarc()]))
        slots: list[bytes | None] = [None] * 261
        slots[0] = b"intro.xmi 1 10 5\r\nwater.xmi f 7 2\r\n#\r\ntrans.xmi\r\n#\r\n"
        for slot in (49, 102, 177):
            slots[slot] = xmidi(FIRST)
        slots[258] = slots[260] = xmidi(FIRST, SECOND)
        slots[257] = b"master.mid"
        (folder / "MUSIC.FLX").write_bytes(_build_flx(b"", slots))
    elif game_id == "uo":
        name = b"d_frst01.wav".ljust(40, b"\0")
        entries = [
            ("build/soundlegacymul/00000001.dat", name + bytes(22050)),
            (
                "build/soundlegacymul/00000005.dat",
                b"feet".ljust(40, b"\0") + bytes(441),
            ),
            ("build/soundlegacymul/00000007.dat", bytes(40)),
        ]
        (base / "soundLegacyMUL.uop").write_bytes(_uop(entries))
        folder = base / "Music" / "Digital"
        folder.mkdir(parents=True)
        for file in ("Britain1.mp3", "stones.mp3", "new.mp3"):
            (folder / file).write_bytes(_mp3())
        lines = "0 stones,loop\n9 britain1\n10 britain1,loop\n11 gone,loop\n\n"
        (folder / "Config.txt").write_text(lines, encoding="ascii")
    elif game_id == "u9":
        folder = base / "sound"
        folder.mkdir()

        def record(name: str, samples: int = 4000, encoding: int = 0) -> bytes:
            channels = 1 + (encoding == 1)
            data = bytes(samples * 2 if encoding == 0 else 30)
            if encoding == 2:
                data = struct.pack("<I", samples)
            return _build_record(1, name, RATE, 16, channels, encoding, data)

        write_flx(folder / "sfx.flx", [record("Door 02"), b"", record("Splash", 8000)])
        speech = [record("Raven_1.umt"), record("Raven_1.umt"), record("Lost_1.umt", 0)]
        write_flx(folder / "Speech.flx", [b"", *speech])
        write_flx(folder / "music.flx", [record("Undead Lo", encoding=1)])
        lines = ("\\u9\\Raven.cpp : BEGIN FILE", "I must be going. ", "Farewell.")
        write_flx(
            base / "static" / "text.flx",
            [(line + "\0").encode("utf-16-le") for line in lines],
        )
    return config_path, config, flavor


SETS: dict[str, dict[str, dict[str, list[tuple[int, str, float, str]]]]] = {
    "u5laz": {
        "sounds": {
            "effects": [(0, "s_e_bow", 1.0, "From Lazarus"), (1, "s_e_hit", 0.5, "")],
            "speech": [(0, "s_v_hello", 1.0, "")],
        },
        "music": {"music": [(0, "s_m_dawn", 1.0, "")]},
    },
    "u6": {
        "sounds": {},
        "music": {
            "music": [(0, "Stones", 0.5, "STONES.M"), (1, "Rule Britannia", 0.5, "BRIT.M")]
        },
    },
    "md": {
        "sounds": {},
        "music": {
            "music": [(0, "", 0.5, ""), (2, "Dawn", 0.5, "")],
            "introduction": [(0, "", 0.5, "")],
        },
    },
    "se": {
        "sounds": {},
        "music": {"music": [(0, "", 0.5, ""), (2, "3.21 Dawn", 0.5, "")]},
    },
    "uw1": {
        "sounds": {
            "speech": [(3, "'Treachery' and doom!", 0.5, "03.VOC"), (10, "", 1.0, "10.VOC")],
        },
        "music": {
            "music": [(1, "", 0.5, "UW01.XMI")],
            "music-adlib": [(1, "", 1.0, "AW01.XMI")],
        },
    },
    "uw2": {
        "sounds": {
            "speech": [
                (3, "'Treachery' and doom!", 0.5, "BSP03.VOC"),
                (10, "", 1.0, "BSP10.VOC"),
            ],
            "introduction": [(0, "", 0.5, "UW00.VOC")],
            "effects": [(2, "Splash", 0.5, "SP02.VOC")],
        },
        "music": {
            "music": [(1, "", 0.5, "UWR01.XMI")],
            "music-adlib": [(1, "", 1.0, "UWA01.XMI")],
        },
    },
    "u7bg": {
        "sounds": {
            "speech": [(1, "", 0.5, ""), (5, "", 1.0, "")],
            "introduction": [(0, "", 0.5, "")],
            "scenes": [
                (1, "Damn you Avatar! Damn you!", 0.5, "The Guardian"),
                (2, "other", 1.0, ""),
            ],
            "effects": [(1, "Bow Twang", 0.5, ""), (4, "", 0.5, "")],
            "effects-blaster": [(1, "Bow Twang", 0.5, ""), (4, "", 0.5, "")],
        },
        "music": {
            "music": [(4, "", 0.5, ""), (6, "", 0.5, "")],
            "introduction": [(0, "", 0.5, "")],
            "music-adlib": [(4, "", 0.5, "")],
            "introduction-adlib": [(0, "", 0.5, "")],
            "scenes": [
                (1, "ENDSCORE.XMI, 1", 0.5, ""),
                (2, "ENDSCORE.XMI, 2", 1.0, ""),
                (3, "ENDSCORE.XMI, 3", 0.5, "For AdLib"),
                (4, "ENDSCORE.XMI, 4", 1.0, "For AdLib"),
            ],
            "recorded": [(4, "04bg.ogg", 3.0, ""), (5, "end01bg.ogg", 3.0, "")],
        },
    },
    "u7si": {
        "sounds": {
            "speech": [(1, "", 0.5, ""), (5, "", 1.0, "")],
            "scenes": [
                (0, "Thunder", 0.5, ""),
                (1, "Goodbye, Avatar. We thank you.", 0.5, "The serpents"),
            ],
            "effects": [(1, "Frog", 0.5, ""), (4, "", 0.5, "")],
            "effects-blaster": [(1, "Frog", 0.5, ""), (4, "", 0.5, "")],
        },
        "music": {
            "music": [(0, "", 0.5, ""), (2, "", 1.0, "")],
            "music-adlib": [(0, "", 0.5, "")],
            "introduction": [(27, "", 0.5, "For AdLib"), (28, "", 0.5, "")],
            "scenes": [(0, "A_VALOR.XMI", 0.5, "For AdLib"), (1, "R_VALOR.XMI", 0.5, "")],
            "recorded": [(2, "si02.ogg", 3.0, ""), (3, "endcr01.ogg", 3.0, "")],
        },
    },
    "u8": {
        "sounds": {
            "effects": [(1, "BOWTWANG", 0.5, ""), (2, "SPLASH", 1.0, "")],
            "speech-666": [(1, "Hurry.", 0.5, "")],
            "speech-80": [(1, "Who dares?", 0.5, ""), (2, "I am Hydros.", 0.5, "")],
        },
        "music": {
            "music": [(49, "intro", 0.5, ""), (102, "water", 0.5, "")],
            "music-adlib": [(177, "intro", 0.5, "")],
            "transitions": [
                (0, "Slot 260, 0", 0.5, ""),
                (1, "Slot 260, 1", 1.0, ""),
                (2, "Slot 258, 0", 0.5, "For AdLib"),
                (3, "Slot 258, 1", 1.0, "For AdLib"),
            ],
        },
    },
    "uo": {
        "sounds": {
            "effects": [(1, "d_frst01.wav", 0.5, ""), (5, "feet", 0.01, "")],
        },
        "music": {
            "music": [
                (0, "stones", 1.0, ""),
                (9, "Britain1", 1.0, ""),
                (10, "Britain1", 1.0, ""),
                (11, "new", 1.0, "The client's list doesn't name it"),
            ],
        },
    },
    "u9": {
        "sounds": {
            "effects": [(0, "Door 02", 0.5, ""), (2, "Splash", 1.0, "")],
            "speech": [
                (1, "I must be going.", 0.5, "Raven"),
                (2, "Farewell.", 0.5, "Raven"),
                (3, "Lost_1.umt", 0.0, ""),
            ],
        },
        "music": {"music": [(0, "Undead Lo", 28 / RATE, "")]},
    },
}  # fmt: skip
"""Number, name, seconds and note of the sounds in each set."""


@pytest.mark.parametrize("subject", ["sounds", "music"])
@pytest.mark.parametrize("game_id", GAMES)
def test_a_games_sounds_are_listed_and_read(
    game_id: str, subject: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    sets = _meta.list_sounds(flavor, config, subject)
    expected = SETS[game_id][subject]
    assert [info.key for info in sets] == list(expected)
    assert bool(sets) == _meta.has_sounds(game_id, subject)
    for info in sets:
        assert info.subject == subject and info.title and info.noun
        assert info.path.is_file() and info.notes[0] == info.path.name
        args = {"sound_set": info.key, "numbers": ""}
        if subject == "music":
            args["gm"] = "true" if info.mt32 else ""
        assert info.args == args
        sounds = info.open()
        found = [(s.index, s.name, s.seconds, s.note) for s in sounds.sounds]
        assert found == [
            (index, name, pytest.approx(seconds, abs=0.003), note)
            for index, name, seconds, note in expected[info.key]
        ]
        for sound in sounds.sounds:
            file = sounds.read(sound.index)
            assert file_seconds(file) == pytest.approx(sound.seconds, abs=0.003)
            if file.extension == "wav":
                with wave.open(io.BytesIO(file.data)) as opened:
                    assert opened.getnframes() == round(
                        sound.seconds * opened.getframerate()  # type: ignore[operator]
                    )
            elif file.extension == "mid":
                assert notes(Song.from_bytes(file.data))
        if info.mt32:
            first = sounds.sounds[0].index
            plain, gm = (Song.from_bytes(sounds.read(first, gm).data) for gm in (0, 1))  # type: ignore[arg-type]
            assert notes(plain) == notes(gm)
            assert plain.tracks[0][0] != gm.tracks[0][0]


def test_a_games_sets_all_have_keys_and_titles_of_their_own(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number, game_id in enumerate(GAMES):
        place = workspace / str(number)
        place.mkdir()
        _, config, flavor = _configured(game_id, place, monkeypatch)
        for subject in ("sounds", "music"):
            sets = _meta.list_sounds(flavor, config, subject)
            assert len({info.key for info in sets}) == len(sets)
            assert len({info.title for info in sets}) == len(sets)


@pytest.mark.parametrize(
    "game_id, key", [("u7bg", "music"), ("md", "music"), ("se", "music")]
)
def test_a_games_own_timbres_choose_the_instrument(
    game_id: str, key: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The song's trumpet is a frog there, in a program (or, in XMIDI, a bank)."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    [music] = [i for i in _meta.list_sounds(flavor, config, "music") if i.key == key]
    sounds = music.open()
    first = sounds.sounds[0].index
    assert programs(Song.from_bytes(sounds.read(first).data)) == [(1, 0x58)]
    assert programs(Song.from_bytes(sounds.read(first, gm=True).data)) == [(1, 123)]


@pytest.mark.parametrize("game_id", ["u7si", "uw1", "uw2"])
def test_a_bank_of_timbres_chooses_the_instrument(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    [music] = [
        i for i in _meta.list_sounds(flavor, config, "music") if i.key == "music"
    ]
    sounds = music.open()
    song = Song.from_bytes(sounds.read(sounds.sounds[0].index, gm=True).data)
    assert programs(song) == [(1, 123)] != [(1, gm_program(0x1D))]


@pytest.mark.parametrize("game_id", GAMES)
def test_a_missing_or_damaged_file(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One set after the other loses its file; the others are still listed."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    for info in _meta.list_sounds(flavor, config):
        path, data = info.path, info.path.read_bytes()
        path.write_bytes(b"\xff" * 5)
        try:
            sounds = info.open()
        except (InvalidDataError, OSError):
            pass
        else:  # a file for each: the others can still be played
            for sound in sounds.sounds:
                try:
                    sounds.read(sound.index)
                except InvalidDataError:
                    pass
        path.unlink()
        left = _meta.list_sounds(flavor, config)
        assert (info.key, path) not in [(other.key, other.path) for other in left]
        path.write_bytes(data)
        assert info.open().sounds


def test_a_damaged_sound_is_listed_without_a_length(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uw1", workspace, monkeypatch)
    (workspace / "game" / "SOUND" / "10.VOC").write_bytes(b"Creative Voi")
    speech = _meta.list_sounds(flavor, config, "sounds")[0].open()
    assert [(s.index, s.seconds) for s in speech.sounds] == [(3, 0.5), (10, None)]
    assert speech.read(3).data
    with pytest.raises(InvalidDataError):
        speech.read(10)


def test_games_and_installs_without_sounds(workspace: Path) -> None:
    listed = [g.id for g in _meta.GAMES if _meta.has_sounds(g.id, "music")]
    assert listed == ["akalabeth", *GAMES]
    listed = [g.id for g in _meta.GAMES if _meta.has_sounds(g.id)]
    assert listed == [game for game in GAMES if game not in WITHOUT_SOUNDS]
    for subject in ("sounds", "music"):
        assert _meta.sound_command("u3nes", subject) is None
    assert _meta.sound_command("u6", "sounds") is None
    assert not _meta.has_sounds("u7bg", "maps")
    for game in _meta.GAMES:
        missing = _meta.Flavor(game.id, "x", "x", "install")
        assert _meta.list_sounds(missing, {}) == []


def test_an_effect_comes_from_either_kind_of_client(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("uo", workspace, monkeypatch)
    base = workspace / "game"
    [old, _] = _meta.list_sounds(flavor, config)
    from_uop = old.open().read(1)
    (base / "soundLegacyMUL.uop").unlink()
    data = {1: (b"d_frst01.wav".ljust(40, b"\0") + bytes(22050), 0)}
    index, mul = _mul(data, 3)
    (base / "sound.mul").write_bytes(mul)
    (base / "soundidx.mul").write_bytes(index)
    [info, _] = _meta.list_sounds(flavor, config)
    assert (info.key, info.notes) == ("effects", ("sound.mul",))
    from_mul = info.open()
    assert [s.index for s in from_mul.sounds] == [1]
    assert from_mul.read(1) == from_uop


def test_recordings_of_exult_are_for_exult(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The original program has no use for them."""
    _, config, flavor = _configured("u7bg", workspace, monkeypatch)
    dos = _meta.Flavor(
        "u7bg", "dos", "DOS", "engine", flavor.install, "dos", args={"game": "bg"}
    )
    keys = {info.key for info in _meta.list_sounds(flavor, config)}
    assert keys - {info.key for info in _meta.list_sounds(dos, config)} == {
        "effects", "effects-blaster", "recorded",
    }  # fmt: skip


def test_a_mods_sounds(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its archives lie over the game's; the files in its folders are sets of their own."""
    _, config, base = _configured("u7bg", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    for folder in ("music", "sfx", "intro", "empty"):
        (patch / folder).mkdir(parents=True)
    _u7_file(patch / "u7speech.spc", {5: _voc(4000), 7: _voc()})
    _u7_file(patch / "jmsfx.flx", {1: wav_file(bytes(RATE), RATE).data})
    own = (b"FLIC", b"flic1", b"a film"), (b"VOCF", b"voc2", _voc(8000))
    (patch / "endgame.dat").write_bytes(u7_scenes(*own))
    (patch / "music" / "04bg.ogg").write_bytes(_ogg(7))
    (patch / "music" / "04bg.mp3").write_bytes(_mp3())
    (patch / "music" / "12bg.ogg").write_bytes(b"void Lynn object#()")
    (patch / "sfx" / "175.wav").write_bytes(WAV)
    (patch / "intro" / "pagan.voc").write_bytes(_voc())
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7bg", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "bg", "mod": "mymod"},
    )  # fmt: skip
    sets = {info.key: info for info in _meta.list_sounds(flavor, config)}

    def found(key: str) -> list[tuple[int, str, float | None, str]]:
        return [(s.index, s.name, s.seconds, s.note) for s in sets[key].open().sounds]

    assert sets["speech"].notes == ("u7speech.spc", "With changes from My Mod")
    assert found("speech") == [
        (1, "", 0.5, ""), (5, "", 0.5, "From My Mod"), (7, "", 0.5, "From My Mod"),
    ]  # fmt: skip
    [spoken] = [
        info
        for info in _meta.list_sounds(flavor, config, "sounds")
        if info.key == "scenes"
    ]
    assert spoken.notes == ("endgame.dat", "With changes from My Mod")
    assert [(s.index, s.name, s.seconds, s.note) for s in spoken.open().sounds] == [
        (1, "Damn you Avatar! Damn you!", 1.0, "The Guardian, From My Mod"),
        (2, "other", 1.0, ""),
    ]
    assert sets["effects"].notes == ("sqsfxbg.flx", "Recorded for Exult")
    assert sets["effects-blaster"].notes == ("jmsfx.flx", "With changes from My Mod")
    assert found("effects-blaster")[0] == (1, "Bow Twang", 1.0, "From My Mod")
    # They come before the game's.
    for subject, first in {
        "sounds": ["mod-intro", "mod-sfx", "speech"],
        "music": ["mod-music", "music"],
    }.items():
        keys = [info.key for info in _meta.list_sounds(flavor, config, subject)]
        assert keys[: len(first)] == first
        assert not any(key.startswith("mod-") for key in keys[len(first) :])
    assert sets["mod-sfx"].title == "Sound effects, My Mod"
    assert found("mod-sfx") == [(175, "175.wav", 0.5, "")]
    assert found("mod-intro") == [(0, "pagan.voc", 0.5, "")]
    assert sets["mod-music"].subject == "music"
    assert found("mod-music") == [
        (4, "04bg.mp3", 1.0, ""), (12, "12bg.ogg", None, ""), (13, "04bg.ogg", 7.0, ""),
    ]  # fmt: skip
    with pytest.raises(InvalidDataError, match="12bg.ogg isn't a sound file"):
        sets["mod-music"].open().read(12)


def test_a_recording_in_four_bits_a_sample() -> None:
    """Steps get coarser after a large one and finer after none, also over the end of a
    block, and stop at the loudest there is."""

    def block(kind: int, data: bytes) -> bytes:
        return bytes([kind]) + len(data).to_bytes(3, "little") + data

    head = b"Creative Voice File\x1a".ljust(26, b"\0")
    first = block(1, bytes([256 - 125, 1, 128]) + b"\x75\x0f\x80")
    pcm, rate = VocDecoder.decode(head + first + block(2, b"\x77\x77\x70") + b"\0")
    assert rate == RATE
    assert list(pcm[:6]) == [135, 146, 148, 133, 131, 132]
    assert list(pcm[6:]) == [139, 154, 184, 244, 255, 255]


@pytest.mark.parametrize(
    ("game_id", "file", "count", "longest"),
    [("u7bg", "ENDGAME.DAT", 3, 29.3), ("u7si", "INTRO.DAT", 15, 19.2)],
)
def test_the_games_spoken_scenes(
    game_id: str, file: str, count: int, longest: float
) -> None:
    """Every recording has its words, and none is mostly as loud as can be."""
    from titan.u7.sound_list import _SPOKEN, _open_spoken_scenes

    base = _config.load_config().get(game_id, {}).get("game", {}).get("base")
    path = find_archive(Path(base) / "STATIC", file) if base else None
    if path is None:
        pytest.skip(f"{file} of the game isn't here")
    stored = read_scene_parts(path.read_bytes(), RECORDING)
    if len(stored) != count or not {name for name, _ in stored.values()} <= set(
        _SPOKEN
    ):
        pytest.skip(f"another version of {file}")
    sounds = _open_spoken_scenes([path], "").sounds
    assert [sound.index for sound in sounds] == list(stored)
    assert max(sound.seconds or 0 for sound in sounds) == pytest.approx(
        longest, abs=0.1
    )
    for name, data in stored.values():
        pcm, _rate = VocDecoder.decode(data)
        assert (pcm.count(0) + pcm.count(255)) / len(pcm) < 0.02, name


# -- the commands --------------------------------------------------------------------------------


def _run(config: Path, *argv: str):
    return CliRunner().invoke(app, ["--config", str(config), *argv])


def _options(game_id: str) -> list[str]:
    option = _meta.get_game(game_id).game_option  # type: ignore[union-attr]
    return ["--game", option] if option else []


COMMANDS = {"sounds": ("soundset", "--sounds"), "music": ("track", "--tracks")}


def test_every_game_with_sounds_has_the_commands() -> None:
    root = typer.main.get_command(app)
    for subject, (start, option) in COMMANDS.items():
        for game in _meta.GAMES:
            commands = root.commands[game.cli_group].commands
            path = _meta.sound_command(game.id, subject)
            assert (path is None) != (f"{start}-export" in commands), game.id
            if path is None:
                continue
            assert path == (game.cli_group, f"{start}-export")
            assert f"{start}-list" in commands
            params = {param.name: param for param in commands[path[1]].params}
            two = {"game", "mod"} if game.game_option else set()
            gm = {"gm"} if subject == "music" else set()
            assert (
                set(params) - {"help"} == {"sound_set", "numbers", "output"} | two | gm
            )
            assert params["numbers"].opts == [option]
            info = _meta.command_meta(*path)
            assert info is not None
            assert (info.subject, info.action) == (subject, "export")
        for name in (
            f"{start}-list",
            f"{start}-export",
        ):  # a front end fills in the mod
            assert _meta.command_meta("u7", name).params["mod"] == "mod"  # type: ignore[union-attr]


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_the_sounds(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs it: the listed parameters, sounds' numbers in ``numbers``."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    # Without a table of Exult's flavors the command takes the game's folder.
    monkeypatch.setattr("titan._cli_sounds.flavor_for", lambda game, mod: flavor)
    for info in _meta.list_sounds(flavor, config):
        sounds = info.open()
        sound = sounds.sounds[0]
        path = _meta.sound_command(game_id, info.subject)
        command = [*path, info.args["sound_set"], *_options(game_id)]  # type: ignore[misc]
        gm = info.args.get("gm") == "true"
        options = [
            COMMANDS[info.subject][1],
            f"{sound.index}",
            *(["--gm"] if gm else []),
        ]
        result = _run(config_path, *command, *options)
        assert result.exit_code == 0, result.output
        assert f"Exported 1 {info.noun} from {info.title}" in result.output
        folder, *files = map(
            Path, json.loads(results.read_text(encoding="utf-8"))["outputs"]
        )
        own = "/".join([command[1], *_options(game_id)[1:], info.key])
        assert folder.as_posix().endswith(f"/{command[0]}/exports/{own}")
        [file] = [file for file in files if file.suffix != ".csv"]
        expected = sounds.read(sound.index, gm)
        assert file.name == f"{file_name(sound)}.{expected.extension}"
        assert file.read_bytes() == expected.data


def test_sound_and_track_lists(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u8", workspace, monkeypatch)
    result = _run(config, "u8", "soundset-list")
    assert result.exit_code == 0
    assert "Speech, the Guardian; E666.FLX" in result.output
    assert "Speech, Hydros; E80.FLX" in result.output and "MUSIC" not in result.output
    result = _run(config, "u8", "soundset-list", "speech-80")
    assert "2 recordings" in result.output
    assert "2   0:00.5  I am Hydros." in result.output
    rows = json.loads(_run(config, "u8", "track-list", "--format", "json").output)
    assert [(row["key"], row["mt32"]) for row in rows] == [
        ("music", False), ("music-adlib", False), ("transitions", False),
    ]  # fmt: skip
    document = json.loads(
        _run(config, "u8", "track-list", "MUSIC", "--format", "json").output
    )
    assert document["sounds"][0] == {
        "index": 49, "name": "intro", "seconds": 0.5, "note": "",
    }  # fmt: skip


def test_sound_export_says_what_went_wrong(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("uw1", workspace, monkeypatch)
    export = ["uw1", "soundset-export", "speech", "-o", "out"]
    for wrong in (["--sounds", "4"], ["--sounds", "x"], ["--gm"]):
        assert _run(config, *export, *wrong).exit_code == 2, wrong
    result = _run(config, "uw1", "track-export", "speech")
    assert result.exit_code == 2 and "music-adlib" in result.output
    assert _run(config, "uw2", "soundset-list", "speech").exit_code == 78
    assert not (workspace / "out").exists()

    # One damaged recording doesn't stop the others.
    (workspace / "game" / "SOUND" / "10.VOC").write_bytes(b"\xff" * 5)
    result = _run(config, *export)
    assert result.exit_code == 65 and "ERROR: recording 10" in result.output
    assert "Exported 1 recording from Speech" in result.output
    assert (workspace / "out" / "0003_Treachery_and_doom.wav").is_file()
    result = _run(config, *export, "--sounds", "3-5")
    assert "2 of these numbers have no recording" in result.output
