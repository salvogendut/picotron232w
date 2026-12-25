"""Build a C128 CP/M data disk in 1541 format (D64): 1 KB blocks, 64
directory entries, logical sector L of a track at physical (5 * L) mod n,
data from logical sector 2 (sectors 0 and 5 of track 1 are the boot area)."""
import sys

NAT = [0] + [21] * 17 + [19] * 7 + [18] * 6 + [17] * 5
TOTAL = sum(NAT)                      # 683
SKEW, FIRST, BLOCK, DIR_BLOCKS, ENTRIES = 5, 2, 1024, 2, 64
BLOCKS = (TOTAL - FIRST) * 256 // BLOCK

def phys_offset(lidx):
    for t in range(1, 36):
        n = NAT[t]
        if lidx < n:
            return (sum(NAT[1:t]) + (lidx * SKEW) % n) * 256
        lidx -= n
    raise ValueError('past the end of the disk')

def put_block(img, b, data):
    data = data.ljust(BLOCK, b'\x1a')
    for k in range(BLOCK // 256):
        o = phys_offset(FIRST + b * 4 + k)
        img[o:o + 256] = data[k * 256:(k + 1) * 256]

def get_block(img, b):
    return b''.join(bytes(img[o:o + 256]) for o in
                    (phys_offset(FIRST + b * 4 + k) for k in range(BLOCK // 256)))

def read_files(img):
    """The user-0 files of an image as {name: bytes}, cut to whole records."""
    dirs = b''.join(get_block(img, b) for b in range(DIR_BLOCKS))
    parts = {}
    for slot in range(ENTRIES):
        e = dirs[slot * 32:(slot + 1) * 32]
        if e[0] != 0:
            continue
        name = e[1:9].decode('latin-1').rstrip() + '.' + e[9:12].decode('latin-1').rstrip()
        ex = (e[12] & 31) | (e[14] << 5)
        data = b''.join(get_block(img, blk) for blk in e[16:] if blk)
        parts.setdefault(name.rstrip('.'), []).append((ex, data[:e[15] * 128]))
    return {n: b''.join(d for _, d in sorted(p)) for n, p in parts.items()}

def fcb_name(name):
    base, _, ext = name.upper().partition('.')
    if not (1 <= len(base) <= 8 and len(ext) <= 3):
        raise ValueError(f'not an 8.3 name: {name}')
    return base.ljust(8).encode() + ext.ljust(3).encode()

def build(files, boot=None):
    img = bytearray(TOTAL * 256)
    if boot: img[0:256] = boot
    dirs = bytearray(b'\xe5' * (DIR_BLOCKS * BLOCK))
    nxt, slot = DIR_BLOCKS, 0
    for name, data in files:
        records = (len(data) + 127) // 128
        blocks = [data[i:i + BLOCK] for i in range(0, max(len(data), 1), BLOCK)]
        for ex in range((len(blocks) + 15) // 16 or 1):
            part = blocks[ex * 16:(ex + 1) * 16]
            if slot >= ENTRIES or nxt + len(part) > BLOCKS:
                raise ValueError('disk full')
            alloc = []
            for blk in part:
                put_block(img, nxt, blk); alloc.append(nxt); nxt += 1
            rc = min(128, records - ex * 128)
            e = bytes([0]) + fcb_name(name) + bytes([ex & 31, 0, ex >> 5, rc])
            e += bytes(alloc).ljust(16, b'\0')
            dirs[slot * 32:(slot + 1) * 32] = e
            slot += 1
    for b in range(DIR_BLOCKS):
        put_block(img, b, bytes(dirs[b * BLOCK:(b + 1) * BLOCK]))
    return bytes(img)

if __name__ == '__main__':
    out, paths = sys.argv[1], sys.argv[2:]
    import os
    files = [(os.path.basename(p), open(p, 'rb').read()) for p in paths]
    open(out, 'wb').write(build(files))
