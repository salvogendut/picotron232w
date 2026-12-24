#!/usr/bin/env python3
"""Generate the PICOTRON/232/W MSX cartridge schematic, footprint library and placement.

Design study for an MSX version of PICOTRON/232/W: a Pico W on an MSX cartridge that
emulates the SM-X/OCM Wi-Fi interface (I/O 06h/07h, KdL's F2 device) for Oduvaldo Pavan
Junior's ESP UNAPI BIOS/driver, plus a 16550-compatible UART on the DB9.

Writes hardware/msx (KiCad project) and docs/msx/review. Never touches hardware/board.
Run with the host python3; KiCad libraries are read from the Flatpak runtime.
"""
import copy, json, re, shutil, uuid
from pathlib import Path
import schematic_helpers as d
from sexpr import A, parse, dump, nodes, node

ROOT = d.ROOT
HW = ROOT / 'hardware/msx'
DOC = ROOT / 'docs/msx'
NAME = 'PICOTRON-232-W-MSX'
TITLE = 'PICOTRON/232/W MSX by salvogendut 2026'
REV, DATE = '0.1', '2026-12-23'
SRC_FP = ROOT / 'hardware/board/lib/PICOTRON.pretty'
STD_FP = d.FP
(HW / 'lib/PICOTRON.pretty').mkdir(parents=True, exist_ok=True)
(DOC / 'review').mkdir(parents=True, exist_ok=True)

def uid(s): return str(uuid.uuid5(uuid.NAMESPACE_URL, 'picotron232w/msx/' + s))
d.HW, d.NAME, d.uid, d.ROOTID = HW, NAME, uid, uid('sheet')
d.symbols, d.components, d.extras = {}, [], []
ROOTID = d.ROOTID
components = d.components
positions = {}
POWER_NETS = ('SLOT_5V', 'SLOT_FEED', 'PICO_VSYS', '+3V3_IO')

# Board frame: the edge-connector centre (between contacts 25/26) sits at OX,OY.
# Contact n is at x = OX + 30.48 - 2.54*floor((n-1)/2); odd contacts on B.Cu.
OX, OY = 100.0, 150.0
LIFT = 5.08   # extra routing channel between the buffer row and everything above it
T = 76.2 + LIFT  # board body top edge, above the contact centre line
def at(x, y, a=0):
    if y <= -30.0: y -= LIFT
    return (round(OX + x, 4), round(OY + y, 4), a)

def custom(name, names, outputs=(), powers=(), bidir=(), passive=(), width=15.24):
    pins = []
    for n, label in names.items():
        typ = ('power_in' if n in powers else 'bidirectional' if n in bidir else
               'output' if n in outputs else 'passive' if n in passive else 'input')
        pins.append((str(n), label, typ, 'L' if n <= len(names) / 2 else 'R'))
    return d.custom(name, pins, width)

def add(ref, key, value, foot, x, y, nets, pcb):
    x, y = round(round(x / 1.27) * 1.27, 4), round(round(y / 1.27) * 1.27, 4)
    d.add(ref, key, value, 'PICOTRON:' + foot if foot else '', x, y, nets)
    if foot: positions[ref] = pcb
    return ref

def note(*args): d.note(*args)

R = d.std('Device', 'R'); C = d.std('Device', 'C'); CP = d.std('Device', 'C_Polarized')
D = d.std('Device', 'D_Schottky'); LED = d.std('Device', 'LED')
FLAG = d.std('power', 'PWR_FLAG'); SW = d.std('Switch', 'SW_Push')
NPN = d.std('Transistor_BJT', '2N3904')
RF = 'R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal'
CF = 'C_Disc_D5.0mm_W2.5mm_P5.00mm'
def res(n, value, a, b, s, pcb): add('R' + str(n), R, value, RF, *s, {1: a, 2: b}, pcb)
def cap(n, value, a, b, s, pcb, polar=False, foot=None):
    add('C' + str(n), CP if polar else C, value, foot or CF, *s, {1: a, 2: b}, pcb)
def header(ref, labels, nets, s, pcb, foot=None):
    key = d.custom(ref + '_Header', [(str(i), v, 'passive', 'R') for i, v in enumerate(labels, 1)], 7.62)
    add(ref, key, ' / '.join(labels), foot or f'PinHeader_1x{len(labels):02d}_P2.54mm_Vertical', *s, nets, pcb)

