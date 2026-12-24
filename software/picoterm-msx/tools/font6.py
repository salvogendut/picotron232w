#!/usr/bin/env python3
"""PICOTERM MSX CP437 glyphs, codes 128-255, for the V9938 TEXT 2 cell.

A TEXT 2 cell is 6 pixels wide: bits 7-2 of each pattern byte. Printable
ASCII comes from the MSX's own character ROM at run time, so these glyphs
follow its conventions: letters five pixels wide in columns 0-4 with column
5 left blank for spacing, capitals on rows 0-6, lower case x-height on rows
2-6, descenders on rows 6-7. Box-drawing glyphs use the full cell so
neighbouring cells join: single horizontal lines on row 3 (the row of the
ROM's '-'), double lines on rows 2 and 4, single vertical lines on column 2
(the ROM's '|'), double on columns 1 and 3.

Running this file writes ../src/font_ext.s (128 glyphs of 8 bytes, glyph
major, scanline 0 first, plus a backslash for machines whose ROM has a yen
sign at 5Ch). Use --preview PATH [ROM] to also write a PNG contact sheet;
ROM is an MSX main ROM image to take ASCII from.
"""
from pathlib import Path
import sys

W, H = 6, 8
BLANK = ['......'] * H

# Accents occupy rows 0-1 above an x-height letter on rows 2-6.
ACUTE = ['...#.', '..#..']
GRAVE = ['.#...', '..#..']
CIRC = ['..#..', '.#.#.']
DIAER = ['.#.#.', '.....']
RING = ['..#..', '.#.#.']
TILDE = ['.##.#', '#..#.']
NONE = ['.....', '.....']

# Five-row bodies (rows 2-6), shaped like the MSX ROM's letters.
a5 = ['.###.', '....#', '.####', '#...#', '.####']
e5 = ['.###.', '#...#', '#####', '#....', '.###.']
i5 = ['.##..', '..#..', '..#..', '..#..', '.###.']
o5 = ['.###.', '#...#', '#...#', '#...#', '.###.']
u5 = ['#...#', '#...#', '#...#', '#..##', '.##.#']
c5 = ['.###.', '#....', '#....', '#...#', '.###.']
n5 = ['#.##.', '##..#', '#...#', '#...#', '#...#']
A5 = ['.###.', '#...#', '#####', '#...#', '#...#']
E5 = ['#####', '#....', '####.', '#....', '#####']
O5 = ['.###.', '#...#', '#...#', '#...#', '.###.']
U5 = ['#...#', '#...#', '#...#', '#...#', '.###.']
N5 = ['#...#', '##..#', '#.#.#', '#..##', '#...#']


def accented(accent, body, row7='.....'):
    return accent + body + [row7]


def raised(body, bar='#####'):
    """Ordinal indicators: a small letter on rows 0-4 and a bar on row 6."""
    return body + ['.....', bar, '.....']


