"""The sounds and music an Ultima VII flavor has (``titan._meta.list_sounds`` provider).

The games keep their speech as recordings and their music as MIDI, once for the MT-32 and
once for the AdLib card. Their effects are instructions for those devices, not recordings,
so what can be played is what Exult plays: recordings of both devices with the same
numbers. An Exult flavor also has Exult's recorded music, and whatever a mod brings.
"""

from __future__ import annotations

__all__ = ["list_sounds"]

import re
import struct
from pathlib import Path
from typing import Optional, Sequence

from titan._archive_list import child, files
from titan._meta import Flavor, SoundSetInfo, flavor_config
from titan._sound_list import (
    AUDIO_FILES,
    Clip,
    clip_set,
    loose,
    numbered,
    song,
    sound_set,
    voc,
    wav,
)
from titan.archives import open_archive
from titan.audio import SoundSet
from titan.midi import Song, Timbres, read_ail_timbres, read_patch_timbres
from titan.music import XMIDIConverter
from titan.u7.music import U7_GM_PROGRAMS
from titan.u7.picture_list import flavor_target
from titan.u7.scene_parts import RECORDING, read_scene_parts
from titan.u7.shape_archive import find_archive
from titan.u7.sound import VocDecoder

_MUSIC = (
    ("music", "Music", "MT32MUS.DAT", ""),
    ("introduction", "Introduction and menu", "INTRORDM.DAT", ""),
    ("music-adlib", "Music for AdLib", "ADLIBMUS.DAT", "Played with an MT-32's sounds"),
    (
        "introduction-adlib",
        "Introduction and menu, for AdLib",
        "INTROADM.DAT",
        "Played with an MT-32's sounds",
    ),
)
"""Key, title, file and note. Serpent Isle has its menu's songs among the pictures."""
_EFFECTS = {
    "bg": (("effects", "sqsfxbg.flx"), ("effects-blaster", "jmsfx.flx")),
    "si": (("effects", "sqsfxsi.flx"), ("effects-blaster", "jmsisfx.flx")),
}
_EFFECT_TITLES = {
    "effects": "Sound effects, MT-32",
    "effects-blaster": "Sound effects, Sound Blaster",
}
_SCENES = {
    "bg": ("ENDGAME.DAT", "Speech of the ending"),
    "si": ("INTRO.DAT", "Speech of the introduction and ending"),
}
_GUARDIAN, _BRITISH = "The Guardian", "Lord British"
_GUARD, _SERPENTS = "A guard", "The serpents"
_SPOKEN = {
    "voc1": ("No. You cannot do that! You must not!", _GUARDIAN),
    "voc2": ("Damn you Avatar! Damn you!", _GUARDIAN),
    "voc3": ("Avatar! You think you have won?", _GUARDIAN),
    "thndr": ("Thunder", ""),
    "guard1": ("My liege", _GUARD),
    "guard2": ("All we found among Batlin's belongings...", _GUARD),
    "lb1": ("Indeed. Put it on the table.", _BRITISH),
    "lb2": ("Stand Back!", _BRITISH),
    "gdian": ("Batlin! In the event that the Avatar...", _GUARDIAN),
    "lb3": ("'Tis my worst fear!", _BRITISH),
    "win1": ("There, we are done. Balance is restored", _SERPENTS),
    "win2": ("Serpent Isle, Britannia, your Earth...", _SERPENTS),
    "win3": ("Goodbye, Avatar. We thank you.", _SERPENTS),
    "win4": ("Well well well, Avatar.", _GUARDIAN),
    "win5": ("By restoring balance where once chaos reigned...", _GUARDIAN),
    "win6": ("But now here you are, poised...", _GUARDIAN),
    "win7": ("Back to Britannia? To Earth?", _GUARDIAN),
    "win8": ("Perhaps you would join me in another world...", _GUARDIAN),
}
"""The recordings of the scenes by their names in the files: the first words, which Exult shows
as it plays them, and who says them."""
FOR_ADLIB = "For AdLib"
_ADLIB_MENU = (27, 29, 31)
"""Serpent Isle's menu has each song twice in a row, first for the AdLib card."""
_ADLIB_ENDING = (3, 4)
"""The sequences of ``ENDSCORE.XMI`` for that card; 1 and 2 are the same for the MT-32."""
_RECORDED = {
    "bg": r"\d+bg|end.*",
    "si": r"si\d+|\d+si|endcr.*",
}
"""Exult's recorded songs of each game, among those of both."""


def _records(paths: Sequence[Path], where: str) -> dict[int, tuple[bytes, str]]:
    """The entries of an archive and of the one over it, with *where* the latter is from."""
    found = {}
    for path, note in zip(paths, ("", where)):
        with open_archive(path) as archive:
            for entry in archive.entries:
                found[entry.index] = archive.read(entry.index), note
    return found