# --- J1: MSX cartridge edge (50 contacts, 2.54 mm) --------------------------------
MSX = {1: '~{CS1}', 2: '~{CS2}', 3: '~{CS12}', 4: '~{SLTSL}', 5: 'RSV', 6: '~{RFSH}', 7: '~{WAIT}',
       8: '~{INT}', 9: '~{M1}', 10: '~{BUSDIR}', 11: '~{IORQ}', 12: '~{MERQ}', 13: '~{WR}', 14: '~{RD}',
       15: '~{RESET}', 16: 'RSV', 17: 'A9', 18: 'A15', 19: 'A11', 20: 'A10', 21: 'A7', 22: 'A6',
       23: 'A12', 24: 'A8', 25: 'A14', 26: 'A13', 27: 'A1', 28: 'A0', 29: 'A3', 30: 'A2', 31: 'A5',
       32: 'A4', 33: 'D1', 34: 'D0', 35: 'D3', 36: 'D2', 37: 'D5', 38: 'D4', 39: 'D7', 40: 'D6',
       41: 'GND', 42: 'CLOCK', 43: 'GND', 44: 'SW1', 45: '+5V', 46: 'SW2', 47: '+5V', 48: '+12V',
       49: 'SOUNDIN', 50: '-12V'}
edge_nets = {4: 'SLTSL_n', 7: 'WAIT_n', 10: 'BUSDIR_n', 11: 'IORQ_n', 13: 'WR_n', 14: 'RD_n',
             15: 'MSX_RESET_n', 41: 'GND', 42: 'CLOCK', 43: 'GND', 45: 'SLOT_5V', 47: 'SLOT_5V'}
for n, name in MSX.items():
    if re.fullmatch(r'[AD]\d+', name): edge_nets[n] = name
d.custom('MSX_Edge_50', [(str(n), MSX[n], 'passive', 'R') for n in range(1, 51)], 10.16)
add('J1', 'MSX_Edge_50', 'MSX CARTRIDGE EDGE', 'MSX_Cartridge_Edge_50', 38.1, 132.08, edge_nets, at(0, 0))

# --- A1: Pico W. GP4..11 data, GP12..19 address, GP20/21 strobes -------------------
pico_names = {1: 'GP0 / UART TX', 2: 'GP1 / UART RX', 3: 'GND', 4: 'GP2 / UART CTS', 5: 'GP3 / UART RTS',
 6: 'GP4 / D0', 7: 'GP5 / D1', 8: 'GND', 9: 'GP6 / D2', 10: 'GP7 / D3', 11: 'GP8 / D4', 12: 'GP9 / D5',
 13: 'GND', 14: 'GP10 / D6', 15: 'GP11 / D7', 16: 'GP12 / A0', 17: 'GP13 / A1', 18: 'GND',
 19: 'GP14 / A2', 20: 'GP15 / A3', 21: 'GP16 / A4', 22: 'GP17 / A5', 23: 'GND', 24: 'GP18 / A6',
 25: 'GP19 / A7', 26: 'GP20 / IORD_n', 27: 'GP21 / IOWR_n', 28: 'GND', 29: 'GP22 / RESET_n', 30: 'RUN',
 31: 'GP26 / BUS_DIR', 32: 'GP27 / WAIT_EN', 33: 'AGND', 34: 'GP28 / WIFI_LED', 35: 'ADC_VREF',
 36: '3V3 OUT', 37: '3V3_EN', 38: 'GND', 39: 'VSYS', 40: 'VBUS / USB ONLY'}
custom('Pico_W_RP2040', pico_names, outputs=(36,), powers=(3, 8, 13, 18, 23, 28, 33, 38, 39, 40),
       bidir=tuple(n for n in range(1, 41) if n not in (3, 8, 13, 18, 23, 28, 33, 35, 36, 37, 38, 39, 40)),
       width=22.86)
for sub in nodes(d.symbols['Pico_W_RP2040'], 'symbol'):
    for pin in nodes(sub, 'pin'):
        if node(pin, 'number')[1] == '36': pin[1] = A('power_out')
pico_nets = {**{n: 'GND' for n in (3, 8, 13, 18, 23, 28, 33, 38)}, 1: 'PICO_TX', 2: 'PICO_RX',
             4: 'PICO_CTS', 5: 'PICO_RTS',
             **{n: 'PD' + str(i) for i, n in enumerate((6, 7, 9, 10, 11, 12, 14, 15))},
             **{n: 'PA' + str(i) for i, n in enumerate((16, 17, 19, 20, 21, 22, 24, 25))},
             26: 'IORD_3V3_n', 27: 'IOWR_3V3_n', 29: 'RESET_3V3_n', 30: 'PICO_RUN',
             31: 'BUS_DIR', 32: 'WAIT_EN', 34: 'WIFI_LED', 36: '+3V3_IO', 39: 'PICO_VSYS'}
