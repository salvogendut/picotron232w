#!/usr/bin/env python3
"""Exercise assembled RP2040 opcodes, not a Python reimplementation of the decoder.

Models only the instructions this program uses, input synchronization, the two
SMs sharing output latches, four-word FIFOs and relative IRQs. This is a logic
model, not a substitute for measured electrical/Z80 timing.
"""
import argparse
from collections import deque
from pathlib import Path
import re

MASK32 = (1 << 32) - 1


def ror(value, count):
    return ((value >> count) | (value << (32-count))) & MASK32


class SM:
    def __init__(self, number, code, expected):
        self.number, self.code, self.y = number, code, expected
        self.pc = self.x = self.isr = self.osr = self.delay = 0
        self.rx, self.tx = deque(), deque()
        self.irq_wait = None

    def step(self, pins, irqs):
        if self.delay:
            self.delay -= 1
            return {}
        word = self.code[self.pc]
        op, arg = word >> 13, word & 255
        writes = {22: (word >> 11) & 1} if word & 0x1000 else {}
        next_pc = (self.pc + 1) % len(self.code)
        stalled = False
        def src(n):
            return {0: ror(pins, 13), 1: self.x, 2: self.y, 3: 0,
                    6: self.isr, 7: self.osr}[n]
        def dest(n, value):
            nonlocal next_pc
            if n == 0: writes[11] = value & 1
            elif n == 1: self.x = value
            elif n == 2: self.y = value
            elif n == 5: next_pc = value & 31
            elif n == 6: self.isr = value
            elif n == 7: self.osr = value
            else: raise AssertionError(f"unmodeled destination {n}")
        if op == 0:
            cond = arg >> 5
            jump = {0: True, 1: self.x == 0, 5: self.x != self.y}[cond]
            if jump: next_pc = arg & 31
        elif op == 1:
            assert (arg >> 5) & 3 == 0  # WAIT GPIO (absolute)
            stalled = ((pins >> (arg & 31)) & 1) != (arg >> 7)
        elif op == 2:
            n = arg & 31 or 32
            self.isr = ((self.isr << n) | (src(arg >> 5) & ((1 << n)-1))) & MASK32
        elif op == 3:
            n = arg & 31 or 32
            dest(arg >> 5, self.osr & ((1 << n)-1))
            self.osr >>= n
        elif op == 4:
            assert not arg & 0x60  # no blocking or conditional FIFO instructions
            if arg & 128: self.osr = self.tx.popleft() if self.tx else self.x
            else:
                assert len(self.rx) < 4, "RX overflow would silently drop a snapshot"
                self.rx.append(self.isr)
                self.isr = 0
        elif op == 5:
            assert not arg & 0x18
            dest(arg >> 5, src(arg & 7))
        elif op == 6:
            index = (arg & 7)
            if arg & 16: index = (index & 4) | ((index + self.number) & 3)
            assert not arg & 64
            if arg & 32:
                if self.irq_wait is None:
                    irqs.add(index); self.irq_wait = index
                if index in irqs: stalled = True
                else: self.irq_wait = None
            else: irqs.add(index)
        elif op == 7: dest(arg >> 5, arg & 31)
        else: raise AssertionError(op)
        if not stalled:
            self.pc = next_pc
            self.delay = (word >> 8) & 7
        return writes


class Machine:
    def __init__(self, code, capture, release):
        self.sms = [SM(0, code, 0x64), SM(1, code, 0x54)]
        self.capture, self.release = capture, release
        self.outputs = {11: 1, 22: 1}
        self.external = (1 << 16) | (1 << 19)
        self.sync = deque([self.external] * 2)
        self.irqs = set()
        self.ticks = 0
        self.trace = []

    def step(self, n=1):
        for _ in range(n):
            pins = self.external
            for pin, value in self.outputs.items():
                pins = (pins & ~(1 << pin)) | (value << pin)
            self.sync.append(pins)
            synchronized = self.sync.popleft()
            for sm in self.sms:
                self.outputs.update(sm.step(synchronized, self.irqs))
            self.trace.append((self.outputs[11], self.outputs[22]))
            self.ticks += 1

    def until(self, predicate, limit=200):
        for _ in range(limit):
            if predicate(): return
            self.step()
        raise AssertionError(("deadline", [sm.pc for sm in self.sms], self.outputs, self.irqs))

    def select(self, sm, a0=0, byte=0):
        self.external = ((0x64 if sm == 0 else 0x54) << 13) | (a0 << 12) | (byte << 2)

    def acknowledge_finish(self, sm):
        assert sm in self.irqs
        self.sms[sm].rx.clear(); self.sms[sm].tx.clear()
        self.irqs.discard(sm + 4); self.irqs.remove(sm)


