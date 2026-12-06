#!/usr/bin/env python3
"""Build PICOTERM: generate the CP437 font, assemble with RASM, write the
BASIC loader and package both files on a 40-track CPC DATA disk."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import font  # noqa: E402

LOAD = 0x4000
WORK_END = 0x9600       # last work area byte + 1 (see src/picoterm.s)

# PICOTERM.CFG keys, in configuration block order from cfg_emul (see
# src/picoterm.s); the addresses are taken from the assembler's symbols.
CFG_KEYS = ['EMUL', 'ECHO', 'RETURN', 'DEL', 'BAUD', 'THEME', 'PACING', 'TELNET', 'PEN', 'PAPER', 'BORDER',
            'LINK', 'FLOW']

# The loader does all file I/O through BASIC, so PICOTERM never calls the
# AMSDOS jumpblock (whose CAS IN entries move on some mass-storage ROMs).
# PICOTERM sets the action byte to 1 to have the settings saved; the loader
# answers 3 (saved) or 2 (failed) and calls it again. Variable names avoid
# keyword prefixes.
LOADER = """10 ' PICOTERM 1.0 - Telnet and RS232 terminal for PICOTRON/232/W
20 IF HIMEM<&{top:X} THEN PRINT"PICOTERM needs free memory up to &{top:X}.":END
30 MEMORY &3FFF:LOAD"PICOTERM.BIN",&4000
40 ON ERROR GOTO 200:OPENIN"PICOTERM.CFG"
50 WHILE NOT EOF:LINE INPUT#9,a$:p=INSTR(a$,"="):IF p>1 THEN GOSUB 300
60 WEND:CLOSEIN
70 ON ERROR GOTO 0
80 CALL &4000
90 IF PEEK(&{action:X})=1 THEN GOSUB 400:GOTO 80
100 MODE 1:INK 0,1:INK 1,24:BORDER 1:END
200 RESUME 70
300 k$=UPPER$(LEFT$(a$,p-1)):v$=MID$(a$,p+1):IF k$<>"HOST" THEN 340
310 v$=LEFT$(v$,63):POKE &{host:X},0:IF v$="" THEN RETURN
320 FOR i=1 TO LEN(v$):POKE &{host1:X}+i,ASC(MID$(v$,i,1)):NEXT:POKE &{host:X}+LEN(v$),0:RETURN
340 RESTORE 500:FOR i=0 TO {last}:READ n$:n=VAL(v$):IF n$=k$ AND n>=0 AND n<256 THEN POKE &{block:X}+i,n
350 NEXT:RETURN
400 ON ERROR GOTO 460:OPENOUT"PICOTERM.CFG":RESTORE 500
410 FOR i=0 TO {last}:READ n$:PRINT#9,n$;"=";MID$(STR$(PEEK(&{block:X}+i)),2):NEXT
420 v$="":i=&{host:X}:WHILE PEEK(i)>0 AND i<&{hostend:X}:v$=v$+CHR$(PEEK(i)):i=i+1:WEND
430 PRINT#9,"HOST=";v$:CLOSEOUT:ON ERROR GOTO 0:POKE &{action:X},3:RETURN
460 RESUME 470
470 ON ERROR GOTO 0:POKE &{action:X},2:RETURN
500 DATA {keys}
"""


def cpc_text(text):
    """CR+LF line ends and a ^Z end marker, as AMSDOS writes ASCII files."""
    data = text.replace('\n', '\r\n').encode('ascii') + b'\x1a'
    assert b'\n' not in data.replace(b'\r\n', b'')
    return data


def disk(files, output, label):
    """CPC DATA format, 1K blocks, directory in blocks 0-1."""
    data = bytearray(b'\xe5' * (40 * 4608))
    slot, block = 0, 2
    for p in files:
        blob = p.read_bytes()
        name, ext = p.name.split('.')
        for extent, start in enumerate(range(0, len(blob), 16384)):
            part = blob[start:start + 16384]
            records = (len(part) + 127) // 128
            count = (records + 7) // 8
            entry = bytearray(32)
            entry[1:12] = (name.ljust(8) + ext.ljust(3)).encode('ascii')
            entry[12] = extent & 31
            entry[14] = extent >> 5
            entry[15] = records
            entry[16:16 + count] = bytes(range(block, block + count))
            data[slot * 32:(slot + 1) * 32] = entry
            data[block * 1024:block * 1024 + records * 128] = part.ljust(records * 128, b'\x1a')
            block += count
            slot += 1
    assert slot <= 64 and block <= 180
    header = bytearray(256)
    header[:34] = b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n'
    header[34:48] = label.encode('ascii').ljust(14)
    header[48:50] = bytes([40, 1])
    struct.pack_into('<H', header, 50, 4864)
    result = bytearray(header)
    for track in range(40):
        th = bytearray(256)
        th[:12] = b'Track-Info\r\n'
        th[16] = track
        th[20:24] = bytes([2, 9, 0x4e, 0xe5])
        for s in range(9):
            th[24 + 8 * s:28 + 8 * s] = bytes([track, 0, 0xc1 + s, 2])
        result += th + data[4608 * track:4608 * (track + 1)]
    output.write_bytes(result)


def main():
    dest = ROOT / 'dist'
    review = ROOT / 'review'
    dest.mkdir(exist_ok=True)
    review.mkdir(exist_ok=True)
    font.write_source(ROOT / 'src' / 'font_ext.s')
    rasm = os.environ.get('RASM', 'rasm')
    with tempfile.TemporaryDirectory(prefix='picoterm-build-') as td:
        out = subprocess.run([rasm, str(ROOT / 'src' / 'picoterm.s'), '-s', '-sa', '-o', td + '/picoterm'],
                             cwd=dest, capture_output=True, text=True)
        if out.returncode:
            sys.exit(out.stdout + out.stderr + 'RASM failed')
        symbols = Path(td + '/picoterm.sym').read_text()
    (review / 'symbols.txt').write_text(symbols)
    for line in out.stdout.splitlines():
        if 'code ends' in line:
            print(line.strip().replace('\x1b[0m', ''))

    binary = (dest / 'PICOTERM.BIN').read_bytes()
    assert len(binary) >= 128 and sum(binary[:67]) == int.from_bytes(binary[67:69], 'little'), 'AMSDOS checksum'
    assert int.from_bytes(binary[21:23], 'little') == LOAD, 'load address'
    length = int.from_bytes(binary[64:67], 'little')
    assert length == len(binary) - 128, 'AMSDOS length'
    assert LOAD + length <= 0x8000, 'code overlaps the tables at &8000'

    body = binary[128:]
    assert body[3:6] == b'PT\x01', 'configuration block signature'
    sym = {f[0]: int(f[1][1:], 16) for f in (line.split() for line in symbols.splitlines()) if len(f) > 1}
    block, action, host = sym['CFG_EMUL'], sym['CFG_ACTION'], sym['CFG_HOST']
    assert block + len(CFG_KEYS) == action and action + 1 == host, 'CFG_KEYS out of step with the block'
    keys = ','.join(f'"{k}"' for k in CFG_KEYS)
    loader = LOADER.format(top=WORK_END - 1, action=action, host=host, host1=host - 1, hostend=host + 63,
                           block=block, last=len(CFG_KEYS) - 1, keys=keys)
    (dest / 'PICOTERM.BAS').write_bytes(cpc_text(loader))
    # Default settings file, from the defaults assembled into the binary.
    values = body[block - LOAD:action - LOAD]
    cfg = ''.join(f'{k}={v}\n' for k, v in zip(CFG_KEYS, values)) + 'HOST=\n'
    (dest / 'PICOTERM.CFG').write_bytes(cpc_text(cfg))

    disk([dest / 'PICOTERM.BAS', dest / 'PICOTERM.BIN', dest / 'PICOTERM.CFG'], dest / 'PICOTERM.DSK', 'PICOTERM')
    print(f'PICOTERM.BIN {length} bytes at &{LOAD:04X}-&{LOAD + length - 1:04X}; '
          f'work area &8000-&{WORK_END - 1:04X}')
    print('AMSDOS header, memory bounds, CRLF loader and settings, DSK: PASS')


if __name__ == '__main__':
    main()