def _is_song(data: bytes) -> bool:
    return data[:4] in (b"MThd", b"FORM")


def _timbres(static: Path) -> Timbres:
    """What the game calls the sounds it gives an MT-32."""
    for path in files(static, "XMIDI.MT"):
        return read_ail_timbres(path.read_bytes())
    for path in files(static, "U7VOICE.FLX"):
        with open_archive(path) as archive:
            return read_patch_timbres(archive.read(0))
    return {}


def _effect_names(static: Path) -> dict[int, str]:
    """The effects by the sound an MT-32 makes them with: Black Gate has one for each,
    Serpent Isle a short piece of music that names its first."""
    names: dict[int, str] = {}
    library = _timbres(static)
    for path in files(static, "MT32SFX.DAT"):
        with open_archive(path) as archive:
            for entry in archive.entries:
                data = archive.read(entry.index)
                at = data.find(b"TIMB")
                if data[:4] != b"FORM":
                    names[entry.index] = data[:10].decode("latin-1").strip("\0 ")
                elif at >= 0 and len(data) >= at + 12:
                    count, program, bank = struct.unpack_from("<H2B", data, at + 8)
                    names[entry.index] = (
                        library.get((bank, program), "") if count else ""
                    )
    return names


def _open_speech(paths: Sequence[Path], where: str) -> SoundSet:
    return clip_set(
        {
            number: voc(data, note=note)
            for number, (data, note) in _records(paths, where).items()
            if VocDecoder.is_voc(data)
        }
    )


def _open_spoken_scenes(paths: Sequence[Path], where: str) -> SoundSet:
    """The recordings in the game's file of scenes, and those a mod has in their place."""
    clips = {}
    for path, origin in zip(paths, ("", where)):
        for number, (key, data) in read_scene_parts(
            path.read_bytes(), RECORDING
        ).items():
            name, speaker = _SPOKEN.get(key, (key, ""))
            clips[number] = voc(data, name, ", ".join(filter(None, (speaker, origin))))
    return clip_set(clips)


def _open_effects(paths: Sequence[Path], static: Path, where: str) -> SoundSet:
    names = _effect_names(static)
    return clip_set(
        {
            number: wav(data, names.get(number, ""), note)
            for number, (data, note) in _records(paths, where).items()
            if data[:4] == b"RIFF"
        }
    )


def _open_songs(
    paths: Sequence[Path], static: Path, where: str, adlib: Sequence[int] = ()
) -> SoundSet:
    timbres = _timbres(static)
    clips = {}
    for number, (data, note) in _records(paths, where).items():
        if _is_song(data):
            notes = filter(None, (FOR_ADLIB if number in adlib else "", note))
            clips[number] = song(
                data, note=", ".join(notes), timbres=timbres, programs=U7_GM_PROGRAMS
            )
    return clip_set(clips)


def _open_scenes(paths: Sequence[Path], static: Path) -> SoundSet:
    """Songs in files of their own; Black Gate's one file has several. Sequences without a
    note only prepare the device."""
    timbres = _timbres(static)
    clips: list[tuple[int, Clip]] = []
    for path in paths:
        data = path.read_bytes()
        sequences = XMIDIConverter.sequences(data)
        for part, midi in enumerate(sequences):
            if not Song.from_bytes(midi).has_notes:
                continue
            several = len(sequences) > 1
            adlib = part in _ADLIB_ENDING if several else path.name.upper()[:2] == "A_"
            clip = song(
                data,
                f"{path.name}, {part}" if several else path.name,
                FOR_ADLIB if adlib else "",
                part=part,
                timbres=timbres,
                programs=U7_GM_PROGRAMS,
            )
            clips.append((part, clip))
    if len(paths) == 1:
        return clip_set(dict(clips))
    return numbered(clip for _part, clip in clips)


def _open_files(paths: Sequence[Path]) -> SoundSet:
    """Files numbered in their names (``04bg.ogg`` is song 4); the others follow them."""
    clips: dict[int, Clip] = {}
    others = []
    for path in paths:
        found = re.match(r"(?:si)?(\d+)", path.stem, re.IGNORECASE)
        if found and int(found[1]) not in clips:
            clips[int(found[1])] = loose(path)
        else:
            others.append(path)
    start = max(clips, default=-1) + 1
    clips.update((start + n, loose(path)) for n, path in enumerate(others))
    return clip_set(clips)