PICO = (-4.645, -55.3)   # pad 1; rotated 90 deg: USB to the left, antenna at the right edge
add('A1', 'Pico_W_RP2040', 'Raspberry Pi Pico W / WH', 'Pico_W_Socketed', 279.4, 81.28, pico_nets, at(*PICO, 90))

# --- Buffers ---------------------------------------------------------------------
custom('SN74LVC245AN', {1: 'DIR / A to B', **{i + 2: 'A' + str(i) for i in range(8)}, 10: 'GND',
       **{18 - i: 'B' + str(i) for i in range(8)}, 19: 'OE_n', 20: 'VCC'},
       powers=(10, 20), bidir=tuple(range(2, 10)) + tuple(range(11, 19)))
# U1 data: A = MSX D0..D7, B = Pico. DIR high = MSX->Pico (R1 default); LOW drives the MSX bus.
add('U1', 'SN74LVC245AN', 'SN74LVC245AN', 'DIP-20_W7.62mm', 160.02, 63.5,
    {1: 'BUS_DIR', 10: 'GND', 19: 'GND', 20: '+3V3_IO', **{i + 2: 'D' + str(i) for i in range(8)},
     **{18 - i: 'PD' + str(i) for i in range(8)}}, at(-43.18, -21.59, 90))
# U2 address: fixed MSX->Pico, always enabled.
add('U2', 'SN74LVC245AN', 'SN74LVC245AN', 'DIP-20_W7.62mm', 160.02, 127.0,
    {1: '+3V3_IO', 10: 'GND', 19: 'GND', 20: '+3V3_IO', **{i + 2: 'A' + str(i) for i in range(8)},
     **{18 - i: 'PA' + str(i) for i in range(8)}}, at(-12.7, -21.59, 90))
pairs = [(2, 18), (4, 16), (6, 14), (8, 12), (11, 9), (13, 7), (15, 5), (17, 3)]
bufnames = {1: '1OE_n', 19: '2OE_n', 10: 'GND', 20: 'VCC'}
for i, (a, y) in enumerate(pairs): bufnames[a] = 'A' + str(i); bufnames[y] = 'Y' + str(i)
custom('SN74LVC244AN', dict(sorted(bufnames.items())), outputs=tuple(y for a, y in pairs), powers=(10, 20))
# U3 bank 1: strobes and reset to 3.3 V. Bank 2: inputs hard GND -> 2Y1 sinks /BUSDIR or floats.
u3 = {1: 'GND', 19: 'BUS_DIR', 10: 'GND', 20: '+3V3_IO'}
for (a, y), (ni, no) in zip(pairs, [('IORD_n', 'IORD_3V3_n'), ('IOWR_n', 'IOWR_3V3_n'),
                                     ('MSX_RESET_n', 'RESET_3V3_n'), ('GND', None)]):
    u3[a] = ni
    if no: u3[y] = no
u3.update({11: 'GND', 13: 'GND', 15: 'GND', 17: 'GND', 9: 'BUSDIR_n'})
add('U3', 'SN74LVC244AN', 'SN74LVC244AN', 'DIP-20_W7.62mm', 160.02, 190.5, u3, at(17.78, -21.59, 90))
# U4: Pico2-MSX style strobe combining at 5 V: IORD = IORQ|RD, IOWR = IORQ|WR.
custom('74HCT32', {1: '1A', 2: '1B', 3: '1Y', 4: '2A', 5: '2B', 6: '2Y', 7: 'GND',
                   8: '3Y', 9: '3A', 10: '3B', 11: '4Y', 12: '4A', 13: '4B', 14: 'VCC'},
       outputs=(3, 6, 8, 11), powers=(7, 14))
add('U4', '74HCT32', '74HCT32N', 'DIP-14_W7.62mm', 160.02, 248.92,
    {1: 'IORQ_n', 2: 'RD_n', 3: 'IORD_n', 4: 'IORQ_n', 5: 'WR_n', 6: 'IOWR_n', 7: 'GND',
     9: 'GND', 10: 'GND', 12: 'GND', 13: 'GND', 14: 'SLOT_5V'}, at(5.08, -36.83, 90))

# --- Open-collector /WAIT (WonderTANG-proven 2N3904 + 2.2k) and the white Wi-Fi LED ---
add('Q1', NPN, '2N3904', 'TO-92_Inline', 254.0, 228.6, {1: 'GND', 2: 'Q1_B', 3: 'WAIT_n'}, at(23.495, -36.83, 0))
res(1, '10k', 'BUS_DIR', '+3V3_IO', (226.06, 152.4), at(32.385, -36.83, 90))
res(2, '10k', 'WAIT_EN', 'GND', (226.06, 177.8), at(35.56, -36.83, 90))
res(3, '2.2k', 'WAIT_EN', 'Q1_B', (226.06, 203.2), at(29.21, -36.83, 90))
# White LED straight from GP28 (InGaN Vf ~2.7-2.9 V at 1-4 mA); RP2040 reset pull-down = dark.
res(4, '68', 'WIFI_LED', 'LED_WIFI_A', (266.7, 297.18), at(-26.67, -60.96, 90))

