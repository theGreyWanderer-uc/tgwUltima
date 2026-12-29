"""Tests for titan.u9.texture's bitmap FLX texture decoder.

Fixtures are hand-built minimal texture-set entries so the exact expected RGBA
bytes can be computed by hand from the known 565/5551/monochrome bit layouts;
see each test's comment for the arithmetic. Broader validation against real game
archives (correct dimensions, and a visually-confirmed "default"
placeholder texture, a fire sprite with correct alpha, and a
grayscale variant) is cited in the module docstring, not repeated here
as synthetic fixtures.
"""

from __future__ import annotations

import struct
import unittest

from titan.u9.palette import U9Palette
from titan.u9.texture import (
    FRAME_TWO_BYTES_PER_PIXEL,
    FORMAT_ALPHA_8,
    FORMAT_ALPHA_INTENSITY_44,
    FORMAT_P8,
    INTENSITY_FLAG,
    SELECTOR_ARGB_1555,
    U9TextureError,
    decode_frame,
    mip_dimensions,
    parse_texture_set,
)

TEXTURE_SET_HEADER_SIZE = 0x10
FRAME_HEADER_SIZE = 0x14


def _build_entry(
    width: int,
    height: int,
    mip_count: int,
    unknown1: int,
    pixel_bytes: bytes,
    *,
    set_unknown: int = 0,
    reserved_0x03: int = 0,
    storage_flags: int = 0,
    anchor_x: int = 0,
    anchor_y: int = 0,
) -> bytes:
    sample_count = sum(
        mip_width * mip_height
        for mip_width, mip_height in mip_dimensions(width, height, mip_count)
    )
    frame_flags = 0x20000000 | unknown1
    if len(pixel_bytes) == sample_count * 2:
        frame_flags |= FRAME_TWO_BYTES_PER_PIXEL
    frame_header = struct.pack("<IIIII", frame_flags, width, height, anchor_x, anchor_y)
    frame_header += b"\x00" * (4 * height)  # row-offset table, unused by the decoder
    frame_data = frame_header + pixel_bytes

    frame_count = 1
    frame_offset = (
        TEXTURE_SET_HEADER_SIZE + frame_count * 8
    )  # directly follows the frame directory
    frame_dir = struct.pack("<II", frame_offset, len(frame_data))
    header = struct.pack(
        "<HBBHHII",
        width,
        mip_count,
        reserved_0x03,
        height,
        storage_flags,
        frame_count,
        set_unknown,
    )
    return header + frame_dir + frame_data


class DecodeFrame565Tests(unittest.TestCase):
    def test_pure_red_green_blue_pixels(self) -> None:
        # 565: bits [15:11]=R(5), [10:5]=G(6), [4:0]=B(5). unknown1 bit 8 = 0 -> not transparent -> 565 path.
        red = 0b1111100000000000  # R=31
        green = 0b0000011111100000  # G=63
        blue = 0b0000000000011111  # B=31
        pixels = struct.pack("<3H", red, green, blue)
        entry = _build_entry(
            width=3, height=1, mip_count=0, unknown1=0x0000, pixel_bytes=pixels
        )

        frame = decode_frame(entry)
        self.assertFalse(frame.is_transparent)
        self.assertEqual(frame.width, 3)
        self.assertEqual(frame.height, 1)
        self.assertEqual(
            frame.pixels_rgba,
            bytes([255, 0, 0, 255]) + bytes([0, 255, 0, 255]) + bytes([0, 0, 255, 255]),
        )


class DecodeFrame5551Tests(unittest.TestCase):
    def test_alpha_bit_and_color_channels(self) -> None:
        # 5551: bit 15 = alpha, bits [14:10]=R(5), [9:5]=G(5), [4:0]=B(5).
        # pixel-format code 1 selects ARGB1555 on a two-byte frame.
        opaque_red = 0b1_11111_00000_00000  # a=1, R=31
        transparent_blue = 0b0_00000_00000_11111  # a=0, B=31
        pixels = struct.pack("<2H", opaque_red, transparent_blue)
        entry = _build_entry(
            width=2, height=1, mip_count=0, unknown1=0x0100, pixel_bytes=pixels
        )

        frame = decode_frame(entry)
        self.assertTrue(frame.is_transparent)
        self.assertEqual(
            frame.pixels_rgba, bytes([255, 0, 0, 255]) + bytes([0, 0, 255, 0])
        )