def _mod_sets(patch: Path, title: str) -> list[SoundSetInfo]:
    """The folders with sound files a mod has: Exult looks for songs in ``music`` and for
    effects in ``sfx``; scenes may have more."""
    found = []
    for folder in sorted(path for path in patch.iterdir() if path.is_dir()):
        paths = files(folder, *(f"*{extension}" for extension in AUDIO_FILES))
        if not paths:
            continue
        name = folder.name.casefold()
        what = {"music": "Recorded music", "sfx": "Sound effects"}.get(
            name, f"Sounds in {folder.name}"
        )
        found.append(
            sound_set(
                f"mod-{name}",
                f"{what}, {title}",
                paths[0],
                lambda paths=paths: _open_files(paths),  # type: ignore[misc]
                f"In the folder {folder.name}",
                subject="music" if name == "music" else "sounds",
            )
        )
    return found


def list_sounds(flavor: Flavor, config: dict) -> list[SoundSetInfo]:
    target = flavor_target(flavor, config)
    if target is None or target.static is None:
        return []
    static = target.static
    game = "bg" if flavor.game_id == "u7bg" else "si"
    mod = flavor.kind in ("mod", "exult-game")
    layered = target.patch != static and target.patch.is_dir()
    where = f"From {flavor.title}" if mod else "From the patch folder"
    exult = flavor_config(flavor, config).get("exult", {}).get("paths", {})
    bundle = exult.get(f"{game}_flx")
    own = Path(str(bundle)).parent if bundle else None
    if not (mod or flavor.engine == "exult"):
        own = None

    def layers(name: str, folder: Optional[Path] = static) -> tuple[list[Path], str]:
        """The file in *folder* and in the mod's, and the note of a mod that has it."""
        over = find_archive(target.patch, name) if layered else None
        base = find_archive(folder, name) if folder else None
        note = where.replace("From", "With changes from", 1) if over else ""
        return [path for path in (base, over) if path], note

    sounds: list[SoundSetInfo] = []
    music: list[SoundSetInfo] = []
    speech, note = layers("U7SPEECH.SPC" if game == "bg" else "SISPEECH.SPC")
    if speech:
        sounds.append(
            sound_set(
                "speech",
                "Speech",
                speech[-1],
                lambda: _open_speech(speech, where),
                note,
                noun="recording",
            )
        )
    for path in files(static, "INTROSND.DAT"):
        sounds.append(
            sound_set(
                "introduction",
                "Speech of the introduction",
                path,
                lambda path=path: numbered([voc(path.read_bytes())]),  # type: ignore[misc]
                noun="recording",
            )
        )
    name, title = _SCENES[game]
    spoken, note = layers(name)
    if spoken:
        sounds.append(
            sound_set(
                "scenes",
                title,
                spoken[-1],
                lambda: _open_spoken_scenes(spoken, where),
                note,
                noun="recording",
            )
        )
    for key, name in _EFFECTS[game]:
        paths, note = layers(name, own)
        if paths:
            sounds.append(
                sound_set(
                    key,
                    _EFFECT_TITLES[key],
                    paths[-1],
                    lambda paths=paths: _open_effects(paths, static, where),  # type: ignore[misc]
                    "" if note else "Recorded for Exult",
                    note,
                )
            )

    menu = ("introduction", "Introduction and menu", "MAINSHP.FLX", "")
    for key, title, name, about in (*_MUSIC, *([menu] if game == "si" else [])):
        paths, note = layers(name)
        if paths:
            music.append(
                sound_set(
                    key,
                    title,
                    paths[-1],
                    lambda paths=paths, adlib=_ADLIB_MENU if name == menu[2] else (): (
                        _open_songs(paths, static, where, adlib)
                    ),  # type: ignore[misc]
                    about,
                    note,
                    subject="music",
                    mt32=True,
                )
            )
    scenes = files(static, "*.xmi")
    if scenes:
        music.append(
            sound_set(
                "scenes",
                "Ending" if game == "bg" else "Introduction, ending and scenes",
                scenes[0],
                lambda: _open_scenes(scenes, static),
                f"And {len(scenes) - 1} more files" if len(scenes) > 1 else "",
                subject="music",
                mt32=True,
            )
        )
    recorded = [
        path
        for path in files(child(own, "music"), "*.ogg", "*.mp3")
        if re.fullmatch(_RECORDED[game], path.stem, re.IGNORECASE)
    ]
    if recorded:
        music.append(
            sound_set(
                "recorded",
                "Recorded music",
                recorded[0],
                lambda: _open_files(recorded),
                f"And {len(recorded) - 1} more files",
                "Recorded for Exult",
                subject="music",
            )
        )
    if layered:
        added = _mod_sets(target.patch, flavor.title)
        for sets, subject in ((sounds, "sounds"), (music, "music")):
            # What a mod brings itself is before what it has of the game.
            at = 0 if mod else len(sets)
            sets[at:at] = [info for info in added if info.subject == subject]
    return [*sounds, *music]