def run(code, capture, release):
    assert len(code) <= 32
    longest_assert = longest_release = 0
    for sm in range(2):
        for phase in range(20):
            m = Machine(code, capture, release); m.step(10 + phase)
            start = m.ticks; m.select(sm)
            m.until(lambda: m.outputs[22] == 0)
            longest_assert = max(longest_assert, m.ticks - start)
    for field in range(128):
        m = Machine(code, capture, release); m.step(15)
        m.external = field << 13
        m.step(100)
        assert (m.outputs[22] == 0) == (field in (0x64, 0x54)), hex(field)
        assert m.outputs[11] == 1  # no CPU acknowledgement => never drive bus
    # All 256 write bytes and both registers; alternate read/write on shared pins.
    m = Machine(code, capture, release); m.step(15)
    for byte in range(256):
        for sm in range(2):
            for a0 in range(2):
                start = m.ticks; m.select(sm, a0, byte)
                m.until(lambda: m.outputs[22] == 0)
                longest_assert = max(longest_assert, m.ticks - start)
                s = m.sms[sm]; other = m.sms[1-sm]
                m.until(lambda: len(s.rx) == 1)
                snapshot = ror(s.rx.popleft(), 19)  # undo ROR13
                assert (snapshot >> 12) & 1 == a0
                assert not other.rx and m.outputs[11] == 1
                m.step(25)  # CPU latency / USB/IRQ-independent WAIT
                s.tx.append(capture << 1)
                m.until(lambda: len(s.rx) == 1)
                snapshot = ror(s.rx.popleft(), 19)
                assert (snapshot >> 2) & 255 == byte
                assert m.outputs == {11: 0, 22: 0}
                s.tx.append(release << 1)
                m.until(lambda: sm + 4 in m.irqs)
                assert m.outputs == {11: 0, 22: 1}
                # Host strobe stays active while a different device holds READY.
                m.step(200)
                assert m.outputs == {11: 0, 22: 1} and not s.rx
                start = m.ticks; m.external |= 1 << 16
                m.until(lambda: sm in m.irqs)
                longest_release = max(longest_release, m.ticks - start)
                assert m.outputs == {11: 1, 22: 1}
                m.acknowledge_finish(sm); m.step(35)
    # IRQ wait must block rearm, and stale responses must not leak into next cycle.
    for sm in range(2):
        m = Machine(code, capture, release); m.step(15); m.select(sm)
        m.until(lambda: bool(m.sms[sm].rx)); m.external |= 1 << 16
        m.until(lambda: sm in m.irqs)
        m.sms[sm].tx.append(capture << 1)
        m.select(sm); m.step(50)
        assert m.outputs == {11: 1, 22: 1}
        m.acknowledge_finish(sm); m.step(40)
        assert m.outputs == {11: 1, 22: 1}  # waits for IORQ high, no retrigger
        m.external |= 1 << 16; m.step(20); m.select(sm)
        m.until(lambda: m.outputs[22] == 0)
        m.step(30); assert m.outputs[11] == 1
    # Abort at every point: including during OUT's delay and before/after release.
    worst_abort = 0
    for sm in range(2):
        for abort_tick in range(110):
            for bit in (16, 19, 17 if sm == 0 else 18):
                m = Machine(code, capture, release); m.step(15); m.select(sm, 1, 0xA5)
                s = m.sms[sm]; responses = 0
                for t in range(abort_tick):
                    m.step()
                    if s.rx:
                        s.rx.popleft()
                        s.tx.append((capture if responses == 0 else release) << 1)
                        responses += 1
                m.external ^= 1 << bit
                m.step(45)
                assert m.outputs == {11: 1, 22: 1}, (sm, abort_tick, bit)
                # Bounded eventual release includes synchronized old snapshots.
                tail = m.trace[-45:]
                last_unsafe = max((i for i, v in enumerate(tail) if v != (1, 1)), default=-1)
                worst_abort = max(worst_abort, last_unsafe + 1)
    print(f"PIO: PASS; {len(code)} instructions, exhaustive decode, 1024 transactions, 660 abort cases")
    print(f"Model bounds incl. 2-cycle sync: assert={longest_assert}, normal release={longest_release}, "
          f"abort settlement={worst_abort} clocks (8 ns/clock at 125 MHz); excludes external propagation")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('header', type=Path, help='pioasm-generated cpc_bus.pio.h')
    args = parser.parse_args()
    text = args.header.read_text()
    array = text.split('cpc_bus_program_instructions[] = {', 1)[1].split('};', 1)[0]
    code = [int(x, 16) for x in re.findall(r'^\s*(0x[0-9a-fA-F]+),', array, re.M)]
    capture = int(re.search(r'#define cpc_bus_offset_capture (\d+)', text)[1])
    release = int(re.search(r'#define cpc_bus_offset_release (\d+)', text)[1])
    run(code, capture, release)
    array = text.split('cpc_clock_program_instructions[] = {', 1)[1].split('};', 1)[0]
    clock_code = [int(x, 16) for x in re.findall(r'^\s*(0x[0-9a-fA-F]+),', array, re.M)]
    assert len(code) + len(clock_code) <= 32
    # Clock IRQ is sticky: CPU polls exactly once per four clock periods and
    # still observes edges, even though direct level sampling would alias.
    for phase in range(32):
        clock = SM(2, clock_code, 0); irqs = set()
        for tick in range(1024):
            clock.step((((tick + phase) // 16) & 1) << 20, irqs)
            if tick and tick % 128 == 0:
                assert 6 in irqs; irqs.clear()
        for _ in range(32): clock.step(0, irqs)
        irqs.clear()
        for _ in range(128): clock.step(0, irqs)
        assert not irqs
    print('Clock monitor: PASS (32 phases, CPU aliasing, stopped clock); PIO0 total=32 instructions')
