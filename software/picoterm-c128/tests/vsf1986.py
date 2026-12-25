"""Read the C128's RAM and the VDC's RAM and registers from a 1986 snapshot
(.vsf, private module 1986STATE). The module stores emulator structures
whose sizes its header gives; the VDC block is written up to its host
framebuffer pointer, and its 64 KB of RAM is the last field before it.
Like the real DRAM wiring, 1986 rearranges VDC addresses when R28's 16K/64K
bit does not match the RAM fitted (CP/M leaves 16K mode on a 64K VDC)."""
import struct

HEADER = 36                     # magic, schema, endianness, bool size, 7 sizes
CPU_PRIVATE = 32
RAM_TOTAL, COLOR_RAM, VDC_RAM = 0x20000, 0x800, 0x10000


class Snapshot:
    def __init__(self, path):
        data = open(path, 'rb').read()
        pos = data.index(b'1986STATE\0')
        size = struct.unpack_from('<I', data, pos + 18)[0]
        p = data[pos + 22:pos + size]
        if struct.unpack_from('<I', p, 0)[0] != 0x36383931:
            raise ValueError('not a 1986 state module')
        sz_z80, sz_mmu, sz_vic = struct.unpack_from('<III', p, 8)
        o = HEADER + CPU_PRIVATE + sz_z80 + sz_mmu
        self.ram = p[o:o + RAM_TOTAL]
        o += RAM_TOTAL + COLOR_RAM + 1 + sz_vic
        prefix = struct.unpack_from('<I', p, o)[0]
        vdc = p[o + 4:o + 4 + prefix]
        self.regs = vdc[1:65]
        for pad in range(0, 8, 2):          # RAM follows the u16 address mask
            r = prefix - VDC_RAM - pad
            if vdc[r - 2:r] in (b'\xff\xff', b'\xff\x3f'):
                self.vram = vdc[r:r + VDC_RAM]
                self.fitted64 = vdc[r - 2:r] == b'\xff\xff'
                break
        else:
            raise ValueError('VDC RAM not found')

    def vdc_byte(self, addr):
        """A byte at VDC address addr, as the VDC reads it."""
        mode64 = bool(self.regs[28] & 0x10)
        if mode64 == self.fitted64:
            a = addr if mode64 else addr & 0x3FFF
        elif not mode64:
            a = (addr & 0x80FF) | ((addr & 0x3F00) << 1) | (addr & 0x0100)
        else:
            a = (addr & 0x00FF) | ((addr & 0x7E00) >> 1)
        return self.vram[a & 0xFFFF]

    def vdc_bytes(self, addr, n):
        return bytes(self.vdc_byte((addr + i) & 0xFFFF) for i in range(n))

    def text(self, rows=25, cols=80):
        """The screen as rows of (text, attributes), from R12/13 and R20/21."""
        t = self.regs[12] << 8 | self.regs[13]
        a = self.regs[20] << 8 | self.regs[21]
        out = []
        for r in range(rows):
            chars = self.vdc_bytes(t + r * cols, cols)
            attrs = self.vdc_bytes(a + r * cols, cols)
            out.append((chars, attrs))
        return out

    def find(self, needle):
        """Offsets of needle in C128 RAM (both banks)."""
        hits, i = [], self.ram.find(needle)
        while i >= 0:
            hits.append(i)
            i = self.ram.find(needle, i + 1)
        return hits


def screen_lines(snap):
    """Printable lines: CP437 128-255 as '#', control and other as '.'."""
    lines = []
    for chars, attrs in snap.text():
        lines.append(''.join(chr(c) if 32 <= c < 127 else '#' if c >= 128 else '.' for c in chars))
    return lines
