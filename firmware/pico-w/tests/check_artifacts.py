#!/usr/bin/env python3
"""Check linked SRAM placement, UF2 containers and PICOTRON/232/W pin provenance."""
import csv
from pathlib import Path
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
repo = root.parents[1]
build, nm = Path(sys.argv[1]), sys.argv[2]
serial_only = sys.argv[3:] == ['pico']
prefix = 'picotron232_pico' if serial_only else 'picotron232w'
for variant in ('bench', 'cpc'):
    stem = build / f'{prefix}_{variant}'
    symbols = subprocess.check_output([nm, '-n', str(stem.with_suffix('.elf'))], text=True)
    addresses = {name: int(addr, 16) for addr, name in re.findall(r'^([0-9a-f]+) \w (\S+)$', symbols, re.M)}
    for name in ('worker', 'safety_tick', 'protocol_write', 'protocol_read', 'protocol_receive', 'uart_init', 'uart_deinit', 'pn_store_program'):
        assert 0x20000000 <= addresses[name] < 0x20040000, (name, hex(addresses[name]))
    if serial_only:
        forbidden = ('cyw43_', 'w43439', 'lwip_', 'tcp_serial_', 'tcp_new', 'udp_new', 'pn_net_')
        assert not any(name.startswith(forbidden) for name in addresses), 'network code in RS232 image'
        flash_limit = addresses['__exidx_end']
    else:
        flash_limit = addresses['w43439A0_7_95_49_00_combined']
        assert 0x10000000 <= flash_limit < 0x10200000
    assert addresses['__bss_end__'] < addresses['__HeapLimit']
    assert addresses['__flash_binary_end'] <= 0x101fe000, 'settings journal overlaps firmware'
    # copy_to_ram places only SDK reset/vector trampolines before the radio
    # blob in XIP. No application function may follow them in flash; core 1
    # runs with interrupts disabled and never reads the radio blob.
    flash_code = [(name,addr) for addr,kind,name in re.findall(r'^([0-9a-f]+) ([tT]) (\S+)$', symbols, re.M)
                  if flash_limit <= int(addr,16) < 0x10200000 and name not in ('__exidx_start','__exidx_end')]
    assert not flash_code, flash_code
    data = stem.with_suffix('.uf2').read_bytes()
    assert len(data) % 512 == 0
    count = len(data) // 512
    seen, destinations = set(), set()
    for offset in range(0, len(data), 512):
        block = data[offset:offset+512]
        magic1, magic2, flags, address, size, number, total, family = struct.unpack_from('<8I', block)
        assert (magic1, magic2) == (0x0a324655, 0x9e5d5157)
        assert struct.unpack_from('<I', block, 508)[0] == 0x0ab16f30
        assert flags & 0x2000 and family == 0xe48bff56
        assert total == count and number not in seen and number < count
        assert size == 256 and address % 256 == 0
        assert 0x10000000 <= address < 0x101fe000 and address not in destinations
        seen.add(number); destinations.add(address)
    print(f'{stem.name}: RP2040 UF2 PASS ({count} blocks); bus/protocol/safety code in SRAM; '
          f'SRAM end={addresses["__bss_end__"]:#x}')

pins = {k: int(v) for k, v in re.findall(r'(PIN_\w+)\s*=\s*(\d+)', (root/'src/pins.h').read_text())}
physical = {}
with (repo/'docs/hardware/pico-pinmap.csv').open() as f:
    for row in csv.DictReader(f):
        if row['GPIO']: physical[int(row['GPIO'])] = row['Pico physical pin']
netlist = ET.parse(repo/'docs/hardware/review/netlist.xml').getroot()
nets = {node.attrib['pin']: net.attrib['name'].lstrip('/')
        for net in netlist.find('nets') for node in net.findall('node') if node.attrib['ref'] == 'A1'}
expected = dict(TX='PICO_TX', RX='PICO_RX', DIR='BUS_DIR', DISABLE='BUS_DISABLE',
                A0='A0_3V3', A5='A5_3V3', A10='A10_3V3', M1='M1_3V3_n',
                IORQ='IORQ_3V3_n', RD='RD_3V3_n', WR='WR_3V3_n', RESET='RESET_3V3_n',
                CLK='CLK_3V3', READY='READY_3V3', WAIT='WAIT_EN_n')
for name, net in expected.items():
    assert nets[physical[pins['PIN_'+name]]] == net, name
for bit in range(8): assert nets[physical[pins['PIN_DATA']+bit]] == f'PD{bit}'
assert pins['PIN_WL_REG_ON'] == 23
print('PICOTRON/232/W GPIO constants match documented physical pins and exported schematic netlist')