GLYPHS = {
    0x80: ['.###.', '#...#', '#....', '#....', '#...#', '.###.', '..#..', '.#...'],   # Ç
    0x81: accented(DIAER, u5),                                                     # ü
    0x82: accented(ACUTE, e5),                                                     # é
    0x83: accented(CIRC, a5),                                                      # â
    0x84: accented(DIAER, a5),                                                     # ä
    0x85: accented(GRAVE, a5),                                                     # à
    0x86: accented(RING, a5),                                                      # å
    0x87: accented(NONE, c5, '.##..'),                                             # ç
    0x88: accented(CIRC, e5),                                                      # ê
    0x89: accented(DIAER, e5),                                                     # ë
    0x8A: accented(GRAVE, e5),                                                     # è
    0x8B: accented(DIAER, i5),                                                     # ï
    0x8C: accented(CIRC, i5),                                                      # î
    0x8D: accented(GRAVE, i5),                                                     # ì
    0x8E: accented(DIAER, A5),                                                     # Ä
    0x8F: accented(RING, A5),                                                      # Å
    0x90: accented(ACUTE, E5),                                                     # É
    0x91: ['.....', '.....', '##.#.', '..#.#', '.####', '#.#..', '.#.##', '.....'],   # æ
    0x92: ['.####', '#.#..', '#.#..', '####.', '#.#..', '#.#..', '#.###', '.....'],   # Æ
    0x93: accented(CIRC, o5),                                                      # ô
    0x94: accented(DIAER, o5),                                                     # ö
    0x95: accented(GRAVE, o5),                                                     # ò
    0x96: accented(CIRC, u5),                                                      # û
    0x97: accented(GRAVE, u5),                                                     # ù
    0x98: ['.#.#.', '.....', '#...#', '#...#', '#...#', '.####', '....#', '.###.'],   # ÿ
    0x99: accented(DIAER, O5),                                                     # Ö
    0x9A: accented(DIAER, U5),                                                     # Ü
    0x9B: ['..#..', '.####', '#.#..', '#.#..', '#.#..', '.####', '..#..', '.....'],   # ¢
    0x9C: ['..##.', '.#..#', '.#...', '####.', '.#...', '.#...', '#####', '.....'],   # £
    0x9D: ['#...#', '.#.#.', '..#..', '#####', '..#..', '#####', '..#..', '.....'],   # ¥
    0x9E: ['###..', '#..#.', '###..', '#..#.', '#.###', '#..#.', '#..##', '.....'],   # ₧
    0x9F: ['...##', '..#..', '.###.', '..#..', '..#..', '..#..', '#.#..', '.#...'],   # ƒ
    0xA0: accented(ACUTE, a5),                                                     # á
    0xA1: accented(ACUTE, i5),                                                     # í
    0xA2: accented(ACUTE, o5),                                                     # ó
    0xA3: accented(ACUTE, u5),                                                     # ú
    0xA4: accented(TILDE, n5),                                                     # ñ
    0xA5: accented(TILDE, N5),                                                     # Ñ
    0xA6: raised(a5),                                                              # ª
    0xA7: raised(o5),                                                              # º
    0xA8: ['..#..', '.....', '..#..', '.#...', '#....', '#...#', '.###.', '.....'],   # ¿
    0xA9: ['.....', '.....', '.....', '#####', '#....', '#....', '.....', '.....'],   # ⌐
    0xAA: ['.....', '.....', '.....', '#####', '....#', '....#', '.....', '.....'],   # ¬
    0xAB: ['#....', '#..#.', '#.#..', '.#.##', '#...#', '...#.', '..###', '.....'],   # ½
    0xAC: ['#....', '#..#.', '#.#..', '.#.#.', '#.##.', '.####', '...#.', '.....'],   # ¼
    0xAD: ['..#..', '.....', '..#..', '..#..', '..#..', '..#..', '..#..', '.....'],   # ¡
    0xAE: ['.....', '..#.#', '.#.#.', '#.#..', '.#.#.', '..#.#', '.....', '.....'],   # «
    0xAF: ['.....', '#.#..', '.#.#.', '..#.#', '.#.#.', '#.#..', '.....', '.....'],   # »
    # Shades and blocks. Horizontal periods divide 6 so that cells tile.
    0xB0: ['#..#..', '......', '.#..#.', '......'] * 2,                            # ░
    0xB1: ['#.#.#.', '.#.#.#'] * 4,                                                # ▒
    0xB2: ['.##.##', '######', '#.##.#', '######'] * 2,                            # ▓
    0xDB: ['######'] * 8,                                                          # █
    0xDC: ['......'] * 4 + ['######'] * 4,                                         # ▄
    0xDD: ['###...'] * 8,                                                          # ▌
    0xDE: ['...###'] * 8,                                                          # ▐
    0xDF: ['######'] * 4 + ['......'] * 4,                                         # ▀
    # Greek, mathematics and symbols
    0xE0: ['.....', '.....', '.##.#', '#..#.', '#..#.', '#..#.', '.##.#', '.....'],   # α
    0xE1: ['.##..', '#..#.', '#.#..', '#..#.', '#...#', '#...#', '#.##.', '#....'],   # ß
    0xE2: ['#####', '#....', '#....', '#....', '#....', '#....', '#....', '.....'],   # Γ
    0xE3: ['.....', '.....', '#####', '.#.#.', '.#.#.', '.#.#.', '.#.#.', '.....'],   # π
    0xE4: ['#####', '#....', '.#...', '..#..', '.#...', '#....', '#####', '.....'],   # Σ
    0xE5: ['.....', '.....', '.####', '#..#.', '#...#', '#...#', '.###.', '.....'],   # σ
    0xE6: ['.....', '.....', '#..#.', '#..#.', '#..#.', '###.#', '#....', '#....'],   # µ
    0xE7: ['.....', '.....', '#####', '..#..', '..#..', '..#..', '...#.', '.....'],   # τ
    0xE8: ['#####', '..#..', '.###.', '#.#.#', '.###.', '..#..', '#####', '.....'],   # Φ
    0xE9: ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '.###.', '.....'],   # Θ
    0xEA: ['.###.', '#...#', '#...#', '#...#', '.#.#.', '.#.#.', '##.##', '.....'],   # Ω
    0xEB: ['..##.', '.#...', '..#..', '.###.', '#...#', '#...#', '.###.', '.....'],   # δ
    0xEC: ['.....', '.....', '.#.#.', '#.#.#', '#.#.#', '.#.#.', '.....', '.....'],   # ∞
    0xED: ['.....', '..#..', '.###.', '#.#.#', '#.#.#', '.###.', '..#..', '.....'],   # φ
    0xEE: ['.....', '.....', '.###.', '#....', '.##..', '#....', '.###.', '.....'],   # ε
    0xEF: ['.....', '.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.....'],   # ∩
    0xF0: ['.....', '#####', '.....', '#####', '.....', '#####', '.....', '.....'],   # ≡
    0xF1: ['..#..', '..#..', '#####', '..#..', '..#..', '.....', '#####', '.....'],   # ±
    0xF2: ['.#...', '..#..', '...#.', '..#..', '.#...', '.....', '#####', '.....'],   # ≥
    0xF3: ['...#.', '..#..', '.#...', '..#..', '...#.', '.....', '#####', '.....'],   # ≤
    0xF4: ['...##', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'],   # ⌠
    0xF5: ['..#..', '..#..', '..#..', '..#..', '..#..', '..#..', '#.#..', '.#...'],   # ⌡
    0xF6: ['.....', '..#..', '.....', '#####', '.....', '..#..', '.....', '.....'],   # ÷
    0xF7: ['.....', '.##.#', '#.##.', '.....', '.##.#', '#.##.', '.....', '.....'],   # ≈
    0xF8: ['.##..', '#..#.', '.##..', '.....', '.....', '.....', '.....', '.....'],   # °
    0xF9: ['.....', '.....', '.....', '.###.', '.###.', '.....', '.....', '.....'],   # ∙
    0xFA: ['.....', '.....', '.....', '.....', '..#..', '.....', '.....', '.....'],   # ·
    0xFB: ['...##', '...#.', '...#.', '#..#.', '.#.#.', '..#..', '.....', '.....'],   # √
    0xFC: ['#.#..', '##.#.', '#..#.', '#..#.', '.....', '.....', '.....', '.....'],   # ⁿ
    0xFD: ['.##..', '...#.', '..#..', '.###.', '.....', '.....', '.....', '.....'],   # ²
    0xFE: ['.....', '.....', '.###.', '.###.', '.###.', '.###.', '.....', '.....'],   # ■
    0xFF: BLANK,                                                                   # nbsp
}

