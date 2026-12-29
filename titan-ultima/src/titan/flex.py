"""
Flex archive format handler for Ultima 7/Exult and Ultima 8.

Provides :class:`FlexArchive` for reading, writing, and manipulating the
Flex (.flx) indexed archive format, plus helpers for content-type detection.

Example::

    from titan.flex import FlexArchive

    archive = FlexArchive.from_file("U8SHAPES.FLX")
    print(archive.summary())
    for i, record in enumerate(archive.records):
        if record:
            print(f"Record {i}: {len(record)} bytes")

    # Round-trip: extract then rebuild
    archive = FlexArchive.from_file("GLOB.FLX")
    archive.save("GLOB_COPY.FLX")
"""

from __future__ import annotations

__all__ = [
    # Constants
    "FLEX_HEADER_SIZE",
    "FLEX_COMMENT_LEN",
    "FLEX_MAGIC_OFFSET",
    "FLEX_COUNT_OFFSET",
    "FLEX_UNK_OFFSET",
    "FLEX_FILESIZE_OFFSET",
    "FLEX_CHECKSUM_OFFSET",
    "FLEX_TABLE_OFFSET",
    "FLEX_RECORD_ENTRY_SIZE",
    "FLEX_FILL_BYTE",
    "FLEX_NAME_MAX_LEN",
    "KNOWN_FLEX_FILES",
    "CONTENT_EXT_MAP",
    # Classes
    "FlexArchive",
    # Functions
    "detect_record_type",
    "calculate_u8_flex_checksum",
    "get_extension_for_flex",
]

import os
import re
import struct
import logging
from pathlib import Path
from typing import Literal, Optional

from titan._version import TITAN_VERSION
from titan.errors import InvalidDataError

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Flex file format constants (little-endian throughout)
# ---------------------------------------------------------------------------
# Header layout:
#   0x00..0x51  (82 bytes)  Comment/title field (ASCII, padded with 0x1A)
#   0x52..0x53  (2 bytes)   Padding (zeros in native U8 archives)
#   0x54..0x57  (4 bytes)   Record count (uint32 LE)
#   0x58..0x5B  (4 bytes)   Native version (1, 9, 10 or 205 in audited data)
#   0x5C..0x5F  (4 bytes)   Total file size (uint32 LE; sometimes zero in source)
#   0x60..0x63  (4 bytes)   Native checksum (signed-byte sum, stored as uint32)
#   0x64..0x7F  (28 bytes)  Padding (zeros)
#   0x80+                   Record table: count * 8 bytes (offset:u32, size:u32)
#   After table              Raw record data

FLEX_HEADER_SIZE: int = 0x80  # 128 bytes total header before record table
FLEX_COMMENT_LEN: int = 0x52  # 82 bytes for the comment block
FLEX_MAGIC_OFFSET: int = 0x52  # Legacy name for padding offset; not a magic check
FLEX_COUNT_OFFSET: int = 0x54  # uint32 record count
FLEX_UNK_OFFSET: int = 0x58  # U8 native version / U7 secondary magic (legacy name)
FLEX_FILESIZE_OFFSET: int = 0x5C  # uint32 total file size
FLEX_CHECKSUM_OFFSET: int = 0x60  # U8 native checksum; U7 reserved bytes
FLEX_TABLE_OFFSET: int = 0x80  # Start of the offset/size table
FLEX_RECORD_ENTRY_SIZE: int = 8  # Each record entry: 4 bytes offset + 4 bytes size
FLEX_FILL_BYTE: int = 0x1A  # Sentinel/fill byte used in header
FLEX_NAME_MAX_LEN: int = 32  # Max characters used from name table for filenames

