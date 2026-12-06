#!/usr/bin/env python3
"""PICOTERM CP437 extension glyphs, codes 128-255, drawn for CPC Mode 2.

Printable ASCII (32-126) comes from the CPC's own character ROM at run time,
so these glyphs follow its conventions: two-pixel vertical strokes, column 7
left blank for letter spacing, lower-case x-height on rows 2-6, descenders on
row 7. Box-drawing glyphs use the full cell so neighbouring cells join:
single horizontal lines on row 3 (the row of the ROM's '-'), double lines on
rows 2 and 4, single vertical lines on columns 3-4, double on 1-2 and 5-6.

Running this file writes ../src/font_ext.s (1024 bytes, glyph-major, scanline
0 first). Use --preview PATH to also write a PNG contact sheet.
"""
from pathlib import Path
import sys

BLANK = ['........'] * 8

# Accents occupy rows 0-1 above an x-height letter on rows 2-6.
ACUTE = ['....##..', '...##...']
GRAVE = ['..##....', '...##...']
CIRC = ['..####..', '.##..##.']
DIAER = ['.##..##.', '........']
RING = ['...##...', '..#..#..']
TILDE = ['.###.##.', '##.###..']

# Five-row bodies (rows 2-6).
a5 = ['.####...', '....##..', '.#####..', '##..##..', '.###.##.']
e5 = ['..####..', '.##..##.', '.######.', '.##.....', '..####..']
i5 = ['..###...', '...##...', '...##...', '...##...', '..####..']
o5 = ['..####..', '.##..##.', '.##..##.', '.##..##.', '..####..']
u5 = ['.##..##.', '.##..##.', '.##..##.', '.##..##.', '..#####.']
c5 = ['..####..', '.##..##.', '.##.....', '.##..##.', '..####..']
n5 = ['##.###..', '.##..##.', '.##..##.', '.##..##.', '.##..##.']
A5 = ['..###...', '.##.##..', '##...##.', '#######.', '##...##.']
E5 = ['#######.', '.##.....', '.#####..', '.##.....', '#######.']
O5 = ['.#####..', '##...##.', '##...##.', '##...##.', '.#####..']
U5 = ['##...##.', '##...##.', '##...##.', '##...##.', '.#####..']
N5 = ['##...##.', '###..##.', '##.####.', '##..###.', '##...##.']


def accented(accent, body, row7='........'):
    return accent + body + [row7]


def raised(body, bar):
    """Ordinal indicators: a small letter on rows 0-4 and a bar on row 6."""
    return body + ['........', bar, '........']