# Backslash, drawn like the international MSX ROM's: Japanese and Korean
# machines have a currency sign at 5Ch, which a terminal cannot use.
BACKSLASH = ['.....', '#....', '.#...', '..#..', '...#.', '....#', '.....', '.....']

# Box drawing in CP437 order: (up, down, left, right), 0 none, 1 single,
# 2 double.
BOX = {
    0xB3: (1, 1, 0, 0), 0xB4: (1, 1, 1, 0), 0xB5: (1, 1, 2, 0), 0xB6: (2, 2, 1, 0),
    0xB7: (0, 2, 1, 0), 0xB8: (0, 1, 2, 0), 0xB9: (2, 2, 2, 0), 0xBA: (2, 2, 0, 0),
    0xBB: (0, 2, 2, 0), 0xBC: (2, 0, 2, 0), 0xBD: (2, 0, 1, 0), 0xBE: (1, 0, 2, 0),
    0xBF: (0, 1, 1, 0), 0xC0: (1, 0, 0, 1), 0xC1: (1, 0, 1, 1), 0xC2: (0, 1, 1, 1),
    0xC3: (1, 1, 0, 1), 0xC4: (0, 0, 1, 1), 0xC5: (1, 1, 1, 1), 0xC6: (1, 1, 0, 2),
    0xC7: (2, 2, 0, 1), 0xC8: (2, 0, 0, 2), 0xC9: (0, 2, 0, 2), 0xCA: (2, 0, 2, 2),
    0xCB: (0, 2, 2, 2), 0xCC: (2, 2, 0, 2), 0xCD: (0, 0, 2, 2), 0xCE: (2, 2, 2, 2),
    0xCF: (1, 0, 2, 2), 0xD0: (2, 0, 1, 1), 0xD1: (0, 1, 2, 2), 0xD2: (0, 2, 1, 1),
    0xD3: (2, 0, 0, 1), 0xD4: (1, 0, 0, 2), 0xD5: (0, 1, 0, 2), 0xD6: (0, 2, 0, 1),
    0xD7: (2, 2, 1, 1), 0xD8: (1, 1, 2, 2), 0xD9: (1, 0, 1, 0), 0xDA: (0, 1, 0, 1),
}