# Known Flex file names and their typical content descriptions.
KNOWN_FLEX_FILES: dict[str, dict] = {
    "U8SHAPES.FLX": {
        "desc": "World object shapes (RLE compressed sprites)",
        "content": "shape",
    },
    "U8GUMPS.FLX": {"desc": "GUI/menu graphics (gump shapes)", "content": "shape"},
    "U8FONTS.FLX": {"desc": "Bitmap fonts (shape-based glyphs)", "content": "shape"},
    "GLOB.FLX": {"desc": "Global object definitions", "content": "data"},
    "SOUND.FLX": {
        "desc": "Sound effects (Sonarc compressed audio)",
        "content": "audio",
    },
    "MUSIC.FLX": {"desc": "Music tracks (XMIDI format)", "content": "xmidi"},
    "EUSECODE.FLX": {"desc": "Usecode bytecode (game scripts)", "content": "usecode"},
    "SPEECH.FLX": {"desc": "Speech audio samples", "content": "audio"},
    "DTABLE.FLX": {"desc": "Data tables", "content": "data"},
    "GUMPAGE.FLX": {"desc": "Gump page graphics", "content": "shape"},
}

# Regex matching speech FLX filenames: single letter + NPC id, e.g. E44.FLX, G289.FLX
_SPEECH_FLEX_RE = re.compile(r"^[A-Z]\d+\.FLX$", re.IGNORECASE)

# Extension mapping for extracted records based on content type
CONTENT_EXT_MAP: dict[str, str] = {
    "shape": ".shp",
    "audio": ".raw",
    "xmidi": ".xmi",
    "usecode": ".uc",
    "text": ".txt",
    "data": ".dat",
    "unknown": ".bin",
}


# ============================================================================
# FLEX FILE FORMAT HANDLER
# ============================================================================


def calculate_u8_flex_checksum(data: bytes | bytearray) -> int:
    """Return the native U8 Flex checksum, excluding the header and final 128 bytes.

    Decoded U8 FlexFile::getChecksum starts at 0x80 but stops at file size
    minus 0x80. Reproduce that boundary, including directory bytes, and sum
    signed chars modulo 2**32. Files of 128..256 bytes have an empty range.
    The header's stored size/checksum words do not affect the calculation.
    """
    if len(data) < FLEX_HEADER_SIZE:
        raise InvalidDataError("U8 Flex checksum: truncated header")
    checksum_bytes = memoryview(data)[
        FLEX_HEADER_SIZE : len(data) - FLEX_HEADER_SIZE
    ].cast("b")
    return sum(checksum_bytes) & 0xFFFFFFFF