# --- UNAPI ROM flash (optional, socketed). Page-1 decode by image layout ----------
custom('SST39SF010A', {1: 'NC / A18', 2: 'A16', 3: 'A15', 4: 'A12', 5: 'A7', 6: 'A6', 7: 'A5', 8: 'A4',
       9: 'A3', 10: 'A2', 11: 'A1', 12: 'A0', 13: 'DQ0', 14: 'DQ1', 15: 'DQ2', 16: 'VSS', 17: 'DQ3',
       18: 'DQ4', 19: 'DQ5', 20: 'DQ6', 21: 'DQ7', 22: 'CE_n', 23: 'A10', 24: 'OE_n', 25: 'A11',
       26: 'A9', 27: 'A8', 28: 'A13', 29: 'A14', 30: 'NC / A17', 31: 'WE_n', 32: 'VDD'},
       powers=(16, 32), bidir=tuple(range(13, 16)) + tuple(range(17, 22)), passive=(1, 30), width=17.78)
flash = {1: 'GND', 2: 'GND', 3: 'A15', 4: 'A12', 5: 'A7', 6: 'A6', 7: 'A5', 8: 'A4', 9: 'A3', 10: 'A2',
         11: 'A1', 12: 'A0', 13: 'D0', 14: 'D1', 15: 'D2', 16: 'GND', 17: 'D3', 18: 'D4', 19: 'D5',
         20: 'D6', 21: 'D7', 22: 'SLTSL_n', 23: 'A10', 24: 'RD_n', 25: 'A11', 26: 'A9', 27: 'A8',
         28: 'A13', 29: 'A14', 30: 'GND', 31: 'FLASH_WE_n', 32: 'SLOT_5V'}
add('U6', 'SST39SF010A', 'SST39SF010A (UNAPI ROM, optional)', 'DIP-32_W15.24mm', 431.8, 228.6, flash,
    at(-43.18, -34.29, 90))
header('JP2', ['/WR', 'FLASH /WE'], {1: 'WR_n', 2: 'FLASH_WE_n'}, (472.44, 269.24), at(17.78, -17.78, 90))
res(7, '10k', 'FLASH_WE_n', 'SLOT_5V', (472.44, 297.18), at(5.08, -17.78, 0))
res(6, '10k', 'MSX_RESET_n', 'SLOT_5V', (472.44, 322.58), at(13.97, -12.7, 0))

# --- Power: slot +5 V -> JP1 -> D1 -> VSYS; Pico's own Schottky isolates USB --------
header('JP1', ['SLOT 5V', 'FEED'], {1: 'SLOT_5V', 2: 'SLOT_FEED'}, (48.26, 264.16), at(-53.34, -42.55, 90))
add('D1', D, '1N5819', 'D_DO-41_SOD81_P10.16mm_Horizontal', 101.6, 264.16,
    {1: 'PICO_VSYS', 2: 'SLOT_FEED'}, at(-50.8, -26.67, 90))
cap(1, '100uF / 10V low ESR', 'PICO_VSYS', 'GND', (101.6, 299.72), at(-52.5, -21.6, 0), True, 'CP_Radial_D5.0mm_P2.00mm')
cap(2, '100uF / 10V low ESR', '+3V3_IO', 'GND', (127.0, 299.72), at(-40.64, -12.7, 0), True, 'CP_Radial_D5.0mm_P2.00mm')
add('SW1', SW, 'PICO RESET', 'SW_PUSH_6mm', 50.8, 304.8, {1: 'PICO_RUN', 2: 'GND'}, at(35.56, -16.51, 0))

# --- RS232: MAX3232 with both channels; DB9 male wired DCE like PICOTRON/232/W -----
names = ['C1+', 'V+', 'C1-', 'C2+', 'C2-', 'V-', 'T2OUT', 'R2IN', 'R2OUT', 'T2IN', 'T1IN', 'R1OUT', 'R1IN', 'T1OUT', 'GND', 'VCC']
custom('MAX3232_DIP', {n: names[n - 1] for n in range(1, 17)}, outputs=(7, 9, 12, 14), powers=(15, 16), passive=(1, 2, 3, 4, 5, 6))
add('U5', 'MAX3232_DIP', 'MAX3232EPE+ / SP3232EEP', 'DIP-16_W7.62mm', 525.78, 81.28,
    {1: 'C1_PLUS', 2: 'VPLUS', 3: 'C1_MINUS', 4: 'C2_PLUS', 5: 'C2_MINUS', 6: 'VMINUS', 7: 'RS232_RTS',
     8: 'RS232_CTS', 9: 'PICO_CTS', 10: 'PICO_RTS', 11: 'PICO_TX', 12: 'PICO_RX', 13: 'RS232_RX',
     14: 'RS232_TX', 15: 'GND', 16: '+3V3_IO'}, at(-34.29, -55.88, 180))