S_COL, D_COLS = 2, (1, 3)          # single vertical, double verticals
S_ROW, D_ROWS = 3, (2, 4)          # single horizontal, double horizontals
LAST_COL, LAST_ROW = W - 1, H - 1


def box(up, down, left, right):
    """One box glyph. A stroke runs from its edge to where it meets the
    strokes of the other direction; double corners nest, and in a tee the
    straight double line breaks only on the side the arm joins."""
    g = [[0] * W for _ in range(H)]

    def vline(col, r0, r1):
        for r in range(r0, r1 + 1):
            g[r][col] = 1

    def hline(row, c0, c1):
        for c in range(c0, c1 + 1):
            g[row][c] = 1

    horiz, vert = max(left, right), max(up, down)
    # Vertical strokes: (column, side) where side is the horizontal arm on
    # that column's side of the cell.
    if vert == 1:
        if up and down:
            vline(S_COL, 0, LAST_ROW)
        elif up:
            vline(S_COL, 0, S_ROW if horiz < 2 else (D_ROWS[0] if left and right else D_ROWS[1]))
        elif down:
            vline(S_COL, S_ROW if horiz < 2 else (D_ROWS[1] if left and right else D_ROWS[0]), LAST_ROW)
    elif vert == 2:
        for col, side in ((D_COLS[0], left), (D_COLS[1], right)):
            if up and down:
                if side:                          # tee: break around the arm
                    meet = (D_ROWS[0], D_ROWS[1]) if side == 2 else (S_ROW, S_ROW)
                    vline(col, 0, meet[0])
                    vline(col, meet[1], LAST_ROW)
                else:
                    vline(col, 0, LAST_ROW)
                continue
            if not horiz:
                r0, r1 = 0, LAST_ROW
            elif side:                            # inner stroke of a corner
                near = (D_ROWS[0] if up else D_ROWS[1]) if side == 2 else S_ROW
                r0, r1 = (0, near) if up else (near, LAST_ROW)
            else:                                 # outer stroke of a corner
                far = (D_ROWS[1] if up else D_ROWS[0]) if horiz == 2 else S_ROW
                r0, r1 = (0, far) if up else (far, LAST_ROW)
            if up:
                vline(col, 0, r1)
            else:
                vline(col, r0, LAST_ROW)
    # Horizontal strokes.
    if horiz == 1:
        if left and right:
            hline(S_ROW, 0, LAST_COL)
        elif left:
            hline(S_ROW, 0, S_COL if vert < 2 else (D_COLS[0] if up and down else D_COLS[1]))
        elif right:
            hline(S_ROW, S_COL if vert < 2 else (D_COLS[1] if up and down else D_COLS[0]), LAST_COL)
    elif horiz == 2:
        for row, side in ((D_ROWS[0], up), (D_ROWS[1], down)):
            if left and right:
                if side:
                    meet = (D_COLS[0], D_COLS[1]) if side == 2 else (S_COL - 1, S_COL + 1)
                    hline(row, 0, meet[0])
                    hline(row, meet[1], LAST_COL)
                else:
                    hline(row, 0, LAST_COL)
                continue
            if not vert:
                c0, c1 = 0, LAST_COL
            elif side:
                near = (D_COLS[0] if left else D_COLS[1]) if side == 2 else S_COL
                c0, c1 = (0, near) if left else (near, LAST_COL)
            else:
                far = (D_COLS[1] if left else D_COLS[0]) if vert == 2 else S_COL
                c0, c1 = (0, far) if left else (far, LAST_COL)
            hline(row, c0, c1)
    return [''.join('#' if p else '.' for p in row) for row in g]


