#!/usr/bin/env python3
"""Run the assembled msx_bus.pio opcodes (from the pioasm header) against
simulated Z80 I/O cycles and the two-channel DMA table lookup.

This executes the real instruction words with a small PIO interpreter (one
instruction per system clock, 2-cycle input synchronisers, side-set applied at
instruction start, blocking FIFOs). It checks logic and cycle counts; it is not
a substitute for measuring the real card on an MSX.

Usage: test_pio.py build/msx_bus.pio.h
"""
import re
import sys
from collections import deque

MASK = 0xFFFFFFFF
D0, A0, IORD, IOWR, BUS_DIR = 4, 12, 20, 21, 26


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
            raise AssertionError(f'opcode {op} not used by msx_bus.pio')
        if not stall:
            self.pc = nxt
            self.delay = delay


class Card:
    """Three state machines, the GPIO synchronisers and the DMA lookup."""

    def __init__(self, progs, meta, table, dma_latency=8):
        self.read = SM(progs['msx_read'], meta['msx_read'], side_count=1, side_opt=True, side_base=BUS_DIR,
                       in_base=A0, out_base=D0, out_count=8, jmp_pin=IORD)
        self.notify = SM(progs['msx_rnotify'], meta['msx_rnotify'], in_base=A0, fifo_depth=8)
        self.write = SM(progs['msx_write'], meta['msx_write'], in_base=D0, fifo_depth=8)
        base = 0x20010000                           # 1 KB aligned, like port_table
        self.read.x = base >> 10                    # set by bus_init()
        self.base, self.table = base, table
        self.out = {'val': 1 << BUS_DIR, 'dir': 1 << BUS_DIR}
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
            assert (addr - self.base) % 4 == 0 and 0 <= addr - self.base < 1024, hex(addr)
            self.dma.append((self.cycle + self.dma_latency, self.table[(addr - self.base) // 4]))
        while self.dma and self.dma[0][0] <= self.cycle:
            self.read.tx.append(self.dma.popleft()[1])
        self.cycle += 1

    def driving(self):
        return (self.out['dir'] >> D0) & 0xFF

    def bus_dir_low(self):
        return not (self.out['val'] >> BUS_DIR) & 1


def idle_inputs():
    return (1 << IORD) | (1 << IOWR)


def io_read(card, port, low_cycles, check):
    """Hold IORD low for low_cycles system clocks. Returns the first cycle
    (counted from IORD falling at the Pico pin) at which the data is driven."""
    first = None
    for i in range(low_cycles):
        card.tick((port << A0) | (1 << IOWR))
        check(card)
        if first is None and card.driving() == 0xFF and card.bus_dir_low():
            first = i + 1
            value = (card.out['val'] >> D0) & 0xFF
            expected = card.table[port] & 0xFF
            assert value == expected, f'port {port:02X}: drove {value:02X}, table has {expected:02X}'
    released = None
    for i in range(40):
        card.tick(idle_inputs())
        check(card)
        if released is None and not card.driving() and not card.bus_dir_low():
            released = i + 1
    return first, released


def io_write(card, port, value, low_cycles, check):
    for _ in range(low_cycles):
        card.tick((port << A0) | (value << D0) | (1 << IORD))
        check(card)
    for _ in range(20):
        card.tick(idle_inputs())
        check(card)


def main():
    progs, meta = programs(open(sys.argv[1]).read())
    assert sum(len(p) for p in progs.values()) <= 32, 'all three programs must fit one PIO block'
    table = [0] * 256
    table[0x06] = 0x100 | 0x5A                      # ESP data, drive
    table[0x07] = 0x100 | 0x09                      # ESP status
    table[0x85] = 0x100 | 0x60                      # 16550 LSR
    table[0x98] = 0x0FF                             # VDP: not ours, must never be driven

    def check(card):
        # The Pico may drive D0-D7 only while U1 points toward the MSX.
        if card.driving():
            assert card.bus_dir_low(), f'cycle {card.cycle}: Pico drives D0-D7 while U1 drives toward the Pico'

    sysclk = {'RP2040 125 MHz': 125e6, 'RP2350 150 MHz': 150e6}
    for name, hz in sysclk.items():
        ns = 1e9 / hz
        for dma in (8, 24):
            card = Card(progs, meta, table, dma_latency=dma)
            for _ in range(10): card.tick(idle_inputs())
            first, released = io_read(card, 0x06, int(698 / ns), check)        # 3.58 MHz Z80: ~2.5 T low
            assert first is not None, 'port 06h was not answered'
            assert released is not None and released <= 8, f'released after {released} cycles'
            budget_358 = 698 - 25 - 5 - 50      # OR gate + buffer in, U1 out, Z80 data set-up
            budget_716 = 349 - 25 - 5 - 30
            t = first * ns
            print(f'{name}, DMA {dma:2d} cycles: data on the bus {t:5.0f} ns after IORD falls '
                  f'(budget {budget_358} ns at 3.58 MHz, {budget_716} ns at 7.16 MHz); released {released * ns:.0f} ns after it rises')
            assert t < budget_358
            if dma == 8: assert t < budget_716, 'too slow for a 7 MHz Z80'
            # Status and UART ports answer too, the VDP is left alone.
            for port in (0x07, 0x85):
                f, _ = io_read(card, port, int(698 / ns), check)
                assert f is not None, f'port {port:02X} not answered'
            f, _ = io_read(card, 0x98, int(698 / ns), check)
            assert f is None and not card.driving(), 'drove a port that is not ours'
            # Every read is reported once, after it ended, in order.
            got = [card.notify.rx.popleft() & 0xFF for _ in range(len(card.notify.rx))]
            assert got == [0x06, 0x07, 0x85, 0x98], got

    # A table entry that arrives after the read has ended is not driven late.
    card = Card(progs, meta, table, dma_latency=200)
    for _ in range(10): card.tick(idle_inputs())
    first, _ = io_read(card, 0x06, 40, check)
    for _ in range(300):
        card.tick(idle_inputs()); check(card)
        assert not card.driving(), 'drove the bus after the read ended'
    assert first is None
    # The next read is still answered normally.
    card.dma_latency = 8
    first, _ = io_read(card, 0x07, 87, check)
    assert first is not None

    # Writes: address and data captured once per cycle.
    card = Card(progs, meta, table)
    for _ in range(10): card.tick(idle_inputs())
    io_write(card, 0x07, 0x41, 80, check)
    io_write(card, 0x80, 0xC3, 80, check)
    got = [card.write.rx.popleft() & 0xFFFF for _ in range(len(card.write.rx))]
    assert got == [0x0741, 0x80C3], [hex(g) for g in got]
    assert not card.notify.rx and not card.driving()
    print('PIO model: reads, late fetches, foreign ports, notifications and writes OK')


if __name__ == '__main__':
    main()