for n, a, b, s, pcb in [(9, 'C1_PLUS', 'C1_MINUS', (485.14, 132.08), at(-36.83, -52.71, 0)),
                        (10, 'C2_PLUS', 'C2_MINUS', (510.54, 132.08), at(-29.21, -52.71, 0)),
                        (11, 'VPLUS', 'GND', (535.94, 132.08), at(-21.59, -52.71, 0)),
                        (12, 'VMINUS', 'GND', (561.34, 132.08), at(-13.97, -52.71, 0))]:
    cap(n, '220nF / 25V X7R', a, b, s, pcb)
d.custom('DB9_Male', [(str(n), 'SHIELD' if n == 0 else str(n), 'passive', 'L') for n in range(10)], 7.62)
add('J2', 'DB9_Male', 'DB9 MALE / DCE', 'DSUB-9_Pins_Horizontal_P2.77x2.84mm_EdgePinOffset4.94mm_Housed_MountingHolesOffset7.48mm',
    566.42, 60.96, {0: 'GND', 2: 'RS232_TX', 3: 'RS232_RX', 5: 'GND', 7: 'RS232_CTS', 8: 'RS232_RTS'},
    at(-47.465, -65.8, 270))

# --- Decoupling and indicators -----------------------------------------------------
decaps = [('U1', '+3V3_IO', at(-46.99, -24.13, 90)), ('U2', '+3V3_IO', at(-16.51, -21.59, 90)),
          ('U3', '+3V3_IO', at(13.97, -21.59, 90)), ('U4', 'SLOT_5V', at(1.905, -40.64, 90)),
          ('U5', '+3V3_IO', at(-30.48, -57.15, 90)), ('U6', 'SLOT_5V', at(-46.99, -31.75, 90))]
for n, (ref, rail, pcb) in enumerate(decaps, 3):
    cap(n, '100nF / ' + ref, rail, 'GND', (360.68 + (n - 3) * 25.4, 340.36), pcb)
res(5, '10k', 'PICO_TX', '+3V3_IO', (226.06, 254.0), at(-1.27, -48.26, 0))
res(8, '2.2k', '+3V3_IO', 'LED_PWR_A', (200.66, 297.18), at(-11.43, -60.96, 90))
add('D2', LED, '3V3 POWER', 'LED_D3.0mm', 226.06, 297.18, {1: 'GND', 2: 'LED_PWR_A'}, at(-13.97, -74.0, 0))
res(9, '2.2k', '+3V3_IO', 'LED_TX_A', (200.66, 322.58), at(-16.51, -60.96, 90))
add('D3', LED, 'DB9 TX', 'LED_D3.0mm', 226.06, 322.58, {1: 'PICO_TX', 2: 'LED_TX_A'}, at(-19.05, -74.0, 0))
res(10, '2.2k', '+3V3_IO', 'LED_RX_A', (200.66, 347.98), at(-21.59, -60.96, 90))
add('D4', LED, 'DB9 RX', 'LED_D3.0mm', 226.06, 347.98, {1: 'PICO_RX', 2: 'LED_RX_A'}, at(-24.13, -74.0, 0))
add('D5', LED, 'WI-FI (WHITE)', 'LED_D3.0mm', 292.1, 297.18, {1: 'GND', 2: 'LED_WIFI_A'}, at(-29.21, -74.0, 0))
for ref, net, s, pcb in [('TP1', 'GND', (360, 110), at(-1.27, -44.45, 0)),
                         ('TP2', 'BUS_DIR', (405, 110), at(40.64, -36.83, 0)),
                         ('TP3', 'WAIT_EN', (360, 135), at(40.64, -41.91, 0)),
                         ('TP4', 'WAIT_n', (405, 135), at(40.64, -46.99, 0)),
                         ('TP5', 'CLOCK', (360, 160), at(-20.32, -12.7, 0))]:
    header(ref, [net], {1: net}, s, pcb, 'TestPoint_THTPad_D2.0mm_Drill1.0mm')
