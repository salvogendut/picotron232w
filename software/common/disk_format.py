#!/usr/bin/env python3
"""Format DIAG.BAS for CPC BASIC and put it on a 40-track CPC DATA disk."""

from pathlib import Path
import struct


def build(source: Path, output: Path) -> None:
    # Headerless ASCII BASIC: CRLF lines, CP/M EOF, 128-byte records.
    # Text mode accepts LF/CRLF edits; rebuilding must not duplicate the EOF.
    program = source.read_text(encoding="ascii").rstrip("\x1a")
    if "\x1a" in program:
        raise ValueError("Unexpected EOF marker inside the BASIC listing")
    payload = program.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii") + b"\x1a"
    records = (len(payload) + 127) // 128
    if records > 128:
        raise ValueError("This single-file builder supports one 16 KiB extent")
    blocks = (records + 7) // 8
    data = bytearray(b"\xe5" * (40 * 9 * 512))
    entry = bytearray(32)
    entry[1:12] = b"DIAG    BAS"
    entry[15] = records
    entry[16:16 + blocks] = bytes(range(2, 2 + blocks))
    data[:32] = entry
    data[2048:2048 + records * 128] = payload.ljust(records * 128, b"\x1a")

    header = bytearray(256)
    header[:34] = b"MV - CPCEMU Disk-File\r\nDisk-Info\r\n"
    header[34:48] = b"RevA diag     "
    header[48:50] = bytes((40, 1))
    struct.pack_into("<H", header, 50, 256 + 9 * 512)
    disk = bytearray(header)
    for track in range(40):
        th = bytearray(256)
        th[:12] = b"Track-Info\r\n"
        th[16] = track
        th[20:24] = bytes((2, 9, 0x4E, 0xE5))
        for sector in range(9):
            offset = 24 + sector * 8
            th[offset:offset + 4] = bytes((track, 0, 0xC1 + sector, 2))
        disk.extend(th)
        disk.extend(data[track * 4608:(track + 1) * 4608])
    # The standalone file and the file in the DSK have identical contents.
    source.write_bytes(payload)
    output.write_bytes(disk)
    print(f"{output.name}: {len(disk)} bytes; DIAG.BAS: {records} records")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    build(root / "DIAG.BAS", root / "DIAG.DSK")
