#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the assembled c128_bus.pio opcodes (from the pioasm header) against
simulated C128 expansion-port bus cycles and the two-channel DMA table lookup.

The PIO interpreter (from the MSX firmware's model) executes the real
instruction words: one instruction per system clock, 2-cycle input
synchronisers, side-set applied at instruction start, blocking FIFOs. The bus
model adds the card's logic: U3 (74HCT138, 25 ns) qualifies IORD/IOWR with
PHI2, U2 (74LVC244, 5 ns) brings them and A0-A4 to the Pico, U1 (74LVC245,
7 ns) carries data both ways. 6502-family timing at 1 MHz: write data valid
200 ns after PHI2 rises and held 10 ns after it falls; read data needed
100 ns before PHI2 falls.

It checks logic and cycle counts; it is not a substitute for measuring the
real card on a C128.

Usage: test_pio.py build/c128_bus.pio.h
"""
import re
import sys
from collections import deque

MASK = 0xFFFFFFFF
D0, A0, PHI2, IOWR, IORD, BUS_DIR = 4, 12, 17, 18, 19, 21
T_138, T_244, T_245 = 25, 5, 7            # ns
T_MDS, T_HW, T_DSU, T_ADDR_HOLD = 200, 10, 100, 30
RELEASE_LIMIT = 100                       # ns after PHI2 falls: like a ROM cartridge


def programs(header):
    progs = {}
    for name, body in re.findall(r'static const uint16_t (\w+)_program_instructions\[\] = \{(.*?)\};', header, re.S):
        progs[name] = [int(x, 16) for x in re.findall(r'0x([0-9a-f]{4})', body)]
    meta = {}
    for name in progs:
        m = re.search(rf'#define {name}_wrap_target (\d+)\s*#define {name}_wrap (\d+)', header)
        meta[name] = (int(m.group(1)), int(m.group(2)))
    return progs, meta


class SM:
    def __init__(self, code, wrap, side_count=0, side_opt=False, side_base=0, in_base=0, out_base=0,
                 out_count=8, jmp_pin=0, fifo_depth=4):
        self.code, (self.wrap_target, self.wrap) = code, wrap
        self.side_count, self.side_opt, self.side_base = side_count, side_opt, side_base
        self.in_base, self.out_base, self.out_count, self.jmp_pin = in_base, out_base, out_count, jmp_pin
        self.pc = self.wrap_target
        self.x = self.y = self.isr = self.osr = 0
        self.isr_count = 0
        self.osr_count = 32
        self.delay = 0
        self.rx, self.tx = deque(), deque()
        self.depth = fifo_depth

    def rot_in(self, pins):
        return ((pins >> self.in_base) | (pins << (32 - self.in_base))) & MASK

    def step(self, pins, out):
        """pins: synchronised input levels. out: dict with 'val' and 'dir' masks, modified in place."""
        if self.delay:
            self.delay -= 1
            return
        w = self.code[self.pc]
        op, field, arg = w >> 13, (w >> 8) & 31, w & 255
        delay_bits = 5 - self.side_count - (1 if self.side_opt else 0)
        if self.side_count:
            side_field = field >> delay_bits
            enabled = True
            if self.side_opt:
                enabled = bool(side_field >> self.side_count)
                side_field &= (1 << self.side_count) - 1
            if enabled:
                for i in range(self.side_count):
                    bit = 1 << (self.side_base + i)
                    out['val'] = (out['val'] & ~bit) | (bit if (side_field >> i) & 1 else 0)
        delay = field & ((1 << delay_bits) - 1)
        nxt = self.wrap_target if self.pc == self.wrap else self.pc + 1
        stall = False

        def src(n):
            return {0: self.rot_in(pins), 1: self.x, 2: self.y, 3: 0, 6: self.isr, 7: self.osr}[n]

        def write_pins(field_mask_key, value):
            mask = ((1 << self.out_count) - 1) << self.out_base
            out[field_mask_key] = (out[field_mask_key] & ~mask) | ((value << self.out_base) & mask)

        if op == 0:                                  # JMP
            cond, addr = arg >> 5, arg & 31
            take = {0: True, 1: self.x == 0, 2: self.x != 0, 3: self.y == 0, 4: self.y != 0,
                    5: self.x != self.y, 6: bool((pins >> self.jmp_pin) & 1), 7: self.osr_count < 32}[cond]
            if cond == 2: self.x = (self.x - 1) & MASK
            if cond == 4: self.y = (self.y - 1) & MASK
            if take: nxt = addr
        elif op == 1:                                # WAIT
            pol, source, index = arg >> 7, (arg >> 5) & 3, arg & 31
            assert source == 0, 'only WAIT GPIO is modelled'
            stall = ((pins >> index) & 1) != pol
        elif op == 2:                                # IN (shift left)
            n = arg & 31 or 32
            v = src(arg >> 5) & ((1 << n) - 1)
            self.isr = ((self.isr << n) | v) & MASK if n < 32 else v
            self.isr_count = min(32, self.isr_count + n)
        elif op == 3:                                # OUT (shift right)
            n, dest = arg & 31 or 32, arg >> 5
            v = self.osr & ((1 << n) - 1) if n < 32 else self.osr
            self.osr = (self.osr >> n) if n < 32 else 0
            self.osr_count = min(32, self.osr_count + n)
            if dest == 0: write_pins('val', v)
            elif dest == 1: self.x = v
            elif dest == 2: self.y = v
            elif dest == 3: pass
            elif dest == 4: write_pins('dir', v)
            else: raise AssertionError(f'OUT dest {dest} not modelled')
        elif op == 4:                                # PUSH / PULL
            pull, ifx, block = arg >> 7, (arg >> 6) & 1, (arg >> 5) & 1
            assert not ifx
            if not pull:
                if len(self.rx) >= self.depth:
                    if block: stall = True
                else:
                    self.rx.append(self.isr); self.isr = 0; self.isr_count = 0
            else:
                if not self.tx:
                    if block: stall = True
                    else: self.osr = self.x; self.osr_count = 0
                else:
                    self.osr = self.tx.popleft(); self.osr_count = 0
        elif op == 5:                                # MOV
            dest, mop, source = arg >> 5, (arg >> 3) & 3, arg & 7
            v = src(source)
            if mop == 1: v = ~v & MASK
            elif mop == 2: v = int(f'{v:032b}'[::-1], 2)
            if dest == 1: self.x = v
            elif dest == 2: self.y = v
            elif dest == 6: self.isr = v; self.isr_count = 0
            elif dest == 7: self.osr = v; self.osr_count = 0
            else: raise AssertionError(f'MOV dest {dest} not modelled')
        else:
            raise AssertionError(f'opcode {op} not used by c128_bus.pio')
        if not stall:
            self.pc = nxt
            self.delay = delay


class Card:
    """Three state machines, the GPIO synchronisers and the DMA lookup."""

    def __init__(self, progs, meta, table, dma_latency=8):
        self.read = SM(progs['c128_read'], meta['c128_read'], side_count=1, side_opt=True, side_base=BUS_DIR,
                       in_base=A0, out_base=D0, out_count=8, jmp_pin=IORD)
        self.notify = SM(progs['c128_rnotify'], meta['c128_rnotify'], in_base=A0, fifo_depth=8)
        self.write = SM(progs['c128_write'], meta['c128_write'], in_base=D0, jmp_pin=PHI2, fifo_depth=8)
        base = 0x20010000                           # 128-byte aligned, like reg_table
        self.read.x = base >> 7                     # set by bus_init()
        self.base, self.table = base, table
        self.out = {'val': 0, 'dir': 1 << BUS_DIR}  # BUS_DIR LOW: U1 faces the Pico
        self.sync = deque([0, 0])
        self.dma = deque()
        self.dma_latency = dma_latency
        self.cycle = 0

    def tick(self, inputs):
        pins = self.sync.popleft()
        self.sync.append(inputs)
        for sm in (self.read, self.notify, self.write):
            sm.step(pins, self.out)
        if self.read.rx:                            # channel A pops the address, B fetches the entry
            addr = self.read.rx.popleft()
            assert (addr - self.base) % 4 == 0 and 0 <= addr - self.base < 128, hex(addr)
            self.dma.append((self.cycle + self.dma_latency, self.table[(addr - self.base) // 4]))
        while self.dma and self.dma[0][0] <= self.cycle:
            self.read.tx.append(self.dma.popleft()[1])
        self.cycle += 1

    def driving(self):
        return (self.out['dir'] >> D0) & 0xFF

    def toward_c128(self):
        return bool((self.out['val'] >> BUS_DIR) & 1)

    def driven_value(self):
        return (self.out['val'] >> D0) & 0xFF


def simulate(card, sysclk_hz, period, high, cycles):
    """Back-to-back bus cycles: PHI1 (VIC) then PHI2 (CPU) in each period.
    cycles: (kind, register, value); kind 'rd'/'wr' in our page, 'x' elsewhere.
    Two idle cycles are added at each end. Returns per-cycle results."""
    cyc = [('x', 0, 0)] * 2 + list(cycles) + [('x', 0, 0)] * 2
    ns = 1e9 / sysclk_hz

    def at(k):
        return cyc[k] if 0 <= k < len(cyc) else ('x', 0, 0)

    def phi2(tc):                                   # at the connector
        return tc - (tc // period) * period >= period - high

    def addr_cycle(tc):                             # address and R/W change T_ADDR_HOLD after PHI2 falls
        return int((tc - T_ADDR_HOLD) // period)

    def pins(t):
        tc = t - T_244
        v = (at(addr_cycle(tc))[1] & 31) << A0
        if phi2(tc): v |= 1 << PHI2
        t138 = t - T_244 - T_138
        kind = at(addr_cycle(t138))[0] if phi2(t138) else 'x'
        if kind != 'rd': v |= 1 << IORD
        if kind != 'wr': v |= 1 << IOWR
        if not card.toward_c128():                  # data at the Pico while U1 faces it
            td = t - T_245
            k = int(td // period)
            phase = td - k * period
            if at(k)[0] == 'wr' and phase >= period - high + T_MDS: data = at(k)[2]
            elif at(k - 1)[0] == 'wr' and phase < T_HW: data = at(k - 1)[2]
            else: data = (~at(k)[2]) & 0xFF if at(k)[0] == 'wr' else 0x3C   # anything but the value
            v |= data << D0
        return v

    trace = []
    t = 0.0
    while t < len(cyc) * period:
        card.tick(pins(t))
        if card.driving():
            assert card.toward_c128(), f'{t:.0f} ns: Pico drives D0-D7 while U1 drives toward the Pico'
        trace.append((t + T_245, card.toward_c128(), card.driving() == 0xFF, card.driven_value()))
        t += ns

    results = []
    for k, (kind, reg, _) in enumerate(cyc):
        rise, fall = k * period + period - high, (k + 1) * period
        res = {'kind': kind, 'reg': reg, 'first': None, 'release': None}
        if kind == 'rd':
            want = card.table[reg] & 0xFF if card.table[reg] & 0x100 else None
            for tb, toward, drv, val in trace:
                if rise <= tb < fall + RELEASE_LIMIT and toward and drv:
                    assert want is not None, f'register {reg} is not ours but was driven'
                    assert val == want, f'register {reg}: drove {val:02X}, table has {want:02X}'
                    if res['first'] is None: res['first'] = tb - rise
                if res['first'] is not None and res['release'] is None and tb > rise + res['first'] and not toward:
                    res['release'] = tb - fall
            if res['first'] is not None:
                held = [tb for tb, toward, drv, _ in trace if rise + res['first'] <= tb < fall + T_HW]
                assert all(toward and drv for tb, toward, drv, _ in trace if rise + res['first'] <= tb < fall + T_HW), \
                    f'register {reg}: data not held until {T_HW} ns after PHI2 fell'
                assert held
        results.append(res)
    # U1 may face the C128 only inside one of our read cycles (plus the release window).
    for tb, toward, _, _ in trace:
        if toward:
            k = int((tb - RELEASE_LIMIT) // period) if (tb % period) < RELEASE_LIMIT else int(tb // period)
            kind = at(k)[0]
            rise, fall = k * period + period - high, (k + 1) * period
            assert kind == 'rd' and rise <= tb <= fall + RELEASE_LIMIT, f'{tb:.0f} ns: U1 drives the bus outside our read cycles'
    return results[2:-2]


def main():
    progs, meta = programs(open(sys.argv[1]).read())
    assert sum(len(p) for p in progs.values()) <= 32, 'all three programs must fit one PIO block'
    table = [0x100 | (0x40 + i) for i in range(32)]  # +0..+7 repeat in the real table; distinct here
    table[0x1D] = 0x0FF                              # no DRIVE bit: must never be driven

    sysclk = {'RP2040 125 MHz': 125e6, 'RP2350 150 MHz': 150e6}
    systems = {'NTSC': (977.8, 489.0), 'PAL': (1015.0, 507.0)}
    for name, hz in sysclk.items():
        for sys_name, (period, high) in systems.items():
            for dma in (8, 24):
                card = Card(progs, meta, table, dma_latency=dma)
                seq = [('rd', 1, 0), ('x', 0, 0), ('rd', 0, 0), ('wr', 2, 0x0B), ('wr', 3, 0x1F),
                       ('rd', 4, 0), ('rd', 0x1D, 0), ('x', 0, 0), ('wr', 0, 0x41),
                       # INC $DE07: read, then two writes in the next two cycles.
                       ('rd', 7, 0), ('wr', 7, 0x47), ('wr', 7, 0x48), ('rd', 5, 0), ('rd', 6, 0)]
                res = simulate(card, hz, period, high, seq)
                budget = high - T_DSU
                firsts = [r['first'] for r in res if r['kind'] == 'rd' and r['reg'] != 0x1D]
                releases = [r['release'] for r in res if r['kind'] == 'rd' and r['reg'] != 0x1D]
                assert all(f is not None for f in firsts), f'a read was not answered: {res}'
                assert all(r is not None for r in releases), f'a read was not released: {res}'
                worst, slow = max(firsts), max(releases)
                print(f'{name}, {sys_name}, DMA {dma:2d}: data on the C128 bus {worst:3.0f} ns after PHI2 rises '
                      f'(needed by {budget:.0f}); released {slow:2.0f} ns after PHI2 falls (limit {RELEASE_LIMIT})')
                assert worst <= budget and slow <= RELEASE_LIMIT
                got = [card.notify.rx.popleft() & 31 for _ in range(len(card.notify.rx))]
                assert got == [r[1] for r in seq if r[0] == 'rd'], got
                got = [card.write.rx.popleft() & 0x1FFF for _ in range(len(card.write.rx))]
                want = [r[1] << 8 | r[2] for r in seq if r[0] == 'wr']
                assert got == want, ([hex(g) for g in got], [hex(w) for w in want])

    # A table entry that arrives after the read has ended is dropped; the next read is normal.
    card = Card(progs, meta, table, dma_latency=int(560e-9 * 125e6))
    res = simulate(card, 125e6, 977.8, 489.0, [('rd', 1, 0), ('x', 0, 0)])
    assert res[0]['first'] is None, 'a late entry was driven'
    card.dma_latency = 8
    res = simulate(card, 125e6, 977.8, 489.0, [('rd', 2, 0)])
    assert res[0]['first'] is not None
    print('PIO model: reads, writes, read-modify-write, foreign cycles, notifications and late fetches OK')

    # FAST mode, for information: the C128 is believed to stretch I/O cycles to
    # 1 MHz; if it did not, this is how an unstretched 2 MHz cycle would fare.
    for name, hz in sysclk.items():
        for dma in (8, 24):
            card = Card(progs, meta, table, dma_latency=dma)
            try:
                res = simulate(card, hz, 488.9, 244.0, [('rd', 1, 0), ('x', 0, 0), ('rd', 0, 0)])
                firsts = [r['first'] for r in res if r['kind'] == 'rd']
                f = None if None in firsts else max(firsts)
            except AssertionError:
                f = None
            budget = 244 - 50
            verdict = 'fits' if f is not None and f <= budget else 'too slow'
            shown = 'not answered' if f is None else f'{f:.0f} ns'
            print(f'  (info) unstretched 2 MHz, {name}, DMA {dma:2d}: {shown}, needed by {budget} ns: {verdict}')


if __name__ == '__main__':
    main()
