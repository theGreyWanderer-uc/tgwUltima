"""
Ultima 7 — Music extraction helpers.

Ultima 7 stores music as standard MIDI files packed inside Flex archives
(``ADLIBMUS.DAT``, ``MT32MUS.DAT``).  The end-game score (``ENDSCORE.XMI``)
and intro music (``INTROADM.DAT``, ``INTRORDM.DAT``) are XMIDI or Flex
archives of MIDI tracks.

This module provides :func:`extract_music` for batch extraction from a
music archive and :func:`convert_xmidi_file` for standalone XMIDI files.

Example::

    from titan.u7.music import extract_music

    extract_music("MT32MUS.DAT", "music_mt32/")
"""

from __future__ import annotations

__all__ = [
    "U7_GM_PROGRAMS",
    "extract_music",
    "convert_xmidi_file",
    "convert_midi_mt32_to_gm",
]

import os
from pathlib import Path

from titan.errors import InvalidDataError
from titan.midi import Song, to_general_midi
from titan.music import XMIDIConverter
from titan.u7.flex import U7FlexArchive

# Signature bytes
_MIDI_MAGIC = b"MThd"
_XMIDI_FORM = b"FORM"

U7_GM_PROGRAMS: dict[int, int] = {
    16: 5,
    36: 97,
    38: 89,
    48: 50,
    50: 51,
    93: 60,
    117: 116,
    122: 55,
}
"""Empirical choices for an SC-55 or SC-88: programs of an MT-32 -> those of General MIDI,
both from 0. The others get the closest match."""


def convert_midi_mt32_to_gm(midi_bytes: bytes) -> bytes | None:
    """Rewrite a standard MIDI file for General MIDI players, with :data:`U7_GM_PROGRAMS`
    before the closest match (:func:`titan.midi.to_general_midi`). ``None`` when it isn't
    a MIDI file."""
    try:
        song = Song.from_bytes(midi_bytes)
    except InvalidDataError:
        return None
    return to_general_midi(song, programs=U7_GM_PROGRAMS).to_bytes()


def _write_midi_export(
    outdir: str,
    base: str,
    tag: str,
    payload: bytes,
    *,
    gm_mode: bool,
    out_ext: str,
) -> bool:
    """Write one exported MIDI file after optional GM conversion."""
    out_path = os.path.join(outdir, f"{tag}_{base}{out_ext}")
    out_bytes = convert_midi_mt32_to_gm(payload) if gm_mode else payload
    if not out_bytes:
        return False
    with open(out_path, "wb") as f:
        f.write(out_bytes)
    return True


def _process_music_record(
    rec: bytes,
    *,
    idx: int,
    outdir: str,
    base: str,
    gm_mode: bool,
    out_ext: str,
    convert_xmidi: bool,
) -> int:
    """Handle a single U7 music archive record and return files written."""
    if not rec:
        return 0

    tag = f"{idx:04d}"

    if rec[:4] == _MIDI_MAGIC:
        return (
            1
            if _write_midi_export(
                outdir,
                base,
                tag,
                rec,
                gm_mode=gm_mode,
                out_ext=out_ext,
            )
            else 0
        )

    if rec[:4] != _XMIDI_FORM:
        return 0

    if not convert_xmidi:
        out_path = os.path.join(outdir, f"{tag}_{base}.xmi")
        with open(out_path, "wb") as f:
            f.write(rec)
        return 1

    midi_bytes = XMIDIConverter.convert(rec)
    if not midi_bytes:
        return 0

    return (
        1
        if _write_midi_export(
            outdir,
            base,
            tag,
            midi_bytes,
            gm_mode=gm_mode,
            out_ext=out_ext,
        )
        else 0
    )


def extract_music(
    filepath: str,
    outdir: str,
    *,
    convert_xmidi: bool = True,
    target: str = "mt32",
) -> int:
    """Extract music tracks from a U7 music Flex archive.

    Records that start with ``MThd`` are saved as ``.MID``.  Records that
    start with ``FORM`` (XMIDI) are converted to standard MIDI when
    *convert_xmidi* is ``True``, otherwise saved as ``.xmi``.

    ``target`` controls export style:

    - ``"mt32"``: preserve original track data, write ``.MID``
    - ``"gm"``: rewrite for General MIDI compatibility, write ``.MID``

    Returns the number of tracks written.
    """
    archive = U7FlexArchive.from_file(filepath)
    base = Path(filepath).stem
    os.makedirs(outdir, exist_ok=True)
    gm_mode = target.lower() == "gm"
    out_ext = ".MID"

    written = 0

    for idx, rec in enumerate(archive.records):
        written += _process_music_record(
            rec,
            idx=idx,
            outdir=outdir,
            base=base,
            gm_mode=gm_mode,
            out_ext=out_ext,
            convert_xmidi=convert_xmidi,
        )

    return written


def convert_xmidi_file(filepath: str, outdir: str, *, target: str = "mt32") -> bool:
    """Convert a standalone XMIDI file (e.g. ``A_SEND.XMI``) to MIDI. One that holds
    several pieces (``ENDSCORE.XMI``) becomes a file for each: ``ENDSCORE_1.MID``.

    Returns ``True`` on success.
    """
    with open(filepath, "rb") as f:
        data = f.read()

    sequences = XMIDIConverter.sequences(data)
    if not sequences:
        return False

    base = Path(filepath).stem
    os.makedirs(outdir, exist_ok=True)
    for number, midi_bytes in enumerate(sequences):
        if target.lower() == "gm":
            midi_bytes = convert_midi_mt32_to_gm(midi_bytes) or midi_bytes
        end = f"_{number}" if len(sequences) > 1 else ""
        Path(outdir, f"{base}{end}.MID").write_bytes(midi_bytes)
    return True
