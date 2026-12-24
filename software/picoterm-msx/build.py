#!/usr/bin/env python3
"""Build PICOTERM MSX: generate the CP437 glyphs, assemble with RASM, write
the default PICOTERM.CFG and package both files on a 360 KB MSX-DOS disk
(single sided, so every MSX drive reads it)."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import font6  # noqa: E402

LOAD = 0x100
CLASS = 0x5000          # first work area (see src/picoterm.s)
TPA_NEED = 0x9A00       # top of the buffers and stack PICOTERM needs


def symbols_of(text):
    return {f[0]: int(f[1][1:], 16) for f in (line.split() for line in text.splitlines()) if len(f) > 1}


def config_table(body, sym):
    """(key, address) pairs from the cfg_names table assembled into body."""
    at = sym['CFG_NAMES'] - LOAD
    pairs = []
    while body[at]:
        end = body.index(0, at)
        key = body[at:end].decode('ascii')
        pairs.append((key, int.from_bytes(body[end + 1:end + 3], 'little')))
        at = end + 3
    return pairs


def fat12_disk(files, output, label):
    """360 KB MSX-DOS disk (1DD, media F8h) holding files, not bootable:
    the boot sector's code returns, so the machine starts Disk BASIC."""
    sector, spc, reserved, fats, roots, total, media, spf = 512, 2, 1, 2, 112, 720, 0xF8, 2
    boot = bytearray(sector)
    boot[0:3] = b'\xeb\xfe\x90'
    boot[3:11] = label.encode('ascii').ljust(8)[:8]
    struct.pack_into('<HBHBHHBHHHH', boot, 11, sector, spc, reserved, fats, roots, total, media, spf, 9, 1, 0)
    boot[0x1E] = 0xC9                       # boot code: RET
    root_start = reserved + fats * spf
    data_start = root_start + roots * 32 // sector
    image = bytearray(sector * total)
    image[:sector] = boot
    fat = [0xFF8, 0xFFF]
    root = bytearray(roots * 32)
    cluster = 2
    stamp_time = 12 << 11                   # 12:00:00
    stamp_date = (2026 - 1980) << 9 | 12 << 5 | 24
    for slot, p in enumerate(files):
        blob = p.read_bytes()
        name, ext = p.name.split('.')
        count = (len(blob) + spc * sector - 1) // (spc * sector)
        entry = bytearray(32)
        entry[0:11] = (name.ljust(8) + ext.ljust(3)).encode('ascii')
        struct.pack_into('<HHHI', entry, 22, stamp_time, stamp_date, cluster if blob else 0, len(blob))
        root[slot * 32:slot * 32 + 32] = entry
        at = (data_start + (cluster - 2) * spc) * sector
        image[at:at + len(blob)] = blob
        fat += [cluster + i + 1 for i in range(count - 1)] + ([0xFFF] if count else [])
        cluster += count
    assert len(files) <= roots and data_start + (cluster - 2) * spc <= total
    fat_bytes = bytearray(spf * sector)
    fat += [0] * (len(fat) % 2)
    for i in range(0, len(fat), 2):
        a, b = fat[i], fat[i + 1]
        fat_bytes[i * 3 // 2:i * 3 // 2 + 3] = bytes([a & 0xFF, (a >> 8) | (b & 0xF) << 4, b >> 4])
    for n in range(fats):
        at = (reserved + n * spf) * sector
        image[at:at + len(fat_bytes)] = fat_bytes
    image[root_start * sector:root_start * sector + len(root)] = root
    output.write_bytes(image)


def main():
    dest = ROOT / 'dist'
    review = ROOT / 'review'
    dest.mkdir(exist_ok=True)
    review.mkdir(exist_ok=True)
    font6.write_source(ROOT / 'src' / 'font_ext.s')
    rasm = os.environ.get('RASM', 'rasm')
    with tempfile.TemporaryDirectory(prefix='picoterm-msx-build-') as td:
        out = subprocess.run([rasm, str(ROOT / 'src' / 'picoterm.s'), '-s', '-sa', '-o', td + '/picoterm'],
                             cwd=dest, capture_output=True, text=True)
        if out.returncode:
            sys.exit(out.stdout + out.stderr + 'RASM failed')
        symbols = Path(td + '/picoterm.sym').read_text()
    (review / 'symbols.txt').write_text(symbols)
    for line in out.stdout.splitlines():
        if 'code ends' in line:
            print(line.strip().replace('\x1b[0m', ''))

    body = (dest / 'PICOTERM.COM').read_bytes()
    sym = symbols_of(symbols)
    assert body[0] == 0xC3 and int.from_bytes(body[1:3], 'little') == sym['MAIN'], 'entry jump'
    assert LOAD + len(body) == sym['CODE_END'] <= CLASS, 'code overlaps the work areas'
    for name in ('ROWPTR', 'DIRTY', 'CLASS', 'RXBUF', 'TXBUF'):
        assert sym[name] & 0xFF == 0 or name == 'DIRTY' and sym[name] & 0xFF == 0x80, name + ' alignment'
    assert sym['CFGTEXT'] + sym['CFG_MAX'] < TPA_NEED - 0x200, 'buffers past the TPA check'

    # Default settings file, from the defaults assembled into the binary,
    # in the order and with the keys the program parses.
    pairs = config_table(body, sym)
    block = sym['CFG_EMUL']
    numeric = [(k, a) for k, a in pairs if a != sym['HOST_BUF']]
    assert [a for _, a in numeric] == list(range(block, block + sym['CFG_COUNT'])), 'cfg_names order'
    assert pairs[-1] == ('HOST', sym['HOST_BUF']), 'HOST last'
    lines = [f'{k}={body[a - LOAD]}' for k, a in numeric] + ['HOST=']
    cfg = ('\r\n'.join(lines) + '\r\n').encode('ascii') + b'\x1a'      # CR+LF and a ^Z end
    (dest / 'PICOTERM.CFG').write_bytes(cfg)

    fat12_disk([dest / 'PICOTERM.COM', dest / 'PICOTERM.CFG'], dest / 'PICOTERM.DSK', 'PICOTERM')
    print(f'PICOTERM.COM {len(body)} bytes at {LOAD:04X}h-{LOAD + len(body) - 1:04X}h; '
          f'work areas {CLASS:04X}h-{TPA_NEED - 1:04X}h')
    print('Entry, memory bounds, alignment, CRLF settings, DSK: PASS')


if __name__ == '__main__':
    main()