GLYPHS = {
    0x80: ['..####..', '.##..##.', '##......', '##......', '##......',
           '.##..##.', '..####..', '...##...'],                      # Ç
    0x81: accented(DIAER, u5),                                        # ü
    0x82: accented(ACUTE, e5),                                        # é
    0x83: accented(CIRC, a5),                                         # â
    0x84: accented(DIAER, a5),                                        # ä
    0x85: accented(GRAVE, a5),                                        # à
    0x86: accented(RING, a5),                                         # å
    0x87: accented(['........'] * 2, c5, '...##...'),                 # ç
    0x88: accented(CIRC, e5),                                         # ê
    0x89: accented(DIAER, e5),                                        # ë
    0x8A: accented(GRAVE, e5),                                        # è
    0x8B: accented(DIAER, i5),                                        # ï
    0x8C: accented(CIRC, i5),                                         # î
    0x8D: accented(GRAVE, i5),                                        # ì
    0x8E: accented(DIAER, A5),                                        # Ä
    0x8F: accented(RING, A5),                                         # Å
    0x90: accented(ACUTE, E5),                                        # É
    0x91: ['........', '........', '.##.###.', '...##..#', '.######.',
           '##.##...', '.##.###.', '........'],                      # æ
    0x92: ['..######', '.##.##..', '##..##..', '#######.', '##..##..',
           '##..##..', '##..####', '........'],                      # Æ
    0x93: accented(CIRC, o5),                                         # ô
    0x94: accented(DIAER, o5),                                        # ö
    0x95: accented(GRAVE, o5),                                        # ò
    0x96: accented(CIRC, u5),                                         # û
    0x97: accented(GRAVE, u5),                                        # ù
    0x98: ['.##..##.', '........', '.##..##.', '.##..##.', '.##..##.',
           '..#####.', '.....##.', '.#####..'],                      # ÿ
    0x99: accented(DIAER, O5),                                        # Ö
    0x9A: accented(DIAER, U5),                                        # Ü
    0x9B: ['...##...', '..####..', '.##..##.', '.##.....', '.##..##.',
           '..####..', '...##...', '........'],                      # ¢
    0x9C: ['..###...', '.##.##..', '.##.....', '####....', '.##.....',
           '.##..##.', '######..', '........'],                      # £
    0x9D: ['##...##.', '.##.##..', '..###...', '.#####..', '...##...',
           '.#####..', '...##...', '........'],                      # ¥
    0x9E: ['####....', '.##.##..', '.##.##..', '.####.#.', '.##..###',
           '.##...#.', '####..##', '........'],                      # ₧
    0x9F: ['....###.', '...##...', '.######.', '...##...', '...##...',
           '...##...', '##.##...', '.###....'],                      # ƒ
    0xA0: accented(ACUTE, a5),                                        # á
    0xA1: accented(ACUTE, i5),                                        # í
    0xA2: accented(ACUTE, o5),                                        # ó
    0xA3: accented(ACUTE, u5),                                        # ú
    0xA4: accented(TILDE, n5),                                        # ñ
    0xA5: accented(TILDE, N5),                                        # Ñ
    0xA6: raised(a5, '.######.'),                                     # ª
    0xA7: raised(o5, '.######.'),                                     # º
    0xA8: ['...##...', '........', '...##...', '..##....', '.##..##.',
           '.##..##.', '..####..', '........'],                      # ¿
    0xA9: ['........', '........', '........', '.######.', '.##.....',
           '.##.....', '........', '........'],                      # ⌐
    0xAA: ['........', '........', '........', '.######.', '.....##.',
           '.....##.', '........', '........'],                      # ¬
    0xAB: ['.#....#.', '##...#..', '.#..#...', '...#.##.', '..#...#.',
           '.#...#..', '#...###.', '........'],                      # ½
    0xAC: ['.#....#.', '##...#..', '.#..#...', '...#.#..', '..#.##..',
           '.#.####.', '#....#..', '........'],                      # ¼
    0xAD: ['...##...', '........', '...##...', '...##...', '...##...',
           '...##...', '...##...', '........'],                      # ¡
    0xAE: ['........', '..##.##.', '.##.##..', '##.##...', '.##.##..',
           '..##.##.', '........', '........'],                      # «
    0xAF: ['........', '##.##...', '.##.##..', '..##.##.', '.##.##..',
           '##.##...', '........', '........'],                      # »
    # Shades and blocks
    0xB0: ['#...#...', '..#...#.'] * 4,                               # ░
    0xB1: ['#.#.#.#.', '.#.#.#.#'] * 4,                               # ▒
    0xB2: ['.###.###', '##.###.#'] * 4,                               # ▓
    0xDB: ['########'] * 8,                                           # █
    0xDC: ['........'] * 4 + ['########'] * 4,                        # ▄
    0xDD: ['####....'] * 8,                                           # ▌
    0xDE: ['....####'] * 8,                                           # ▐
    0xDF: ['########'] * 4 + ['........'] * 4,                        # ▀
    # Greek, mathematics and symbols
    0xE0: ['........', '........', '.###.##.', '##.###..', '##..#...',
           '##.###..', '.###.##.', '........'],                      # α
    0xE1: ['..###...', '.##.##..', '.##.##..', '.####...', '.##.##..',
           '.##..##.', '.##.##..', '.##.....'],                      # ß
    0xE2: ['#######.', '.##...#.', '.##.....', '.##.....', '.##.....',
           '.##.....', '####....', '........'],                      # Γ
    0xE3: ['........', '........', '#######.', '.##.##..', '.##.##..',
           '.##.##..', '.##.##..', '........'],                      # π
    0xE4: ['#######.', '.##...#.', '..##....', '...##...', '..##....',
           '.##...#.', '#######.', '........'],                      # Σ
    0xE5: ['........', '........', '..#####.', '.##.##..', '.##..##.',
           '.##..##.', '..####..', '........'],                      # σ
    0xE6: ['........', '........', '.##..##.', '.##..##.', '.##..##.',
           '.#####..', '.##.....', '##......'],                      # µ
    0xE7: ['........', '........', '.######.', '#..##...', '...##...',
           '...##...', '...###..', '........'],                      # τ
    0xE8: ['.######.', '...##...', '..####..', '.##..##.', '..####..',
           '...##...', '.######.', '........'],                      # Φ
    0xE9: ['..###...', '.##.##..', '##...##.', '#######.', '##...##.',
           '.##.##..', '..###...', '........'],                      # Θ
    0xEA: ['..###...', '.##.##..', '##...##.', '##...##.', '.##.##..',
           '.##.##..', '###.###.', '........'],                      # Ω
    0xEB: ['...###..', '..##....', '...##...', '..####..', '.##..##.',
           '.##..##.', '..####..', '........'],                      # δ
    0xEC: ['........', '........', '.##.##..', '#..#..#.', '#..#..#.',
           '.##.##..', '........', '........'],                      # ∞
    0xED: ['........', '...#....', '.#####..', '##.#.##.', '##.#.##.',
           '.#####..', '...#....', '........'],                      # φ
    0xEE: ['........', '........', '..####..', '.##.....', '.####...',
           '.##.....', '..####..', '........'],                      # ε
    0xEF: ['........', '..####..', '.##..##.', '.##..##.', '.##..##.',
           '.##..##.', '.##..##.', '........'],                      # ∩
    0xF0: ['........', '.######.', '........', '.######.', '........',
           '.######.', '........', '........'],                      # ≡
    0xF1: ['...##...', '...##...', '.######.', '...##...', '...##...',
           '........', '.######.', '........'],                      # ±
    0xF2: ['.##.....', '..##....', '...##...', '..##....', '.##.....',
           '........', '.######.', '........'],                      # ≥
    0xF3: ['....##..', '...##...', '..##....', '...##...', '....##..',
           '........', '.######.', '........'],                      # ≤
    0xF4: ['....###.', '...##...', '...##...', '...##...', '...##...',
           '...##...', '...##...', '...##...'],                      # ⌠
    0xF5: ['...##...', '...##...', '...##...', '...##...', '...##...',
           '...##...', '##.##...', '.###....'],                      # ⌡
    0xF6: ['........', '...##...', '........', '.######.', '........',
           '...##...', '........', '........'],                      # ÷
    0xF7: ['........', '.###.##.', '##.###..', '........', '.###.##.',
           '##.###..', '........', '........'],                      # ≈
    0xF8: ['..###...', '.##.##..', '..###...', '........', '........',
           '........', '........', '........'],                      # °
    0xF9: ['........', '........', '........', '...##...', '...##...',
           '........', '........', '........'],                      # ∙
    0xFA: ['........', '........', '........', '........', '...##...',
           '........', '........', '........'],                      # ·
    0xFB: ['....###.', '....##..', '....##..', '#...##..', '##.##...',
           '.####...', '..##....', '........'],                      # √
    0xFC: ['##.##...', '.##.##..', '.##.##..', '.##.##..', '........',
           '........', '........', '........'],                      # ⁿ
    0xFD: ['.###....', '...##...', '..##....', '.####...', '........',
           '........', '........', '........'],                      # ²
    0xFE: ['........', '........', '..####..', '..####..', '..####..',
           '..####..', '........', '........'],                      # ■
    0xFF: BLANK,                                                      # nbsp
}