class FlexArchive:
    """
    Reader/writer preserving the source U7/Exult or U8 Flex header format.

    Flex is an indexed container: a fixed-size header followed by a table of
    (offset, size) pairs pointing to raw record blobs packed sequentially.

    U8 binary layout (all little-endian uint32 unless noted)::

        Offset  Size    Description
        0x00    0x52    ASCII comment (padded to end with 0x1A bytes)
        0x52    0x02    Padding (zeros in native U8 archives)
        0x54    0x04    Record count
        0x58    0x04    Native version (unknown_field for API compatibility)
        0x5C    0x04    Total file size (may be zero in source archives)
        0x60    0x04    Native checksum (recalculated when writing)
        0x64    0x1C    Padding (zeros)
        0x80    N*8     Record table (offset uint32, size uint32) per record
        0x80+N*8 ...    Record data

    U7/Exult instead has magic1 at 0x50, magic2 at 0x58 and reserved
    bytes at 0x5C..0x7F. Its reserved bytes are preserved, not checksummed.
    """

    def __init__(self) -> None:
        self.comment: str = ""
        self.records: list[bytes] = []
        self.record_names: list[str] = []
        self.unknown_field: int = 1
        self._source_path: Optional[str] = None
        self.archive_format: Literal["u7", "u8"] = "u8"
        self._source_header: bytes | None = None

    @staticmethod
    def _decode_comment(header: bytes | bytearray) -> str:
        """Read the title/comment without interpreting header fields as text."""
        if struct.unpack_from("<I", header, 0x50)[0] == 0xFFFF1A00:
            raw = header[:80].split(b"\x00", 1)[0]
        else:
            raw = header[:FLEX_COMMENT_LEN]
        return raw.split(b"\x1a", 1)[0].decode("ascii", errors="replace").rstrip("\x00")

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def is_flex(filepath: str) -> bool:
        """Check whether a file looks like a valid Flex archive."""
        try:
            with open(filepath, "rb") as f:
                header = f.read(FLEX_HEADER_SIZE)
                if len(header) < FLEX_HEADER_SIZE:
                    return False
                return FlexArchive._validate_header(header)
        except OSError:
            return False

    @staticmethod
    def _validate_header(header: bytes) -> bool:
        """
        Validate a Flex header per Pentagram's FlexFile::isFlexFile logic.

        Scan bytes 0x00..0x51 to find the first 0x1A. From that point
        through 0x51, every byte must be 0x1A.
        """
        if len(header) < FLEX_HEADER_SIZE:
            return False
        if struct.unpack_from("<I", header, 0x50)[0] == 0xFFFF1A00:
            return True
        comment_region = header[:FLEX_COMMENT_LEN]
        first_1a = -1
        for i, b in enumerate(comment_region):
            if b == FLEX_FILL_BYTE:
                first_1a = i
                break

        if first_1a < 0:
            return False

        # Every byte from first_1a to end of comment region must be 0x1A
        for i in range(first_1a, FLEX_COMMENT_LEN):
            if comment_region[i] != FLEX_FILL_BYTE:
                return False

        return True

    # ------------------------------------------------------------------
    # Reading / Extraction
    # ------------------------------------------------------------------

    @classmethod
    def from_file(cls, filepath: str, *, strict: bool = False) -> FlexArchive:
        """Load a Flex archive from disk."""
        archive = cls()
        archive._source_path = filepath

        with open(filepath, "rb") as f:
            data = f.read()

        if len(data) < FLEX_HEADER_SIZE:
            raise InvalidDataError(f"File too small to be a Flex archive: {filepath}")

        if not cls._validate_header(data[:FLEX_HEADER_SIZE]):
            raise InvalidDataError(f"Invalid Flex header in: {filepath}")

        archive._source_header = data[:FLEX_HEADER_SIZE]
        archive.archive_format = (
            "u7" if struct.unpack_from("<I", data, 0x50)[0] == 0xFFFF1A00 else "u8"
        )
        archive.comment = cls._decode_comment(data[:FLEX_HEADER_SIZE])

        # Read record count
        count = struct.unpack_from("<I", data, FLEX_COUNT_OFFSET)[0]
        table_end = FLEX_TABLE_OFFSET + count * FLEX_RECORD_ENTRY_SIZE
        if table_end > len(data):
            raise InvalidDataError(f"Flex record table is truncated: {filepath}")

        # Read unknown field
        archive.unknown_field = struct.unpack_from("<I", data, FLEX_UNK_OFFSET)[0]

        # Read record table and extract record data
        archive.records = []
        for i in range(count):
            table_pos = FLEX_TABLE_OFFSET + i * FLEX_RECORD_ENTRY_SIZE
            offset, size = struct.unpack_from("<II", data, table_pos)
            if strict and size and (offset < table_end or offset + size > len(data)):
                raise InvalidDataError(f"Flex record {i} has invalid bounds")
            if size > 0 and offset > 0:
                record_data = data[offset : offset + size]
                if len(record_data) != size:
                    log.warning(
                        "Record %d truncated (expected %d, got %d)",
                        i,
                        size,
                        len(record_data),
                    )
                archive.records.append(record_data)
            else:
                # Empty/null record — preserve index position
                archive.records.append(b"")

        archive._parse_name_table(flex_name=os.path.basename(filepath))
        return archive

    @classmethod
    def from_bytes(cls, data: bytes) -> FlexArchive:
        """Load a Flex archive from raw bytes (same logic as from_file)."""
        archive = cls()
        if len(data) < FLEX_HEADER_SIZE:
            raise InvalidDataError("Data too small to be a Flex archive")
        if not cls._validate_header(data[:FLEX_HEADER_SIZE]):
            raise InvalidDataError("Invalid Flex header in data")
        archive._source_header = data[:FLEX_HEADER_SIZE]
        archive.archive_format = (
            "u7" if struct.unpack_from("<I", data, 0x50)[0] == 0xFFFF1A00 else "u8"
        )
        archive.comment = cls._decode_comment(data[:FLEX_HEADER_SIZE])
        count = struct.unpack_from("<I", data, FLEX_COUNT_OFFSET)[0]
        if FLEX_TABLE_OFFSET + count * FLEX_RECORD_ENTRY_SIZE > len(data):
            raise InvalidDataError("Flex record table is truncated")
        archive.unknown_field = struct.unpack_from("<I", data, FLEX_UNK_OFFSET)[0]
        archive.records = []
        for i in range(count):
            table_pos = FLEX_TABLE_OFFSET + i * FLEX_RECORD_ENTRY_SIZE
            offset, size = struct.unpack_from("<II", data, table_pos)
            if size > 0 and offset > 0:
                record_data = data[offset : offset + size]
                archive.records.append(record_data)
            else:
                archive.records.append(b"")
        archive._parse_name_table()
        return archive

    @property
    def entry_count(self) -> int:
        """Number of slots, used or not (:class:`titan.protocols.IndexedArchive`)."""
        return len(self.records)

    def read(self, index: int) -> bytes | None:
        """Slot *index*'s bytes, or ``None`` for an empty slot
        (:class:`titan.protocols.IndexedArchive`)."""
        if not 0 <= index < self.entry_count:
            raise IndexError(
                f"Flex record index {index} out of range (0..{self.entry_count - 1})"
            )
        return self.records[index] or None

    def get_record(self, index: int) -> bytes:
        """Return raw bytes for a record by index."""
        if 0 <= index < len(self.records):
            return self.records[index]
        raise IndexError(
            f"Record index {index} out of range (0..{len(self.records) - 1})"
        )

    # ------------------------------------------------------------------
    # Name-table parsing
    # ------------------------------------------------------------------

    def _parse_name_table(self, flex_name: str = "") -> None:
        """
        Detect and parse a name table from record 0, populating
        :attr:`record_names` with one entry per record.

        Recognised formats:

        * **SOUND.FLX style** — record 0 is pure ASCII with fixed 8-byte
          entries (each name padded with NUL).  Names map to records 1..N.
        * **MUSIC.FLX style** — record 0 is a text playlist where each
          non-comment line starts with a filename.  Names map to records 1..N.

        Only U8 archives have one. In a U7 ``SHAPES.VGA`` record 0 is ground tiles,
        whose pixels can all fall in the range of letters (Serpent Isle's do).
        """
        self.record_names = [""] * len(self.records)
        if not self.records or not self.records[0] or self.archive_format == "u7":
            return

        rec0 = self.records[0]
        upper = flex_name.upper()

        # --- MUSIC.FLX: text playlist ----------------------------------
        if upper == "MUSIC.FLX":
            self._parse_music_playlist(rec0)
            return

        # --- Fixed 8-byte ASCII name table (SOUND.FLX, etc.) -----------
        # Guard: name-table entries are identifiers (no spaces).
        # Speech FLX files store dialogue text in record 0 which is also
        # ASCII+NUL and divisible by 8, but contains spaces/punctuation.
        if self._is_name_table_data(rec0) and len(rec0) >= 8 and len(rec0) % 8 == 0:
            self._parse_fixed_name_table(rec0, entry_size=8)
            return

    @staticmethod
    def _is_name_table_data(data: bytes) -> bool:
        """Return True if *data* looks like a fixed-width name table.

        Entries must consist only of printable ASCII (``!``..``~``) and NUL
        padding.  Space characters (``0x20``) are rejected since real name
        entries are short identifiers, not prose — this prevents dialogue
        transcripts (speech FLX record 0) from being mis-detected.
        """
        for b in data:
            if b == 0:
                continue
            # 0x21 '!' through 0x7E '~' — printable ASCII excluding space
            if b < 0x21 or b > 0x7E:
                return False
        return True

    def _parse_fixed_name_table(self, rec0: bytes, entry_size: int) -> None:
        """Parse a fixed-width name table from record 0.

        Names at index *i* are assigned to ``record_names[i + 1]`` because
        record 0 holds the table itself.
        """
        num_entries = len(rec0) // entry_size
        for i in range(num_entries):
            raw = rec0[i * entry_size : (i + 1) * entry_size]
            name = raw.rstrip(b"\x00").decode("ascii", errors="replace")
            rec_idx = i + 1
            if rec_idx < len(self.record_names):
                self.record_names[rec_idx] = name

    def _parse_music_playlist(self, rec0: bytes) -> None:
        """Parse MUSIC.FLX's text playlist from record 0.

        Each line before the first ``#`` marker provides a track filename
        (e.g. ``intro.xmi 1 10 5``).  The stem is used as the record name.
        """
        text = rec0.decode("ascii", errors="replace")
        lines = text.replace("\r\n", "\n").split("\n")
        rec_idx = 1
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#"):
                break
            parts = line.split()
            if parts:
                # Strip extension to get a clean name
                stem = Path(parts[0]).stem
                if rec_idx < len(self.record_names):
                    self.record_names[rec_idx] = stem
                rec_idx += 1

    def get_record_name(self, index: int) -> str:
        """Return the name for a record, or empty string if none."""
        if 0 <= index < len(self.record_names):
            return self.record_names[index]
        return ""

    # ------------------------------------------------------------------
    # Convenience extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_filename(name: str, max_len: int = FLEX_NAME_MAX_LEN) -> str:
        """Sanitise a name-table entry for use as a filename stem.

        Truncates to *max_len* characters and strips anything that is
        not alphanumeric, hyphen, underscore, or dot.
        """
        # Keep only filesystem-safe characters
        cleaned = "".join(c for c in name if c.isalnum() or c in "-_.")
        return cleaned[:max_len]

    def extract_all(self, outdir: str, *, flex_name: str = "") -> int:
        """
        Extract all non-empty records to *outdir*, returning the count.

        When the archive contains a name table, each file is named
        ``NNNN_NAME<ext>`` and a companion ``NNNN_NAME.txt`` metadata
        file is written alongside it.  Falls back to ``NNNN<ext>`` when
        no name is available.
        """
        os.makedirs(outdir, exist_ok=True)
        extracted = 0
        for i, record in enumerate(self.records):
            if not record:
                continue
            ext = get_extension_for_flex(flex_name, record)
            name = self.get_record_name(i)
            safe = self._safe_filename(name) if name else ""

            if safe:
                stem = f"{i:04d}_{safe}"
            else:
                stem = f"{i:04d}"

            out_path = os.path.join(outdir, f"{stem}{ext}")
            with open(out_path, "wb") as f:
                f.write(record)

            # Write companion metadata file
            self._write_record_metadata(outdir, stem, i, name, record, flex_name)

            extracted += 1
        return extracted

    def write_manifest(
        self, target: str | os.PathLike[str], source: str | os.PathLike[str]
    ) -> None:
        """Write the ``_manifest.txt`` that ``flex-create`` rebuilds this archive from:
        its header, and which extracted file fills which record."""
        flex_name = os.path.basename(source)
        with open(target, "w") as mf:
            mf.write("# TITAN Flex Manifest\n")
            mf.write(f"# Source: {os.path.abspath(source)}\n")
            mf.write(f"# Records: {len(self.records)}\n")
            mf.write(f"# Comment: {self.comment}\n")
            mf.write(f"# Unknown field: 0x{self.unknown_field:08X}\n")
            mf.write(f"# Format: {self.archive_format}\n")
            if self._source_header is not None:
                mf.write(f"# Header: {self._source_header.hex()}\n")
            mf.write("#\n")
            mf.write("# Index | Size | Filename | Name\n")
            for i, record in enumerate(self.records):
                rec_name = self.get_record_name(i)
                if record:
                    ext = get_extension_for_flex(flex_name, record)
                    safe = self._safe_filename(rec_name) if rec_name else ""
                    stem = f"{i:04d}_{safe}" if safe else f"{i:04d}"
                    mf.write(f"{i}|{len(record)}|{stem}{ext}|{rec_name}\n")
                else:
                    mf.write(f"{i}|0||{rec_name}\n")

    @staticmethod
    def _write_record_metadata(
        outdir: str, stem: str, index: int, name: str, record: bytes, flex_name: str
    ) -> None:
        """Write a ``.meta.txt`` sidecar with record metadata."""
        meta_path = os.path.join(outdir, f"{stem}.meta.txt")
        content_type = detect_record_type(record)
        lines = [
            f"Flex source:    {flex_name or '(unknown)'}",
            f"Record index:   {index}",
            f"Record name:    {name or '(none)'}",
            f"Record size:    {len(record):,} bytes",
            f"Content type:   {content_type}",
            f"Header preview: {record[:16].hex(' ')}",
        ]

        # Content-specific details
        if content_type == "audio" and len(record) >= 0x24:
            total_len = struct.unpack_from("<I", record, 0)[0]
            sample_rate = struct.unpack_from("<H", record, 4)[0]
            lines.append(f"Sonarc length:  {total_len} samples")
            lines.append(f"Sample rate:    {sample_rate} Hz")
        elif content_type == "xmidi" and len(record) >= 8:
            form_size = struct.unpack_from(">I", record, 4)[0]
            lines.append(f"FORM size:      {form_size}")
        elif content_type == "shape" and len(record) >= 6:
            frame_count = struct.unpack_from("<H", record, 4)[0]
            lines.append(f"Frame count:    {frame_count}")

        with open(meta_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    # ------------------------------------------------------------------
    # Writing / Reconstruction
    # ------------------------------------------------------------------

    def to_bytes(self) -> bytes:
        """Repack Flex records and recalculate the native checksum for U8 only."""
        count = len(self.records)

        # --- Build header ---
        header = bytearray(FLEX_HEADER_SIZE)

        # Comment (ASCII, padded with 0x1A to fill 0x52 bytes)
        comment_encoded = self.comment.encode("ascii", errors="replace")[
            : FLEX_COMMENT_LEN - 1
        ]
        header[: len(comment_encoded)] = comment_encoded
        # Fill remainder of comment region with 0x1A
        for i in range(len(comment_encoded), FLEX_COMMENT_LEN):
            header[i] = FLEX_FILL_BYTE

        # Native U8 padding after the 82-byte label is zero, not 0x1A.
        header[0x52] = 0x00
        header[0x53] = 0x00

        # Record count at 0x54
        struct.pack_into("<I", header, FLEX_COUNT_OFFSET, count)

        # Native U8 version at 0x58 (legacy unknown_field attribute).
        struct.pack_into("<I", header, FLEX_UNK_OFFSET, self.unknown_field)

        # File size at 0x5C — compute later
        # Checksum at 0x60 is computed after packing; padding 0x64..0x7F is zero.

        # --- Build record table ---
        table_size = count * FLEX_RECORD_ENTRY_SIZE
        table = bytearray(table_size)

        data_start = FLEX_HEADER_SIZE + table_size
        current_offset = data_start

        data_blobs = bytearray()
        for i, record in enumerate(self.records):
            if record and len(record) > 0:
                struct.pack_into(
                    "<I", table, i * FLEX_RECORD_ENTRY_SIZE, current_offset
                )
                struct.pack_into(
                    "<I", table, i * FLEX_RECORD_ENTRY_SIZE + 4, len(record)
                )
                data_blobs.extend(record)
                current_offset += len(record)
            else:
                # Empty record: offset=0, size=0
                struct.pack_into("<I", table, i * FLEX_RECORD_ENTRY_SIZE, 0)
                struct.pack_into("<I", table, i * FLEX_RECORD_ENTRY_SIZE + 4, 0)

        if self.archive_format == "u7":
            # Preserve the U7/Exult version and reserved header fields. The
            # record table layout is shared; the U8 header above is not.
            header = bytearray(self._source_header or bytes(FLEX_HEADER_SIZE))
            struct.pack_into("<I", header, 0x50, 0xFFFF1A00)
            original_title = self._decode_comment(header)
            if self._source_header is None or self.comment != original_title:
                header[:80] = self.comment.encode("ascii", errors="replace")[:80].ljust(
                    80, b"\x00"
                )
            struct.pack_into(
                "<III", header, 0x50, 0xFFFF1A00, count, self.unknown_field
            )
            return bytes(header) + bytes(table) + bytes(data_blobs)

        if self._source_header is not None:
            header = bytearray(self._source_header)
            if self.comment != self._decode_comment(header):
                header[:FLEX_COMMENT_LEN] = comment_encoded.ljust(
                    FLEX_COMMENT_LEN, b"\x1a"
                )
            struct.pack_into("<I", header, FLEX_COUNT_OFFSET, count)
            struct.pack_into("<I", header, FLEX_UNK_OFFSET, self.unknown_field)

        # Total file size
        total_size = FLEX_HEADER_SIZE + table_size + len(data_blobs)
        struct.pack_into("<I", header, FLEX_FILESIZE_OFFSET, total_size)

        serialized = header + table + data_blobs
        struct.pack_into(
            "<I",
            serialized,
            FLEX_CHECKSUM_OFFSET,
            calculate_u8_flex_checksum(serialized),
        )
        return bytes(serialized)

    def save(self, filepath: str) -> None:
        """Write this archive to a file."""
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        with open(filepath, "wb") as f:
            f.write(self.to_bytes())
        log.info(
            "Wrote Flex archive: %s (%d records, %s bytes)",
            filepath,
            len(self.records),
            f"{os.path.getsize(filepath):,}",
        )

    @classmethod
    def from_directory(cls, dirpath: str, comment: str = "") -> FlexArchive:
        """
        Build a Flex archive from numbered files in a directory.

        Files should be named with a numeric index (e.g., 0000.bin, 0001.shp,
        or 0001_ARMHIT1A.raw).  The leading digits determine record position.
        Gaps are filled with empty records.  Companion ``.meta.txt`` metadata
        files are ignored.
        """
        archive = cls()
        archive.comment = comment or f"Rebuilt by TITAN v{TITAN_VERSION}"

        dirpath_p = Path(dirpath)
        if not dirpath_p.is_dir():
            raise FileNotFoundError(f"Directory not found: {dirpath_p}")

        # Discover files with numeric prefix (skip .meta.txt sidecars)
        indexed_files: dict[int, Path] = {}
        for entry in sorted(dirpath_p.iterdir()):
            if not entry.is_file():
                continue
            # Skip metadata sidecars (NNNN.meta.txt / NNNN_NAME.meta.txt)
            if entry.name.endswith((".meta.txt", ".animation.json")):
                continue
            stem = entry.stem
            # Accept "0001" or "0001_ARMHIT1A" — extract leading digits
            num_part = stem.split("_", 1)[0]
            try:
                idx = int(num_part)
                indexed_files[idx] = entry
            except ValueError:
                continue

        if not indexed_files:
            log.warning("No numerically named files found in %s", dirpath_p)
            return archive

        max_index = max(indexed_files.keys())
        archive.records = []
        for i in range(max_index + 1):
            if i in indexed_files:
                archive.records.append(indexed_files[i].read_bytes())
            else:
                archive.records.append(b"")  # Preserve index gaps

        return archive

    # ------------------------------------------------------------------
    # Utility / Info
    # ------------------------------------------------------------------

    def summary(self) -> str:
        """Return a human-readable summary of the archive."""
        non_empty = sum(1 for r in self.records if r)
        total_data = sum(len(r) for r in self.records)
        named = sum(1 for n in self.record_names if n)
        lines = [
            "Flex Archive Summary",
            f"  Format:        {self.archive_format.upper()}",
            f"  Source:        {self._source_path or '(in-memory)'}",
            f"  Comment:       {self.comment!r}",
            f"  Record count:  {len(self.records)}",
            f"  Non-empty:     {non_empty}",
            f"  Named records: {named}",
            f"  Total data:    {total_data:,} bytes",
            f"  Unknown field: 0x{self.unknown_field:08X}",
        ]
        return "\n".join(lines)

    def record_table(self) -> str:
        """Return a formatted table of all records."""
        lines = [f"{'Index':>6}  {'Name':<12}  {'Size':>12}  {'Preview'}"]
        lines.append("-" * 65)
        for i, record in enumerate(self.records):
            name = self.get_record_name(i)
            name_col = name[:12] if name else ""
            if record:
                preview = record[:16].hex(" ")
                if len(record) > 16:
                    preview += " ..."
                lines.append(f"{i:>6}  {name_col:<12}  {len(record):>12,}  {preview}")
            else:
                lines.append(f"{i:>6}  {name_col:<12}  {'(empty)':>12}")
        return "\n".join(lines)


# ============================================================================
# CONTENT-TYPE DETECTION HELPERS
# ============================================================================


def _is_plain_text(data: bytes) -> bool:
    """Return True if *data* is plausible plain ASCII text.

    Accepts printable ASCII (0x20..0x7E), TAB, CR, LF, and trailing NULs.
    """
    for b in data:
        if b == 0 or b == 0x09 or b == 0x0A or b == 0x0D:
            continue
        if b < 0x20 or b > 0x7E:
            return False
    return True


def detect_record_type(data: bytes) -> str:
    """
    Attempt to identify the content type of a raw Flex record.

    Returns a type string key from :data:`CONTENT_EXT_MAP`.
    """
    if not data or len(data) < 4:
        return "unknown"

    # XMIDI detection: starts with "FORM"
    if data[:4] == b"FORM":
        return "xmidi"

    # Shape detection heuristic (from Pentagram's Shape::DetectShapeFormat)
    if len(data) >= 8:
        _, _, frame_count = struct.unpack_from("<HHH", data, 0)
        if 0 < frame_count <= 10000:
            expected_min = 6 + frame_count * 6
            if len(data) >= expected_min:
                if frame_count > 0 and len(data) >= 9:
                    frame0_offset = struct.unpack_from("<I", data, 6)[0] & 0x00FFFFFF
                    if 0 < frame0_offset < len(data):
                        return "shape"

    # Sonarc audio: first 4 bytes = decompressed length, next 2 = sample rate
    if len(data) >= 0x24:
        srate = struct.unpack_from("<H", data, 4)[0]
        if srate in (11111, 22222, 11025, 22050):
            return "audio"

    # Plain text: all printable ASCII, NUL, CR, LF
    if len(data) >= 8 and _is_plain_text(data):
        return "text"

    return "unknown"


def get_extension_for_flex(flex_name: str, record_data: bytes) -> str:
    """
    Determine the best file extension for an extracted record.

    Uses the Flex filename for context and falls back to content detection.
    Speech FLX files (``E44.FLX``, ``G289.FLX``, etc.) contain mixed
    content — a text transcript in record 0 and Sonarc audio thereafter —
    so they always use per-record content detection.
    """
    base = os.path.basename(flex_name).upper()

    # Speech FLX: mixed content, always detect per-record
    if _SPEECH_FLEX_RE.match(base):
        content_type = detect_record_type(record_data)
        return CONTENT_EXT_MAP.get(content_type, ".bin")

    # Check if we know this flex
    if base in KNOWN_FLEX_FILES:
        content_type = KNOWN_FLEX_FILES[base]["content"]
        return CONTENT_EXT_MAP.get(content_type, ".bin")

    # Fall back to content-based detection
    content_type = detect_record_type(record_data)
    return CONTENT_EXT_MAP.get(content_type, ".bin")
