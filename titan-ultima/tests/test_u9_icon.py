"""Tests for titan.u9.icon's "claimed by a mesh vs. not" 2D icon split.

The model records are built by hand in the layout validated in
test_u9_model.py (see that file's module docstring for the real-data
cross-check), in the FLX container validated in test_u9_flx_archive.py.
"""

from __future__ import annotations

import struct
import unittest

from titan.u9.flx_archive import U9FlxArchive
from titan.u9.icon import icon_entry_indices, used_texture_ids
from titan.u9.model import (
    INVISIBLE_TEXTURE_ID,
    U9Model,
    U9ModelError,
    material_texture_ids,
)

# ---------------------------------------------------------------------------
# Archive-level fixtures: real binary, same layout as test_u9_model.py /
# test_u9_flx_archive.py (kept minimal -- one material, one triangle).
# ---------------------------------------------------------------------------

MODEL_HEADER_SIZE = 0x90
LIMB_HEADER_SIZE = 0x30
LOD_HEADER_SIZE = 0x7C
FACE_SIZE = 0x7C
MATERIAL_SIZE = 0x18
DIR_OFFSET = 0x80


def _model_header(lods: int = 1) -> bytes:
    data = (
        struct.pack("<II", 1, lods)
        + struct.pack("<3f", 0, 0, 0)
        + struct.pack("<2f", 0, 0)
        + struct.pack("<3f", 0, 0, 0)
        + struct.pack("<f", 1.0)
        + struct.pack("<f", 0)
        + struct.pack("<3f", -1, -1, -1)
        + struct.pack("<3f", 1, 1, 1)
        + struct.pack("<4I", 100, 200, 300, 400)
        + struct.pack("<3f", 0, 0, 0)
    )
    return data + b"\x00" * (MODEL_HEADER_SIZE - len(data))


def _limb_header_bytes() -> bytes:
    return (
        struct.pack("<II", 1, 1)
        + struct.pack("<3f", 1, 1, 1)
        + struct.pack("<3f", 0, 0, 0)
        + struct.pack("<4f", 1, 0, 0, 0)
    )


def _corner_bytes(vertex_index: int, uv: tuple[float, float]) -> bytes:
    return (
        struct.pack("<II", vertex_index, 0)
        + struct.pack("<3f", 0, 0, 1)
        + struct.pack("<2f", *uv)
    )


def _face_bytes() -> bytes:
    data = b"".join(_corner_bytes(i, (float(i), 0.0)) for i in range(3))
    data += (
        struct.pack("<II", 0, 0) + struct.pack("<3f", 0, 0, 1) + struct.pack("<f", 0.0)
    )
    data += struct.pack("<I", 0) + bytes((255, 255, 255, 255)) + b"\x00" * 8
    assert len(data) == FACE_SIZE
    return data


def _material_bytes(texture_id: int, faces: int) -> bytes:
    data = struct.pack("<6H", texture_id, 0, 0, 0, 0, faces)
    data += bytes([255, 255, 0, 0, 0, 0, 0, 0]) + struct.pack("<I", 0)
    assert len(data) == MATERIAL_SIZE
    return data


def _lod_bytes(*texture_ids: int) -> bytes:
    """One triangle, and a material for each of *texture_ids*; the first covers it."""
    face_bytes = _face_bytes()
    vertex_bytes = b"".join(
        struct.pack("<3f", *v)
        for v in ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    )
    material_bytes = b"".join(
        _material_bytes(texture_id, faces=not number)
        for number, texture_id in enumerate(texture_ids)
    )
    faces_off = LOD_HEADER_SIZE
    vertices_off = faces_off + len(face_bytes)
    materials_off = vertices_off + len(vertex_bytes)
    sorted_list = struct.pack("<3h", -1, 0, -1)
    sorted_offsets = tuple(
        materials_off + len(material_bytes) + index * len(sorted_list)
        for index in range(4)
    )
    mesh_size = (
        LOD_HEADER_SIZE
        + len(face_bytes)
        + len(vertex_bytes)
        + len(material_bytes)
        + len(sorted_list) * 4
    )

    lod_header = (
        struct.pack("<I", mesh_size)
        + struct.pack("<I", 0)
        + struct.pack("<I", 0)
        + struct.pack("<3f", 0, 0, 0)
        + struct.pack("<f", 1.0)
        + struct.pack("<3f", -1, -1, -1)
        + struct.pack("<3f", 1, 1, 1)
        + struct.pack("<II", 0, 0)
        + struct.pack("<I", 1)
        + struct.pack("<I", 0)
        + struct.pack("<I", 3)
        + struct.pack("<I", 0)
        + struct.pack("<I", 1)
        + struct.pack("<I", len(texture_ids))
        + struct.pack("<I", faces_off)
        + struct.pack("<I", 0)
        + struct.pack("<I", vertices_off)
        + struct.pack("<I", 0)
        + struct.pack("<I", materials_off)
        + struct.pack("<4I", *sorted_offsets)
        + struct.pack("<I", 0)
    )
    assert len(lod_header) == LOD_HEADER_SIZE
    return (
        lod_header
        + b"\x00\x00\x00\x00"
        + face_bytes
        + vertex_bytes
        + material_bytes
        + sorted_list * 4
    )