class DecodeFrameMonochromeTests(unittest.TestCase):
    def test_single_byte_becomes_gray_opaque_pixel(self) -> None:
        # is_8bit is inferred: frame_length - header_size must equal width*height exactly (1 byte/pixel).
        pixels = bytes([128])
        entry = _build_entry(
            width=1, height=1, mip_count=0, unknown1=0x0000, pixel_bytes=pixels
        )

        frame = decode_frame(entry)
        self.assertEqual(frame.pixels_rgba, bytes([128, 128, 128, 255]))


class DecodeFramePalettedTests(unittest.TestCase):
    def test_byte_used_as_palette_index_when_palette_given(self) -> None:
        # same is_8bit fixture as the grayscale test above, but with a palette this
        # time -- the raw byte (128) must be used as an *index*, not an intensity.
        palette_data = bytearray(256 * 4)
        palette_data[128 * 4 : 128 * 4 + 4] = bytes(
            [200, 100, 50, 0]
        )  # index 128 -> a distinct color
        palette = U9Palette(bytes(palette_data))

        pixels = bytes([128])
        entry = _build_entry(
            width=1, height=1, mip_count=0, unknown1=0x0000, pixel_bytes=pixels
        )

        frame = decode_frame(entry, palette=palette)
        self.assertEqual(frame.pixels_rgba, bytes([200, 100, 50, 255]))

    def test_no_palette_falls_back_to_grayscale(self) -> None:
        pixels = bytes([64])
        entry = _build_entry(
            width=1, height=1, mip_count=0, unknown1=0x0000, pixel_bytes=pixels
        )

        frame = decode_frame(entry)
        self.assertEqual(frame.pixels_rgba, bytes([64, 64, 64, 255]))

    def test_only_index_254_is_transparent(self) -> None:
        palette_data = bytearray(256 * 4)
        palette_data[247 * 4 : 247 * 4 + 3] = bytes((128, 128, 128))
        palette_data[254 * 4 : 254 * 4 + 3] = bytes((128, 128, 128))
        entry = _build_entry(2, 1, 0, 0, bytes((247, 254)))
        frame = decode_frame(entry, palette=U9Palette(bytes(palette_data)))
        self.assertEqual(frame.pixels_rgba[:4], bytes((128, 128, 128, 255)))
        self.assertEqual(frame.pixels_rgba[4:], bytes((128, 128, 128, 0)))

    def test_transparency_key_survives_grayscale_fallback(self) -> None:
        entry = _build_entry(1, 1, 0, 0, bytes((254,)))
        frame = decode_frame(entry)
        self.assertEqual(frame.pixels_rgba, bytes((254, 254, 254, 0)))

    def test_disabled_transparency_test_keeps_index_254_opaque(self) -> None:
        entry = _build_entry(1, 1, 0, 0x40000000, bytes((254,)))
        frame = decode_frame(entry)
        self.assertEqual(frame.pixels_rgba, bytes((254, 254, 254, 255)))


class DecodeFrameRgb565KeyTests(unittest.TestCase):
    def test_stored_rgb565_key_becomes_transparent_when_enabled(self) -> None:
        key = 0x07E0
        entry = _build_entry(1, 1, 0, key << 12, struct.pack("<H", key))
        frame = decode_frame(entry)
        self.assertEqual(frame.pixels_rgba, bytes((0, 255, 0, 0)))

    def test_disabled_rgb565_key_stays_opaque(self) -> None:
        key = 0x07E0
        entry = _build_entry(1, 1, 0, 0x40000000 | (key << 12), struct.pack("<H", key))
        frame = decode_frame(entry)
        self.assertEqual(frame.pixels_rgba, bytes((0, 255, 0, 255)))


