#!/usr/bin/env python3
"""Build PICOTERM-128: generate the CP437 glyphs, assemble with RASM, write
the default PICOTERM.CFG and package both files on a C128 CP/M data disk
in 1541 format (PICOTERM.D64), which 1541, 1571 and their emulations read.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT.parent / 'picoterm' / 'tools'))
import cpmdisk  # noqa: E402
import font     # noqa: E402  (the CPC PICOTERM's glyphs: the same 8x8 cell)

LOAD = 0x100


def boot_sector():
    """C128 boot sector. C128 CP/M only reads a disk as its own 1541 format
    when this sector starts with "CBM". Booted in C128 mode the code prints
    a note and returns to BASIC. 6502 code, so assembled here by hand."""
    msg = (b'\rTHIS IS A CP/M DATA DISK (PICOTERM-128).\r'
           b'BOOT CP/M FROM ITS SYSTEM DISK, THEN\r'
           b'RUN PICOTERM FROM THIS DISK.\r\0')
    code = bytes([
        0xA2, 0x00,             # 0B09 LDX #0
        0xBD, 0x17, 0x0B,       # 0B0B LDA msg,X
        0xF0, 0x06,             # 0B0E BEQ 0B16
        0x20, 0xD2, 0xFF,       # 0B10 JSR CHROUT
        0xE8,                   # 0B13 INX
        0xD0, 0xF5,             # 0B14 BNE 0B0B
        0x60,                   # 0B16 RTS
    ])
    head = b'CBM' + bytes([0, 0,    # load address: nothing more to load
                           0, 0,    # bank, sector count
                           0,       # disk name (empty)
                           0])      # boot file (none)
    sector = head + code
    assert len(sector) == 0x17
    return (sector + msg).ljust(256, b'\0')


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


def main():
    dest = ROOT / 'dist'
    review = ROOT / 'review'
    dest.mkdir(exist_ok=True)
    review.mkdir(exist_ok=True)
    font.write_source(ROOT / 'src' / 'font_ext.s')
    rasm = os.environ.get('RASM', 'rasm')
    with tempfile.TemporaryDirectory(prefix='picoterm-c128-build-') as td:
        out = subprocess.run([rasm, str(ROOT / 'src' / 'picoterm.s'), '-s', '-sa', '-o', td + '/picoterm'],
                             cwd=dest, capture_output=True, text=True)
        if out.returncode or 'error' in out.stdout.lower():
            sys.exit(out.stdout + out.stderr + 'RASM failed')
        symbols = Path(td + '/picoterm.sym').read_text()
    (review / 'symbols.txt').write_text(symbols)

    body = (dest / 'PICOTERM.COM').read_bytes()
    sym = symbols_of(symbols)
    assert body[0] == 0xC3 and int.from_bytes(body[1:3], 'little') == sym['MAIN'], 'entry jump'
    assert LOAD + len(body) == sym['CODE_END'] <= sym['CLASS'], 'code overlaps the work areas'
    for name in ('CLASS', 'ROWS', 'ROWPTR', 'SCRSAVE', 'RXBUF', 'TXBUF', 'CFGTEXT'):
        assert sym[name] & 0xFF == 0, name + ' alignment'
    assert sym['DMIN'] & 0xFF == 0x80 and sym['DMAX'] == sym['DMIN'] + 0x40, 'dirty tables'
    assert sym['ROWS'] + 25 * 256 <= sym['ROWPTR'], 'row buffers'
    assert sym['SCRSAVE'] + 4000 <= sym['FONTSAVE'] and sym['FONTSAVE'] + 2048 <= sym['RXBUF'], 'saves'
    assert sym['RXBUF'] + sym['RX_MAX'] + 1 <= sym['SPILL'], 'RXBUF'
    assert sym['SPILL'] + sym['SPILL_MAX'] <= sym['TXBUF'], 'SPILL'
    assert (sym['LINEBUF'] + 79) >> 8 == sym['LINEBUF'] >> 8, 'LINEBUF crosses a page'
    assert sym['CFGTEXT'] + sym['CFG_MAX'] + 128 <= sym['STACK'] - 0x80, 'stack room'
    assert sym['STACK'] <= sym['TPA_NEED'], 'TPA check'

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

    disk = cpmdisk.build([('PICOTERM.COM', body), ('PICOTERM.CFG', cfg)], boot=boot_sector())
    (dest / 'PICOTERM.D64').write_bytes(disk)
    print(f'PICOTERM.COM {len(body)} bytes at {LOAD:04X}h-{LOAD + len(body) - 1:04X}h; '
          f'work areas {sym["CLASS"]:04X}h-{sym["TPA_NEED"] - 1:04X}h')
    print('Entry, memory bounds, alignment, CRLF settings, D64: PASS')


if __name__ == '__main__':
    main()