for code, arms in BOX.items():
    GLYPHS[code] = box(*arms)


def row_byte(row):
    row = row.ljust(W, '.')
    assert len(row) == W and set(row) <= {'.', '#'}, row
    return int(row.replace('#', '1').replace('.', '0'), 2) << (8 - W)


def glyph_bytes(rows):
    assert len(rows) == H, rows
    return bytes(row_byte(r) for r in rows)


def extension_font():
    """1024 bytes: glyphs 128-255, eight scanlines each, scanline 0 first."""
    missing = [hex(c) for c in range(0x80, 0x100) if c not in GLYPHS]
    assert not missing, missing
    return b''.join(glyph_bytes(GLYPHS[c]) for c in range(0x80, 0x100))


def write_source(path):
    data = extension_font()
    lines = ['; Generated by tools/font6.py - do not edit.',
             '; CP437 glyphs 128-255 for TEXT 2 (bits 7-2), 8 bytes each,',
             '; scanline 0 first, then a backslash for code 5Ch.',
             'font_ext:']
    for code in range(0x80, 0x100):
        chunk = data[(code - 0x80) * 8:(code - 0x7F) * 8]
        lines.append('    defb ' + ','.join(f'#{b:02X}' for b in chunk) + f'  ; {code:02X}')
    lines.append('font_bslash:')
    lines.append('    defb ' + ','.join(f'#{b:02X}' for b in glyph_bytes(BACKSLASH)))
    path.write_text('\n'.join(lines) + '\n')


def rom_ascii(rom):
    """Codes 0-127 of an MSX main ROM's font (CGTABL at 0004h)."""
    base = rom[4] | rom[5] << 8
    return rom[base:base + 1024]


def preview(path, rom=None, scale=3):
    """Contact sheet of all 256 codes as TEXT 2 shows them."""
    from PIL import Image
    font = bytearray(2048)
    if rom:
        font[32 * 8:127 * 8] = rom_ascii(rom)[32 * 8:127 * 8]
    font[0x5C * 8:0x5D * 8] = glyph_bytes(BACKSLASH)
    font[0x400:] = extension_font()
    cw, ch = W + 2, H + 2
    img = Image.new('L', (16 * cw * 2 * scale, 16 * ch * scale), 40)
    px = img.load()
    for code in range(256):
        gx, gy = (code % 16) * cw, (code // 16) * ch
        for r in range(H):
            for c in range(W):
                on = font[code * 8 + r] & (0x80 >> c)
                for dy in range(scale):
                    for dx in range(2 * scale):
                        px[((gx + c) * 2) * scale + dx, (gy + r) * scale + dy] = 255 if on else 0
    img.save(path)


if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    write_source(here.parent / 'src' / 'font_ext.s')
    if len(sys.argv) >= 3 and sys.argv[1] == '--preview':
        rom = Path(sys.argv[3]).read_bytes() if len(sys.argv) > 3 else None
        preview(sys.argv[2], rom)
