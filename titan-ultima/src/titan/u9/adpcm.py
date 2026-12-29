"""
EA-XA ADPCM decoders for Ultima 9: Ascension's ``music/*.flx`` and
``sfx.flx`` entries.

``U9SoundRecord.encoding_type == 1`` ("ADPCM") entries are a differential
predictive codec (EA-XA / EA ADPCM v1, per vgmstream's naming) built on
the same predictor coefficient table for both channel layouts, but with
two genuinely different block shapes depending on channel count:

- **Stereo** (:func:`decode_stereo`, ``music.flx``): 30 input bytes ->
  112 bytes (56 int16 samples) of interleaved stereo PCM per block.
  Reverse-engineered from this project's own
  ``u9decode_python_reimplementation_guide.md`` (a companion guide to
  the ``u9decode`` C tool's music decoder), then corrected and validated
  directly against real ``music.flx`` data:

  - The guide's claimed payload layout (a 4-byte field + 56-byte
    filename, audio starting immediately after at +0x3C) does not match
    this game copy's actual container: real
    ``music.flx``/``sfx.flx``/``Speech.flx`` entries all share the same
    0x3C-byte sound-record header documented in :mod:`titan.u9.sound`
    (with explicit ``data_length``/``frequency``/``bits``/``channels``/
    ``encoding_type`` fields, cross-validated with zero mismatches
    across hundreds of real entries). The block decode *algorithm* the
    guide describes, however, is correct once paired with that header:
    tested against 10 real ``music.flx`` tracks, every one decoded with
    zero coefficient errors, zero payload misalignment, zero sample
    clipping, and sample ranges consistent with real audio --
    independently re-verified by decoding one output WAV with
    vgmstream (matched expected sample rate/channels/duration exactly).

- **Mono** (:func:`decode_mono`, ``sfx.flx``): 15 input bytes -> 56
  bytes (28 int16 samples) per block -- a separate, simpler block shape
  that :func:`decode_stereo` cannot handle (applying the stereo
  algorithm to mono data produces frequent invalid-coefficient errors
  and heavy clipping, confirmed by testing before this function
  existed). Validated bit-exact (zero sample difference, matching
  sample counts) against 9 diverse real ``sfx.flx`` entries independently
  decoded with vgmstream (which identifies the format as "Electronic
  Arts EA-XA 4-bit ADPCM v1 (mono/interleave)").

Predictor coefficients (fixed-point, applied per :func:`_decode_pair`,
shared by both block shapes)::

    COEFF_A = [0, 240, 460, 392]
    COEFF_B = [0, 0, -208, -220]

Per-block layout, stereo (30 bytes in)::

    byte 0: high nibble = left coeff_idx (0-3), low nibble = right coeff_idx
    byte 1: high nibble = left shift,           low nibble = right shift
    bytes 2..29: 14 steps of (left_byte, right_byte), each byte's high/low
                 nibble giving 2 samples per channel per step

Per-block layout, mono (15 bytes in)::

    byte 0: high nibble = coeff_idx (0-3), low nibble = shift
    bytes 1..14: 14 bytes, each byte's high nibble = one sample, low
                 nibble = the next sample (2 samples per byte, 28 total)

Example::

    from titan.u9.adpcm import decode_stereo, decode_mono

    pcm16_bytes = decode_stereo(record.payload)  # interleaved L/R int16 LE
    pcm16_bytes = decode_mono(record.payload)    # mono int16 LE
"""

from __future__ import annotations

__all__ = [
    "decode_stereo",
    "decode_mono",
    "AdpcmDecodeError",
    "BLOCK_SIZE_IN",
    "BLOCK_SIZE_OUT_SAMPLES",
    "BLOCK_SIZE_IN_MONO",
    "BLOCK_SIZE_OUT_SAMPLES_MONO",
]

from array import array

import numpy as np

from titan.errors import InvalidDataError

BLOCK_SIZE_IN = 30
BLOCK_SIZE_OUT_SAMPLES = 56  # 28 stereo frames per block

BLOCK_SIZE_IN_MONO = 15
BLOCK_SIZE_OUT_SAMPLES_MONO = 28

COEFF_A = (0, 240, 460, 392)
COEFF_B = (0, 0, -208, -220)


class AdpcmDecodeError(InvalidDataError):
    """Raised when a block's coefficient index is out of the valid 0-3 range."""


_DELTAS = tuple(
    tuple(((n - 16 if n & 8 else n) << (20 - shift)) + 0x80 for n in range(16))
    for shift in range(16)
)
"""What a nibble adds to a sample, by the block's shift: signed, and rounded."""


def _decode_channel(
    coefficients: np.ndarray, shifts: np.ndarray, nibbles: np.ndarray
) -> np.ndarray:
    """One channel's samples: a coefficient, a shift and a row of nibbles per block. The
    last two samples carry over from block to block."""
    out = array("h")
    append = out.append
    data = nibbles.tobytes()
    width = nibbles.shape[1]
    last = before = 0
    for block, (index, shift) in enumerate(zip(coefficients.tolist(), shifts.tolist())):
        a, b, deltas = COEFF_A[index], COEFF_B[index], _DELTAS[shift]
        for nibble in data[block * width : (block + 1) * width]:
            sample = (deltas[nibble] + last * a + before * b) >> 8
            if sample > 32767:
                sample = 32767
            elif sample < -32768:
                sample = -32768
            append(sample)
            before = last
            last = sample
    return np.array(out, "<i2")


def _blocks(payload: bytes, size: int) -> np.ndarray:
    count = len(payload) // size
    return np.frombuffer(payload, np.uint8, count * size).reshape(count, size)


def decode_stereo(payload: bytes) -> bytes:
    """
    Decode a stereo ADPCM payload (``encoding_type == 1``, 2 channels) to
    interleaved 16-bit little-endian PCM bytes.

    Any trailing bytes that don't form a complete 30-byte block are
    silently dropped (every real ``music.flx`` entry checked divided
    evenly; see the module docstring).
    """
    blocks = _blocks(payload, BLOCK_SIZE_IN)
    left, right = blocks[:, 0] >> 4, blocks[:, 0] & 0xF
    wrong = np.flatnonzero((left > 3) | (right > 3))
    if len(wrong):
        first = wrong[0]
        raise AdpcmDecodeError(
            f"invalid coefficient index: left={left[first]} right={right[first]}"
        )
    samples = blocks[:, 2:]
    channels = (
        _decode_channel(left, blocks[:, 1] >> 4, samples >> 4),
        _decode_channel(right, blocks[:, 1] & 0xF, samples & 0xF),
    )
    return np.stack(channels, axis=1).tobytes()


def decode_mono(payload: bytes) -> bytes:
    """
    Decode a mono ADPCM payload (``encoding_type == 1``, 1 channel) to
    16-bit little-endian PCM bytes.

    Any trailing bytes that don't form a complete 15-byte block are
    silently dropped (every real ``sfx.flx`` mono entry checked divided
    evenly; see the module docstring).
    """
    blocks = _blocks(payload, BLOCK_SIZE_IN_MONO)
    coefficients = blocks[:, 0] >> 4
    wrong = coefficients[coefficients > 3]
    if len(wrong):
        raise AdpcmDecodeError(f"invalid coefficient index: {wrong[0]}")
    samples = blocks[:, 1:]
    nibbles = np.stack((samples >> 4, samples & 0xF), axis=2)
    return _decode_channel(
        coefficients,
        blocks[:, 0] & 0xF,
        nibbles.reshape(-1, BLOCK_SIZE_OUT_SAMPLES_MONO),
    ).tobytes()