# Box drawing, U+2500 block, in CP437 order. Each tuple is (up, down, left,
# right) with 0 = none, 1 = single, 2 = double.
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

SINGLE_COLS = (3, 4)
DOUBLE_COLS = ((1, 2), (5, 6))
SINGLE_ROW = 3
DOUBLE_ROWS = (2, 4)


def box(up, down, left, right):
    """Draw one box glyph; double strokes turn corners as nested lines."""
    g = [[0] * 8 for _ in range(8)]

    def vline(cols, r0, r1):
        for r in range(r0, r1 + 1):
            for c in cols:
                g[r][c] = 1

    def hline(row, c0, c1):
        for c in range(c0, c1 + 1):
            g[row][c] = 1

    horiz = max(left, right)
    vert = max(up, down)
    # Vertical arms.
    for arm, style in (('up', up), ('down', down)):
        if not style:
            continue
        if style == 1:
            # A single vertical stops on the horizontal it meets (row 3 for a
            # single horizontal, the near double line otherwise).
            if horiz == 2:
                # Meeting a straight double horizontal: stop at the near
                # line. Turning a double corner: reach the far line.
                straight = left and right
                if arm == 'up':
                    stop = DOUBLE_ROWS[0] if straight else DOUBLE_ROWS[1]
                else:
                    stop = DOUBLE_ROWS[1] if straight else DOUBLE_ROWS[0]
            else:
                stop = SINGLE_ROW
            if up and down:
                stop = 7 if arm == 'up' else 0
            if arm == 'up':
                vline(SINGLE_COLS, 0, stop)
            else:
                vline(SINGLE_COLS, stop, 7)
            continue
        for side, cols in (('left', DOUBLE_COLS[0]), ('right', DOUBLE_COLS[1])):
            side_arm = left if side == 'left' else right
            other = down if arm == 'up' else up
            if other:                       # straight through
                end = 7 if arm == 'up' else 0
            elif not horiz:
                end = 7 if arm == 'up' else 0
            elif side_arm:                  # inner stroke of the corner
                if side_arm == 2:
                    end = DOUBLE_ROWS[0] if arm == 'up' else DOUBLE_ROWS[1]
                else:
                    end = SINGLE_ROW
            else:                           # outer stroke of the corner
                if horiz == 2:
                    end = DOUBLE_ROWS[1] if arm == 'up' else DOUBLE_ROWS[0]
                else:
                    end = SINGLE_ROW
            if side_arm and other:
                # Tee: the stroke facing the horizontal arm breaks around it.
                if side_arm == 2:
                    if arm == 'up':
                        vline(cols, 0, DOUBLE_ROWS[0])
                    else:
                        vline(cols, DOUBLE_ROWS[1], 7)
                else:
                    if arm == 'up':
                        vline(cols, 0, SINGLE_ROW)
                    else:
                        vline(cols, SINGLE_ROW, 7)
                continue
            if arm == 'up':
                vline(cols, 0, end)
            else:
                vline(cols, end, 7)
    # Horizontal arms.
    for arm, style in (('left', left), ('right', right)):
        if not style:
            continue
        if style == 1:
            if vert == 2:
                straight = up and down
                if arm == 'left':
                    stop = DOUBLE_COLS[0][1] if straight else DOUBLE_COLS[1][1]
                else:
                    stop = DOUBLE_COLS[1][0] if straight else DOUBLE_COLS[0][0]
                if left and right:
                    stop = 7 if arm == 'left' else 0
            else:
                stop = SINGLE_COLS[1] if arm == 'left' else SINGLE_COLS[0]
                if left and right:
                    stop = 7 if arm == 'left' else 0
            if arm == 'left':
                hline(SINGLE_ROW, 0, stop)
            else:
                hline(SINGLE_ROW, stop, 7)
            continue
        for side, row in (('top', DOUBLE_ROWS[0]), ('bottom', DOUBLE_ROWS[1])):
            side_arm = up if side == 'top' else down
            other = right if arm == 'left' else left
            if other and not side_arm:      # straight through on this side
                c0, c1 = 0, 7
                hline(row, c0, c1)
                continue
            if other and side_arm:          # crossing/tee: break at the vertical
                if side_arm == 2:
                    if arm == 'left':
                        hline(row, 0, DOUBLE_COLS[0][1])
                    else:
                        hline(row, DOUBLE_COLS[1][0], 7)
                else:
                    if arm == 'left':
                        hline(row, 0, SINGLE_COLS[0] - 1)
                    else:
                        hline(row, SINGLE_COLS[1] + 1, 7)
                continue
            if not vert:
                hline(row, 0, 7)
                continue
            if side_arm:                    # inner stroke of the corner
                if side_arm == 2:
                    end = DOUBLE_COLS[0][1] if arm == 'left' else DOUBLE_COLS[1][0]
                else:
                    end = SINGLE_COLS[1] if arm == 'left' else SINGLE_COLS[0]
            else:                           # outer stroke of the corner
                if vert == 2:
                    end = DOUBLE_COLS[1][1] if arm == 'left' else DOUBLE_COLS[0][0]
                else:
                    end = SINGLE_COLS[1] if arm == 'left' else SINGLE_COLS[0]
            if arm == 'left':
                hline(row, 0, end)
            else:
                hline(row, end, 7)
    return [''.join('#' if p else '.' for p in row) for row in g]