def _model_bytes(*lods: tuple[int, ...]) -> bytes:
    """One limb with the given LODs: their materials' textures, ``()`` for no such LOD."""
    offsets = [MODEL_HEADER_SIZE + 4 * (1 + len(lods))]
    body = _limb_header_bytes()
    for texture_ids in lods:
        offsets.append(offsets[0] + len(body))
        body += _lod_bytes(*texture_ids) if texture_ids else bytes(LOD_HEADER_SIZE + 4)
    return _model_header(len(lods)) + struct.pack(f"<{len(offsets)}I", *offsets) + body


def _build_flx(entries_data: list[bytes | None]) -> bytes:
    """Minimal valid FLX archive: header + directory + entry payloads (see test_u9_flx_archive.py)."""
    count = len(entries_data)
    dir_size = count * 8
    header = bytearray(DIR_OFFSET)
    struct.pack_into("<I", header, 0x50, count)
    struct.pack_into("<I", header, 0x54, 2)  # FLX format-version word

    payload = bytearray()
    dir_entries: list[tuple[int, int]] = []
    cursor = DIR_OFFSET + dir_size
    for data in entries_data:
        if data is None:
            dir_entries.append((0, 0))
            continue
        dir_entries.append((cursor, len(data)))
        payload += data
        cursor += len(data)

    directory = bytearray()
    for offset, length in dir_entries:
        directory += struct.pack("<II", offset, length)

    return bytes(header) + bytes(directory) + bytes(payload)


class MaterialTextureIdsTests(unittest.TestCase):
    def test_same_textures_as_a_full_parse(self) -> None:
        for lods in (
            [(42,)],
            [(10, 11), (11, 12)],
            [(5, INVISIBLE_TEXTURE_ID)],
            [(), (7,)],
        ):
            data = _model_bytes(*lods)
            parsed = {
                material.texture_id
                for limb in U9Model.parse(data).limbs
                for lod in limb.lods
                if lod is not None
                for material in lod.materials
                if not material.is_invisible
            }
            self.assertEqual(material_texture_ids(data), parsed)
            self.assertEqual(parsed, {n for lod in lods for n in lod} - {0xFFFF})

    def test_damaged_record(self) -> None:
        data = _model_bytes((1, 2))
        many = bytearray(data)
        struct.pack_into("<II", many, 0, 0xFFFFFFFF, 0xFFFFFFFF)
        for damaged in (b"", bytes(4), data[:0x92], data[:0x100], bytes(many)):
            with self.assertRaises(U9ModelError):
                material_texture_ids(damaged)


class UsedTextureIdsArchiveTests(unittest.TestCase):
    def test_collects_texture_id_from_real_model_bytes(self) -> None:
        sappear = U9FlxArchive(_build_flx([_model_bytes((42,))]))
        self.assertEqual(used_texture_ids(sappear), {42})

    def test_skips_unparseable_model_without_raising(self) -> None:
        sappear = U9FlxArchive(_build_flx([_model_bytes((42,)), b"\x00" * 4]))
        self.assertEqual(used_texture_ids(sappear), {42})


class IconEntryIndicesTests(unittest.TestCase):
    def test_excludes_claimed_includes_unclaimed(self) -> None:
        # texture_id 0 -- an entry's archive index doubles as its texture_id -- is
        # claimed by the model below, so textures entry 0 must be excluded; entry 1 is not.
        sappear = U9FlxArchive(_build_flx([_model_bytes((0,))]))
        textures = U9FlxArchive(_build_flx([b"claimed", b"unclaimed", None]))
        self.assertEqual(icon_entry_indices(sappear, textures), [1])