class DecodeFrameEdgeCaseTests(unittest.TestCase):
    def test_frame_index_out_of_range_raises(self) -> None:
        entry = _build_entry(
            width=1, height=1, mip_count=0, unknown1=0, pixel_bytes=bytes([0, 0])
        )
        with self.assertRaises(U9TextureError):
            decode_frame(entry, frame_index=5)

    def test_too_small_entry_raises(self) -> None:
        with self.assertRaises(U9TextureError):
            decode_frame(b"\x00" * 4)

    def test_compression_1_decodes_as_bc1(self) -> None:
        # bitmapC.flx's compression=1 is BC1/DXT1, confirmed on real data: all
        # 2,029 sampled frames match a BC1 base plus mip chain byte-for-byte in
        # size. A 4x4 block is 8 bytes; here both endpoints are red, so every
        # texel decodes to red.
        block = struct.pack("<HHI", 0xF800, 0xF800, 0)
        entry = bytearray(
            _build_entry(width=4, height=4, mip_count=0, unknown1=0, pixel_bytes=block)
        )
        struct.pack_into("<H", entry, 0x06, 1)
        frame = decode_frame(bytes(entry))
        self.assertEqual((frame.width, frame.height), (4, 4))
        self.assertEqual(frame.pixels_rgba[:4], bytes((255, 0, 0, 255)))

    def test_bc1_blends_and_cuts_partial_blocks(self) -> None:
        # Five pixels wide needs two blocks, of which the second gives one column.
        # First endpoint larger: four colours. Otherwise three, and transparent.
        four = struct.pack("<HHI", 0xFFFF, 0x0000, 0b11_10_01_00)
        three = struct.pack("<HHI", 0x0000, 0xFFFF, 0b10 | 0b11 << 8)
        entry = _build_entry(
            width=5,
            height=2,
            mip_count=0,
            unknown1=0,
            pixel_bytes=four + three,
            storage_flags=1,
        )
        frame = decode_frame(entry)
        pixels = [tuple(frame.pixels_rgba[i : i + 4]) for i in range(0, 40, 4)]
        self.assertEqual(
            [p[0] for p in pixels[:5]], [255, 0, (2 * 255) // 3, 255 // 3, 255 // 2]
        )
        self.assertEqual(pixels[5:9], [(255, 255, 255, 255)] * 4)
        self.assertEqual(pixels[9], (0, 0, 0, 0))
        self.assertTrue(frame.is_transparent)

    def test_truncated_bc1_raises(self) -> None:
        entry = bytearray(
            _build_entry(
                width=4, height=4, mip_count=0, unknown1=0, pixel_bytes=b"\x00\x00"
            )
        )
        struct.pack_into("<H", entry, 0x06, 1)
        with self.assertRaises(U9TextureError):
            decode_frame(bytes(entry))

    def test_unknown_compression_still_raises(self) -> None:
        # only 0 (raw) and 1 (BC1) are known; anything else must not be guessed at
        entry = bytearray(
            _build_entry(
                width=1, height=1, mip_count=0, unknown1=0, pixel_bytes=bytes([0, 0])
            )
        )
        struct.pack_into("<H", entry, 0x06, 9)
        with self.assertRaises(U9TextureError):
            decode_frame(bytes(entry))


class TextureStructureTests(unittest.TestCase):
    def test_parses_set_frame_and_row_table_metadata(self) -> None:
        entry = _build_entry(
            width=2,
            height=2,
            mip_count=0,
            unknown1=0x00D1,
            pixel_bytes=bytes(4),
            set_unknown=0x00066000,
        )
        texture_set = parse_texture_set(entry)
        self.assertEqual((texture_set.frame_width, texture_set.frame_height), (2, 2))
        self.assertEqual(texture_set.frame_count, 1)
        self.assertEqual(texture_set.unknown, 0x00066000)
        self.assertEqual(texture_set.frames[0].flags, 0x200000D1)
        self.assertEqual(texture_set.frames[0].unknown_word, 0x2000)
        self.assertEqual(texture_set.frames[0].row_offsets, (0, 0))

    def test_parses_reserved_playback_format_and_anchor_fields(self) -> None:
        playback = 2 | (1 << 3) | (15 << 4) | (7 << 12) | (6 << 16)
        playback |= (1 << 20) | (4 << 24)
        entry = _build_entry(
            2,
            1,
            0,
            0x0100,
            bytes(4),
            set_unknown=playback,
            reserved_0x03=0xA5,
            anchor_x=12,
            anchor_y=34,
        )
        texture_set = parse_texture_set(entry)
        frame = texture_set.frames[0]
        self.assertEqual(texture_set.reserved_0x03, 0xA5)
        self.assertEqual(texture_set.animation_mode_code, 2)
        self.assertTrue(texture_set.playback_reverse)
        self.assertEqual(texture_set.playback_rate, 15)
        self.assertEqual(
            (texture_set.width_exponent, texture_set.height_exponent), (7, 6)
        )
        self.assertEqual(
            (texture_set.default_first_frame, texture_set.default_last_frame), (1, 4)
        )
        self.assertEqual(texture_set.playback_status, "out_of_range")
        self.assertEqual((frame.anchor_x, frame.anchor_y), (12, 34))
        self.assertEqual(frame.pixel_format_code, 1)
        self.assertTrue(frame.two_bytes_per_pixel)
        self.assertEqual(frame.header_raw, entry[0x18:0x2C])

    def test_stored_depth_flag_controls_raw_payload_validation(self) -> None:
        entry = bytearray(_build_entry(1, 1, 0, 0, bytes((7,))))
        struct.pack_into(
            "<I",
            entry,
            0x18,
            struct.unpack_from("<I", entry, 0x18)[0] | FRAME_TWO_BYTES_PER_PIXEL,
        )
        with self.assertRaisesRegex(U9TextureError, "stored two-byte depth flag"):
            decode_frame(bytes(entry))

    def test_mip_dimensions_halves_each_axis_and_floors_at_one(self) -> None:
        self.assertEqual(mip_dimensions(7, 5, 3), ((7, 5), (3, 2), (1, 1), (1, 1)))

    def test_frame_range_must_stay_inside_entry(self) -> None:
        entry = bytearray(_build_entry(1, 1, 0, 0, bytes((0,))))
        struct.pack_into("<I", entry, 0x14, 1000)
        with self.assertRaisesRegex(U9TextureError, "lies outside"):
            parse_texture_set(bytes(entry))


class MipLevelTests(unittest.TestCase):
    def test_decodes_stored_8_bit_mip(self) -> None:
        payload = bytes(4 * 4) + bytes((7,)) * (2 * 2) + bytes((9,))
        entry = _build_entry(4, 4, 2, 0, payload)
        level = decode_frame(entry, mip_level=1)
        self.assertEqual((level.width, level.height, level.mip_level), (2, 2, 1))
        self.assertEqual(level.pixels_rgba, bytes((7, 7, 7, 255)) * 4)

    def test_decodes_stored_rgb565_mip(self) -> None:
        red = struct.pack("<H", 0xF800)
        green = struct.pack("<H", 0x07E0)
        blue = struct.pack("<H", 0x001F)
        payload = red * (4 * 4) + green * (2 * 2) + blue
        entry = _build_entry(4, 4, 2, 0, payload)
        level = decode_frame(entry, selector=FORMAT_P8, mip_level=2)
        self.assertEqual((level.width, level.height, level.mip_level), (1, 1, 2))
        self.assertEqual(level.pixels_rgba, bytes((0, 0, 255, 255)))

    def test_decodes_stored_bc1_mip(self) -> None:
        black = struct.pack("<HHI", 0, 0, 0)
        red = struct.pack("<HHI", 0xF800, 0xF800, 0)
        green = struct.pack("<HHI", 0x07E0, 0x07E0, 0)
        payload = black * 4 + red + green
        entry = bytearray(_build_entry(8, 8, 2, 0, payload))
        struct.pack_into("<H", entry, 0x06, 1)
        level = decode_frame(bytes(entry), mip_level=2)
        self.assertEqual((level.width, level.height, level.mip_level), (2, 2, 2))
        self.assertEqual(level.pixels_rgba, bytes((0, 255, 0, 255)) * 4)

    def test_mip_level_out_of_range_raises(self) -> None:
        entry = _build_entry(2, 2, 0, 0, bytes(4))
        with self.assertRaisesRegex(U9TextureError, "mip_level 1 out of range"):
            decode_frame(entry, mip_level=1)


class IntensityMaskTests(unittest.TestCase):
    """8-bit frames are two different formats sharing one byte-per-texel size.

    The engine selects between paletted (P_8) and intensity (ALPHA_8) from a
    descriptor byte that is not in the archive, so a payload-length test alone
    cannot tell them apart -- both are one byte per texel. Bit 9 of the frame
    flags is the file-side correlate: on shipped data the 10,470 frames that
    carry it average an index step of ~5 between adjacent texels (a ramp) and
    the 12,254 without it average ~22 (unrelated palette indices). Sparkles,
    lightning and the pentagram glow are all on the mask side, and running them
    through ``ankh.pal`` yields rainbow confetti.
    """

    @staticmethod
    def _palette() -> U9Palette:
        raw = bytearray(1024)
        raw[4:7] = bytes((255, 0, 0))  # index 1 is red
        return U9Palette(bytes(raw))

    def _frame(self, flags: int, pixels: bytes):
        entry = _build_entry(
            width=2, height=1, mip_count=0, unknown1=flags, pixel_bytes=pixels
        )
        return decode_frame(entry, 0, self._palette())

    def test_format_code_2_selects_alpha_intensity_44(self) -> None:
        frame = self._frame(INTENSITY_FLAG, bytes((1, 200)))
        self.assertTrue(frame.is_intensity)
        self.assertEqual(frame.pixels_rgba[:4], bytes((17, 17, 17, 0)))
        self.assertEqual(frame.pixels_rgba[4:8], bytes((136, 136, 136, 204)))

    def test_without_bit_9_the_palette_is_applied(self) -> None:
        frame = self._frame(0, bytes((1, 0)))
        self.assertFalse(frame.is_intensity)
        self.assertEqual(frame.pixels_rgba[:4], bytes((255, 0, 0, 255)))

    def test_intensity_ignores_a_supplied_palette(self) -> None:
        with_palette = self._frame(INTENSITY_FLAG, bytes((1, 2)))
        entry = _build_entry(
            width=2,
            height=1,
            mip_count=0,
            unknown1=INTENSITY_FLAG,
            pixel_bytes=bytes((1, 2)),
        )
        without = decode_frame(entry, 0, None)
        self.assertEqual(with_palette.pixels_rgba, without.pixels_rgba)

    def test_coverage_lands_in_alpha(self) -> None:
        frame = self._frame(INTENSITY_FLAG, bytes((0, 255)))
        self.assertEqual(frame.pixels_rgba[3], 0)
        self.assertEqual(frame.pixels_rgba[7], 255)

    def test_format_code_2_selects_alpha_intensity_88_on_two_byte_frames(self) -> None:
        entry = _build_entry(
            width=2,
            height=1,
            mip_count=0,
            unknown1=INTENSITY_FLAG,
            pixel_bytes=bytes((10, 20, 30, 40)),
        )
        frame = decode_frame(entry)
        self.assertTrue(frame.is_intensity)
        self.assertEqual(
            frame.pixels_rgba,
            bytes((10, 10, 10, 20, 30, 30, 30, 40)),
        )


class FormatSelectorTests(unittest.TestCase):
    """The engine's own selector, from sdInfo, beats the bit-9 correlate.

    ``sdInfo`` field 0 byte 1 is the descriptor byte the renderer switches on:
    0 is P_8, 2 is ALPHA_INTENSITY_44, 3 is ALPHA_8. It agrees with bit 9 about
    mask-versus-paletted on all 22,724 shipped 8-bit frames, but only the
    selector separates the two mask formats -- both set bit 9, so the 42
    ALPHA_INTENSITY_44 frames decode as flat masks without it.
    """

    @staticmethod
    def _palette() -> U9Palette:
        raw = bytearray(1024)
        raw[4:7] = bytes((255, 0, 0))  # index 1 is red
        return U9Palette(bytes(raw))

    def _entry(self, flags: int, pixels: bytes) -> bytes:
        return _build_entry(
            width=2, height=1, mip_count=0, unknown1=flags, pixel_bytes=pixels
        )

    def test_selector_3_is_a_plain_mask(self) -> None:
        frame = decode_frame(
            self._entry(INTENSITY_FLAG, bytes((0x10, 0xFF))),
            0,
            self._palette(),
            selector=FORMAT_ALPHA_8,
        )
        self.assertTrue(frame.is_intensity)
        self.assertEqual(frame.pixels_rgba[:4], bytes((0x10, 0x10, 0x10, 0x10)))

    def test_selector_2_splits_the_byte_into_nibbles(self) -> None:
        # high nibble is alpha, low nibble intensity; each scaled by 17
        frame = decode_frame(
            self._entry(INTENSITY_FLAG, bytes((0xF0, 0x0F))),
            0,
            self._palette(),
            selector=FORMAT_ALPHA_INTENSITY_44,
        )
        self.assertTrue(frame.is_intensity)
        self.assertEqual(frame.pixels_rgba[:4], bytes((0, 0, 0, 255)))
        self.assertEqual(frame.pixels_rgba[4:8], bytes((255, 255, 255, 0)))

    def test_selector_0_uses_the_palette_even_with_bit_9_set(self) -> None:
        # the selector is authoritative; bit 9 is only consulted without one
        frame = decode_frame(
            self._entry(INTENSITY_FLAG, bytes((1, 1))),
            0,
            self._palette(),
            selector=FORMAT_P8,
        )
        self.assertFalse(frame.is_intensity)
        self.assertEqual(frame.pixels_rgba[:4], bytes((255, 0, 0, 255)))

    def test_without_a_selector_bit_9_still_decides(self) -> None:
        frame = decode_frame(
            self._entry(INTENSITY_FLAG, bytes((5, 6))), 0, self._palette()
        )
        self.assertTrue(frame.is_intensity)
        self.assertEqual(frame.pixels_rgba[:4], bytes((85, 85, 85, 0)))

    def test_invalid_one_byte_selector_is_rejected(self) -> None:
        with self.assertRaisesRegex(U9TextureError, "one-byte pixel format code 1"):
            decode_frame(
                self._entry(INTENSITY_FLAG, bytes((1, 1))),
                0,
                self._palette(),
                selector=1,
            )

    def test_invalid_two_byte_selector_is_rejected(self) -> None:
        entry = _build_entry(
            width=2, height=1, mip_count=0, unknown1=0, pixel_bytes=bytes(4)
        )
        with self.assertRaisesRegex(U9TextureError, "two-byte pixel format code 3"):
            decode_frame(entry, 0, selector=FORMAT_ALPHA_8)


class SixteenBitSelectorTests(unittest.TestCase):
    """565 versus 1555 is decided by the selector, not the frame flag.

    The community documentation describes U9's 16-bit textures as a fixed
    5/5/5/1, which is wrong -- most are 565. What decides it is the same
    ``sdInfo`` descriptor byte that picks between the one-byte formats: on a
    16-bit frame, selector 1 means ARGB_1555 and anything else means RGB_565.

    Measured over all 17,720 shipped 16-bit frames, that agrees with the frame
    header's transparency flag on **17,718 (99.99%)**. The two exceptions are
    frame 1 of ``bitmap16`` entries 1623 and 6146, whose header words read
    ``flags=0x6500, u2=0x2656`` where all fourteen sibling frames read
    ``0x0400, 0x6000`` -- corrupt words in an otherwise uniform entry, not a
    format signal. So the two keys never *meaningfully* disagree; the selector
    is preferred because it lives per entry and survives that damage, while the
    per-frame flag does not.
    """

    RED_565 = 0b11111_000000_00000
    RED_1555 = 0b1_11111_00000_00000

    def _frame(self, flags: int, pixel: int, **kw):
        entry = _build_entry(
            width=1,
            height=1,
            mip_count=0,
            unknown1=flags,
            pixel_bytes=struct.pack("<H", pixel),
        )
        return decode_frame(entry, 0, **kw)

    def test_selector_1_decodes_as_1555(self) -> None:
        frame = self._frame(0x0000, self.RED_1555, selector=SELECTOR_ARGB_1555)
        self.assertEqual(frame.pixels_rgba, bytes((255, 0, 0, 255)))

    def test_selector_0_decodes_as_565(self) -> None:
        frame = self._frame(0x0100, self.RED_565, selector=FORMAT_P8)
        self.assertEqual(frame.pixels_rgba, bytes((255, 0, 0, 255)))

    def test_selector_overrides_a_contradicting_transparency_flag(self) -> None:
        # exactly the shipped case: flag says 1555, selector says 565.
        # Reading the flag gives a different pixel; the selector must win.
        by_selector = self._frame(0x0100, self.RED_565, selector=FORMAT_P8)
        by_flag = self._frame(0x0100, self.RED_565)
        self.assertNotEqual(by_selector.pixels_rgba, by_flag.pixels_rgba)
        self.assertEqual(by_selector.pixels_rgba, bytes((255, 0, 0, 255)))

    def test_without_a_selector_the_flag_still_decides(self) -> None:
        opaque = self._frame(0x0000, self.RED_565)
        transparent = self._frame(0x0100, self.RED_1555)
        self.assertEqual(opaque.pixels_rgba, bytes((255, 0, 0, 255)))
        self.assertEqual(transparent.pixels_rgba, bytes((255, 0, 0, 255)))

    def test_the_alpha_bit_only_exists_in_1555(self) -> None:
        clear = self._frame(0x0100, 0b0_00000_00000_11111, selector=SELECTOR_ARGB_1555)
        self.assertEqual(clear.pixels_rgba, bytes((0, 0, 255, 0)))
        # the same word read as 565 is opaque, with the bits meaning something else
        as565 = self._frame(0x0100, 0b0_00000_00000_11111, selector=FORMAT_P8)
        self.assertEqual(as565.pixels_rgba[3], 255)

    def test_selector_1_on_an_8_bit_frame_is_rejected(self) -> None:
        entry = _build_entry(
            width=1, height=1, mip_count=0, unknown1=0x0000, pixel_bytes=bytes((7,))
        )
        with self.assertRaisesRegex(U9TextureError, "one-byte pixel format code 1"):
            decode_frame(entry, 0, selector=SELECTOR_ARGB_1555)


class TruncatedPixelDataRegressionTests(unittest.TestCase):
    """8-bit frames must not leak IndexError past the U9TextureError contract.

    The 8-bit decode paths index bytes directly rather than going through
    ``struct.unpack_from``, so a short buffer raised a bare ``IndexError``
    while the 16-bit paths raised ``U9TextureError``. ``bitmapsh.flx`` is
    entirely 8-bit, so this was the common path: a caller catching
    ``U9TextureError`` to skip a bad entry crashed instead.
    """

    @staticmethod
    def _entry(width: int, height: int, payload: bytes, declared_length: int) -> bytes:
        return (
            struct.pack("<4HII", width, 0, height, 0, 1, 0)
            + struct.pack("<2I", 0x18, declared_length)
            + struct.pack("<2H4I", 0, 0x6000, width, height, 0, 0)
            + b"\x00" * (4 * height)
            + payload
        )

    def _truncated_8bit(self) -> bytes:
        # declares a full 8-bit frame, supplies half the pixels
        width = height = 4
        declared = 0x14 + 4 * height + width * height
        return self._entry(width, height, b"\x01" * (width * height // 2), declared)

    def test_truncated_8bit_without_palette_raises_texture_error(self) -> None:
        with self.assertRaises(U9TextureError):
            decode_frame(self._truncated_8bit())

    def test_truncated_8bit_with_palette_raises_texture_error(self) -> None:
        with self.assertRaises(U9TextureError):
            decode_frame(self._truncated_8bit(), 0, U9Palette(bytes(1024)))

    def test_truncated_16bit_still_raises_texture_error(self) -> None:
        width = height = 4
        declared = 0x14 + 4 * height + width * height * 2
        entry = self._entry(width, height, b"\x01" * (width * height), declared)
        with self.assertRaises(U9TextureError):
            decode_frame(entry)

    def test_complete_8bit_frame_still_decodes(self) -> None:
        width = height = 2
        declared = 0x14 + 4 * height + width * height
        entry = self._entry(width, height, b"\x7f" * (width * height), declared)
        frame = decode_frame(entry)
        self.assertEqual((frame.width, frame.height), (2, 2))
        self.assertEqual(len(frame.pixels_rgba), 2 * 2 * 4)
        self.assertEqual(frame.pixels_rgba[:4], b"\x7f\x7f\x7f\xff")


if __name__ == "__main__":
    unittest.main()