for code, arms in BOX.items():
    GLYPHS[code] = box(*arms)


def glyph_bytes(code):
    rows = GLYPHS[code]
    assert len(rows) == 8 and all(len(r) == 8 and set(r) <= {'.', '#'} for r in rows), hex(code)
    return bytes(int(r.replace('#', '1').replace('.', '0'), 2) for r in rows)


def extension_font():
    """1024 bytes: glyphs 128-255, eight scanlines each, scanline 0 first."""
    missing = [hex(c) for c in range(0x80, 0x100) if c not in GLYPHS]
    assert not missing, missing
    return b''.join(glyph_bytes(c) for c in range(0x80, 0x100))


def write_source(path):
    data = extension_font()
    lines = ['; Generated by tools/font.py - do not edit.',
             '; CP437 glyphs 128-255, 8 bytes each, scanline 0 first.',
             'font_ext:']
    for code in range(0x80, 0x100):
        chunk = data[(code - 0x80) * 8:(code - 0x7F) * 8]
        lines.append('    defb ' + ','.join(f'#{b:02X}' for b in chunk) + f'  ; {code:02X}')
    path.write_text('\n'.join(lines) + '\n')


def preview(path, rom_font=None, scale=3):
    """Contact sheet of all 256 codes; ASCII from rom_font if supplied."""
    from PIL import Image
    font = bytearray(2048)
    if rom_font:
        font[32 * 8:127 * 8] = rom_font[32 * 8:127 * 8]
    font[0x400:] = extension_font()
    img = Image.new('L', (16 * 9 * 2 * scale, 16 * 9 * scale), 0)
    px = img.load()
    for code in range(256):
        gx, gy = (code % 16) * 9 * 2, (code // 16) * 9
        for r in range(8):
            for c in range(8):
                if font[code * 8 + r] & (0x80 >> c):
                    for dy in range(scale):
                        for dx in range(2 * scale):
                            px[(gx + c * 2) * scale + dx, (gy + r) * scale + dy] = 255
    img.save(path)


if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    write_source(here.parent / 'src' / 'font_ext.s')
    if len(sys.argv) >= 3 and sys.argv[1] == '--preview':
        rom = Path(sys.argv[3]).read_bytes()[0x3800:0x4000] if len(sys.argv) > 3 else None
        preview(sys.argv[2], rom)