for i, net in enumerate(['SLOT_5V', 'PICO_VSYS', 'GND']):
    d.add('#FLG' + str(i + 1).zfill(2), FLAG, 'PWR_FLAG', '', 50.8 + i * 30.48, 381.0, {1: net})

note(TITLE + ' - DESIGN STUDY ' + REV, 20.32, 15.24, 2.5)
note('MSX slot: 5V bus, I/O decoded on A0..A7 only. /WAIT, /INT, /BUSDIR are wired-OR:\n'
     'never drive them high. Contacts 41/43 GND, 45/47 +5V. Odd contacts on the back.', 20.32, 22.86, 1.2)
note('Pico W / WH (RP2040) or Pico 2 W (RP2350): same footprint. All 26 GPIOs used.\n'
     'GP4..11 data, GP12..19 A0..A7, GP20 IORD_n, GP21 IOWR_n, GP22 RESET_n.\n'
     'PIO decodes 06h/07h (ESP UNAPI), F2h (KdL F2 device) and 80h..87h (16550).\n'
     'GP26 LOW turns U1 toward the MSX and sinks /BUSDIR via U3 bank 2.\n'
     'GP27 HIGH sinks /WAIT via Q1. GP28 HIGH lights the white Wi-Fi LED D5.', 236.22, 22.86, 1.2)
note('U1..U3 run at 3.3V with 5V-tolerant LVC inputs: use genuine SN74LVC parts.\n'
     'U4 74HCT32 at 5V combines strobes so PIO waits on one pin per direction.\n'
     'R1 holds U1 toward the Pico and /BUSDIR released until firmware runs.', 120.65, 22.86, 1.2)
note('U6 optional: ESPUNAPI_IO.rom (16 KB) at flash 0x4000-0x7FFF, rest erased (FFh).\n'
     'CE=/SLTSL, OE=/RD: the ROM answers in page 1 only; pages 0/2 read FFh.\n'
     'JP2 open = write protected. SST39SF020A/040 also fit (A16..A18 grounded).', 405.13, 193.04, 1.2)
note('DB9 DCE as on PICOTRON/232/W: 2 TX out, 3 RX in, 5 GND,\n7 RTS in (to UART CTS), 8 CTS out (from UART RTS).', 492.76, 43.18, 1.2)
note('POWER: slot +5V via JP1 and D1 to VSYS; USB via the Pico\'s own diode.\n'
     'U4/U6 run from slot 5V only; the Pico treats a dead slot as reset (R6).', 20.32, 337.82, 1.2)
note('Antenna: Pico W end overhangs a board recess; no copper, tracks or vias there.\n'
     'Outline modelled on the MSXhdmi_tn20k cartridge; redrawn, no files copied.', 20.32, 350.52, 1.1)

placement_notes = {}

def footprints():
    out = HW / 'lib/PICOTRON.pretty'
    for f in out.glob('*.kicad_mod'): f.unlink()
    wanted = {c['foot'].split(':')[1] for c in components if c['foot']}
    for name in wanted:
        src = SRC_FP / (name + '.kicad_mod')
        if src.is_file():
            shutil.copy2(src, out / src.name)
        elif name in ('DIP-14_W7.62mm', 'DIP-32_W15.24mm'):
            shutil.copy2(STD_FP / 'Package_DIP.pretty' / (name + '.kicad_mod'), out / (name + '.kicad_mod'))
        elif name == 'TO-92_Inline':
            shutil.copy2(STD_FP / 'Package_TO_SOT_THT.pretty' / (name + '.kicad_mod'), out / (name + '.kicad_mod'))
    (out / 'MSX_Cartridge_Edge_50.kicad_mod').write_text(edge_footprint())
    (out / 'MountingHole_4.9mm_NPTH.kicad_mod').write_text(hole_footprint())
    for name in wanted: assert (out / (name + '.kicad_mod')).is_file(), name

