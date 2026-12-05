#!/usr/bin/env python3
"""Compare Z80 receive/render costs with 0.1.1; not a hardware throughput test."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import test_client as client


def measure(lib, name, binary, symbols, chunk, gap):
    client.symbols = symbols
    machine = client.Machine(lib)
    machine.put(0x7000, binary[128:])
    if gap is not None:
        machine.put('pn_gap_count', bytes([gap]))
    machine.run('alloff')
    machine.run('toscreen', a=12)
    pattern = (b' .+* ASCII animation / Z80 receive and draw benchmark ' * 80)[:4096]
    received = 0

    def reply(frame):
        nonlocal received
        assert frame.opcode == 0x35
        size = int.from_bytes(frame.payload, 'little')
        block = pattern[received:received + size]
        received += len(block)
        return client.ref.Frame(0x80, frame.seq, frame.channel, b'\0' + block).encode()

    machine.handler = reply
    transport_cycles = render_cycles = 0
    while received < len(pattern):
        start = lib.clock_cycles()
        a, carry, length, address = machine.request(chunk.to_bytes(2, 'little'), 0x35)
        assert not carry and a == 0 and length > 0
        transport_cycles += lib.clock_cycles() - start
        block = machine.get(address, length)
        start = lib.clock_cycles()
        for value in block:
            machine.run('tel_byte', a=value)
        render_cycles += lib.clock_cycles() - start
    return {
        'version_profile': name,
        'binary_sha256': hashlib.sha256(binary).hexdigest(),
        'bytes': received,
        'pull_bytes': chunk,
        'transport_tstates': transport_cycles,
        'telnet_render_tstates': render_cycles,
        'total_tstates': transport_cycles + render_cycles,
    }


def parse_symbols(text):
    return {row.split()[0].lower(): int(row.split()[1][1:], 16)
            for row in text.splitlines()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('emulator', type=Path)
    args = parser.parse_args()
    root = client.ROOT
    baseline = root / 'tests/baseline'
    old_binary = (baseline / 'terminal.bin').read_bytes()
    old_symbols = parse_symbols((baseline / 'symbols.txt').read_text())
    new_binary = (root / 'dist/PICO4EWN.BIN').read_bytes()
    new_symbols = client.symbols
    with tempfile.TemporaryDirectory(prefix='pico4-bench-') as td:
        shared = Path(td) / 'cpu.so'
        subprocess.run([
            'cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC',
            '-I' + str(args.emulator / 'src'), str(root / 'tests/cpu.c'),
            str(args.emulator / 'src/z80.c'), '-o', str(shared)], check=True)
        lib = ctypes.CDLL(str(shared))
        rows = [
            measure(lib, '0.1.1', old_binary, old_symbols, 64, None),
            measure(lib, '1.0.0 Safe', new_binary, new_symbols, 256, 64),
            measure(lib, '1.0.0 Fast', new_binary, new_symbols, 256, 16),
        ]
    for row in rows:
        row['transport_speedup'] = round(rows[0]['transport_tstates'] / row['transport_tstates'], 3)
        row['receive_and_draw_speedup'] = round(rows[0]['total_tstates'] / row['total_tstates'], 3)
    assert rows[1]['transport_tstates'] < rows[0]['transport_tstates']
    assert rows[2]['transport_tstates'] < rows[1]['transport_tstates']
    report = {
        'scope': 'Executed Z80 instructions for 4096 ASCII bytes, pull requests, CRC, Telnet and drawing; excludes CPC firmware call bodies, interrupts, contention, PIO WAIT and network delay. Relative software costs only, not hardware throughput or video frame rate.',
        'baseline_commit': json.loads((baseline/'provenance.json').read_text())['commit'],
        'measurements': rows,
    }
    (root / 'review/performance.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