def edge_footprint():
    """50 gold fingers, 2.54 mm pitch; even contacts on F.Cu, odd on B.Cu (MSX convention)."""
    pads, silk = [], []
    for n in range(1, 51):
        x = 30.48 - 2.54 * ((n - 1) // 2); layer = 'F' if n % 2 == 0 else 'B'
        pads.append(f'(pad "{n}" smd rect (at {x:.2f} 0.445) (size 1.6 7.6) (layers "{layer}.Cu" "{layer}.Mask") '
                    f'(uuid "{uid("edge-pad" + str(n))}"))')
        if n % 2 == 0 or n in (1, 49):
            side = 'F' if n % 2 == 0 else 'B'
            mirror = ' (justify mirror)' if side == 'B' else ''
            silk.append(f'(fp_text user "{n}" (at {x:.2f} -4.55 0) (layer "{side}.SilkS") (uuid "{uid("edge-num" + str(n))}") '
                        f'(effects (font (size 0.8 0.8) (thickness 0.12)){mirror}))')
    return ('(footprint "MSX_Cartridge_Edge_50" (version 20260206) (generator "picotron232w") (layer "F.Cu") '
            '(descr "MSX cartridge edge, 50 contacts, 2.54 mm pitch, 65.0 mm tab; even contacts on the component side") '
            '(tags "MSX cartridge edge connector") '
            f'(property "Reference" "J1" (at 0 -7 0) (layer "F.Fab") (hide yes) (uuid "{uid("edge-ref")}") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(property "Value" "MSX_Cartridge_Edge_50" (at 0 6 0) (layer "F.Fab") (hide yes) (uuid "{uid("edge-val")}") (effects (font (size 1 1) (thickness 0.15)))) '
            '(attr smd) '
            f'(fp_rect (start -32.512 -3.4) (end 32.512 4.445) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{uid("edge-crt")}")) '
            + ' '.join(silk) + ' ' + ' '.join(pads) + ')\n')

def hole_footprint():
    return ('(footprint "MountingHole_4.9mm_NPTH" (version 20260206) (generator "picotron232w") (layer "F.Cu") '
            '(descr "4.9 mm non-plated hole for cartridge shell posts") (attr exclude_from_pos_files exclude_from_bom board_only) '
            f'(property "Reference" "H**" (at 0 -3.5 0) (layer "F.Fab") (hide yes) (uuid "{uid("hole-ref")}") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(property "Value" "MountingHole_4.9mm_NPTH" (at 0 3.5 0) (layer "F.Fab") (hide yes) (uuid "{uid("hole-val")}") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(fp_circle (center 0 0) (end 3.2 0) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{uid("hole-crt")}")) '
            f'(pad "" np_thru_hole circle (at 0 0) (size 4.9 4.9) (drill 4.9) (layers "*.Cu" "*.Mask") (uuid "{uid("hole-pad")}")))\n')

def project():
    src = json.loads((ROOT / 'hardware/board/PICOTRON-232-W.kicad_pro').read_text())
    src['meta']['filename'] = NAME + '.kicad_pro'
    src['board']['design_settings']['rules']['min_track_width'] = 0.2
    default = src['net_settings']['classes'][0]
    default.update(track_width=.3, clearance=.2, via_diameter=.7, via_drill=.35)
    src['net_settings']['classes'] = [default, dict(default, name='Power', track_width=.65)]
    src['net_settings']['netclass_patterns'] = [{'netclass': 'Power', 'pattern': '/' + n} for n in POWER_NETS]
    (HW / (NAME + '.kicad_pro')).write_text(json.dumps(src, indent=2) + '\n')

PARTS = {
    'SN74LVC245AN': ('Texas Instruments SN74LVC245AN', 'Genuine TI LVC only (relabelled LS245s fail); DIP socket recommended.'),
    'SN74LVC244AN': ('Texas Instruments SN74LVC244AN', 'Genuine TI LVC only; bank 2 inputs are hard grounded (open-drain /BUSDIR).'),
    '74HCT32N': ('74HCT32 (TI SN74HCT32N, Nexperia 74HCT32N)', 'Runs from slot 5V; HC is not a substitute (TTL input levels needed).'),
    'MAX3232EPE+ / SP3232EEP': ('Analog Devices MAX3232EPE+ or MaxLinear SP3232EEP-L', '3.3V part: MAX232 is not a substitute; socket it.'),
    'SST39SF010A (UNAPI ROM, optional)': ('Microchip SST39SF010A-70-4C-PHE', 'Optional; 32-pin 600 mil socket; SST39SF020A/040 also fit.'),
    'Raspberry Pi Pico W / WH': ('Raspberry Pi Pico WH (or Pico 2 WH)', 'Module with male headers in 2 x 1x20 female sockets, 8.5 mm; USB left, antenna over the right-edge recess.'),
    '2N3904': ('onsemi 2N3904 (TO-92)', 'Open-collector /WAIT driver.'),
    '1N5819': ('Vishay 1N5819', 'Band (cathode) toward VSYS.'),
    'MSX CARTRIDGE EDGE': ('PCB edge contacts', 'Order hard gold (ENIG minimum) with a 30-45 degree bevel; 1.6 mm board.'),
    'DB9 MALE / DCE': ('DE-9 male, right angle, board-edge, housed', 'Wired DCE as on PICOTRON/232/W.'),
}

def bom():
    import csv, io
    groups = {}
    for c in components:
        if not c['foot'] or c['ref'].startswith('TP'): continue
        key = (c['value'].split(' / ')[0] if c['value'].startswith('100nF') else c['value'], c['foot'])
        groups.setdefault(key, []).append(c['ref'])
    def order(r): return (re.match(r'[A-Z]+', r).group(), int(re.search(r'\d+', r).group()))
    rows = sorted(((sorted(v, key=order), k) for k, v in groups.items()), key=lambda x: order(x[0][0]))
    out = io.StringIO(); w = csv.writer(out, lineterminator='\n')
    w.writerow(['Reference', 'Quantity', 'Value', 'Suggested part', 'Footprint', 'Notes'])
    for refs, (value, foot) in rows:
        part, notes = PARTS.get(value, ('', ''))
        if value.startswith('100nF'): value, notes = '100nF', 'Ceramic X7R, 5 mm pitch; decoupling ' + ', '.join(c['value'].split(' / ')[1] for c in components if c['ref'] in refs)
        if value.startswith('220nF'): notes = 'MAX3232 charge pump; ceramic X7R, 5 mm pitch.'
        if value.startswith('100uF'): part, notes = 'Panasonic EEU-FR1A101', 'Low ESR, D5 x H11 mm, 2 mm pitch.'
        if foot.endswith('LED_D3.0mm'): notes = {'D2': '3 mm green LED.', 'D3': '3 mm red LED.', 'D4': '3 mm green LED.', 'D5': '3 mm white LED, driven from GP28 through R4.'}[refs[0]]
        if refs[0].startswith('JP'): notes = {'JP1': 'Header + shunt; fitted = Pico powered from the slot.', 'JP2': 'Header + shunt; fitted = U6 flash writable (leave open).'}[refs[0]]
        if refs[0].startswith('R'): notes = 'Axial 0.25 W, 7.62 mm pitch.'
        if refs[0] == 'SW1': notes = 'Pico RUN reset; 6 mm tactile.'
        w.writerow([' '.join(refs), len(refs), value, part, foot, notes])
    (DOC / 'BOM.csv').write_text(out.getvalue())

def accessories():
    """Parts the BOM does not list: sockets, shunts and connector hardware (as docs/hardware)."""
    import csv, io
    out = io.StringIO(); w = csv.writer(out, lineterminator='\n')
    w.writerow(['Item', 'Quantity', 'Constraint'])
    w.writerows([
        ['Pico W socket strip', 2, '1x20 female; 2.54mm; 17.78mm row spacing; model height 8.5mm'],
        ['1x20 male header', 2, 'Only for a Pico W / Pico 2 W bought without headers; solder to the Pico'],
        ['DIP20 socket', 3, 'Optional U1/U2/U3; 7.62mm row spacing'],
        ['DIP14 socket', 1, 'Optional U4; 7.62mm row spacing'],
        ['DIP16 socket', 1, 'Recommended for U5; 7.62mm row spacing; makes a MAX3232/SP3232 swap easy'],
        ['DIP32 socket', 1, 'Recommended for U6 if fitted; 15.24mm (wide) row spacing; program the SST39SF010A '
                            'before fitting: ESPUNAPI_IO.rom at 0x4000-0x7FFF and the rest erased (FFh)'],
        ['2.54mm jumper shunt', 2, 'JP1 fitted = Pico powered from the slot; JP2 leave open '
                                   '(fit only to rewrite U6 in place); omitted from renders'],
        ['DB9 jack screws or board locks', 2, '4-40 UNC; only if the DB9 comes without them'],
    ])
    (DOC / 'assembly-accessories.csv').write_text(out.getvalue())

def build():
    d.schematic()
    sch = HW / (NAME + '.kicad_sch')
    text = sch.read_text().replace('(paper "A3")', '(paper "A2")')
    text = re.sub(r'\(title_block .*?\(company "salvogendut"\)\)',
                  f'(title_block (title "{TITLE}") (date "{DATE}") (rev "{REV}") (company "salvogendut"))', text, count=1)
    tree = parse(text)
    for sym in nodes(tree, 'symbol'):
        lib = node(sym, 'lib_id')
        if lib and lib[1].startswith('PICOTRON:TP'): node(sym, 'in_bom')[1] = A('no')
    sch.write_text(dump(tree) + '\n')
    for tab in ('sym-lib-table', 'fp-lib-table'):
        f = HW / tab; f.write_text(f.read_text().replace('PICOTRON/232/W', 'PICOTRON/232/W MSX'))
    footprints(); project(); bom(); accessories()
    (HW / 'placement.json').write_text(json.dumps({'_board_top': T, **{r: list(v) for r, v in positions.items()}}, indent=2) + '\n')
    print(TITLE + ':', len(positions), 'footprints')

if __name__ == '__main__': build()
