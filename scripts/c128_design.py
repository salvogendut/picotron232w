#!/usr/bin/env python3
"""Generate the PICOTRON/232/W C128 cartridge schematic, footprint library and placement.

Design study for a Commodore 128 (and C64) expansion-port version of PICOTRON/232/W:
a Pico on a cartridge that presents a SwiftLink/Turbo232-compatible 6551 in the I/O1 page
($DE00) or, by jumper, I/O2 ($DF00). Its line goes to the DB9 or, on a Pico W / Pico 2 W,
to a Wi-Fi Hayes modem.
The C128's Z80 reaches the same registers with IN/OUT, so CP/M software can use them.

Writes hardware/c128 (KiCad project) and docs/c128/review. Never touches hardware/board
or hardware/msx. Run with the host python3; KiCad libraries are read from the Flatpak.
"""
import json, re, shutil, uuid
from pathlib import Path
import schematic_helpers as d
from sexpr import A, parse, dump, nodes, node

ROOT = d.ROOT
HW = ROOT / 'hardware/c128'
DOC = ROOT / 'docs/c128'
NAME = 'PICOTRON-232-W-C128'
TITLE = 'PICOTRON/232/W C128 by salvogendut 2026'
REV, DATE = '0.1', '2026-12-24'
SRC_FP = ROOT / 'hardware/board/lib/PICOTRON.pretty'
MSX_FP = ROOT / 'hardware/msx/lib/PICOTRON.pretty'
STD_FP = d.FP
(HW / 'lib/PICOTRON.pretty').mkdir(parents=True, exist_ok=True)
(DOC / 'review').mkdir(parents=True, exist_ok=True)

def uid(s): return str(uuid.uuid5(uuid.NAMESPACE_URL, 'picotron232w/c128/' + s))
d.HW, d.NAME, d.uid, d.ROOTID = HW, NAME, uid, uid('sheet')
d.symbols, d.components, d.extras = {}, [], []
components = d.components
positions = {}
POWER_NETS = ('SLOT_5V', 'SLOT_FEED', 'PICO_VSYS', '+3V3_IO')

# Board frame: the edge-contact centre line sits at OX,OY. Top contacts 1-22 run left to
# right seen from the component side with the contacts toward the viewer (the C128's own
# connector has contact 1 at its left, seen from the front); A-Z are behind them on B.Cu.
OX, OY = 100.0, 150.0
T = 100.0     # board top edge at OY - T: a plain 57.8 x 104.4 mm card that fits the C128 recess
W = 28.9      # half width
PICO = (22.1, -60.96)   # Pico pad 1 (far row), rotated 270: USB at the right edge, antenna over the left recess
def at(x, y, a=0): return (round(OX + x, 4), round(OY + y, 4), a)

def add(ref, key, value, foot, x, y, nets, pcb):
    x, y = round(round(x / 1.27) * 1.27, 4), round(round(y / 1.27) * 1.27, 4)
    d.add(ref, key, value, 'PICOTRON:' + foot if foot else '', x, y, nets)
    if foot: positions[ref] = pcb
    return ref

def custom(name, names, outputs=(), powers=(), bidir=(), passive=(), width=15.24):
    pins = []
    for n, label in names.items():
        typ = ('power_in' if n in powers else 'bidirectional' if n in bidir else
               'output' if n in outputs else 'passive' if n in passive else 'input')
        pins.append((str(n), label, typ, 'L' if n <= len(names) / 2 else 'R'))
    return d.custom(name, pins, width)

R = d.std('Device', 'R'); C = d.std('Device', 'C'); CP = d.std('Device', 'C_Polarized')
D = d.std('Device', 'D_Schottky'); LED = d.std('Device', 'LED')
FLAG = d.std('power', 'PWR_FLAG'); SW = d.std('Switch', 'SW_Push')
NPN = d.std('Transistor_BJT', '2N3904')
RF = 'R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal'
CF = 'C_Disc_D5.0mm_W2.5mm_P5.00mm'
def res(ref, value, a, b, s, pcb): add(ref, R, value, RF, *s, {1: a, 2: b}, pcb)
def cap(ref, value, a, b, s, pcb, polar=False, foot=None):
    add(ref, CP if polar else C, value, foot or CF, *s, {1: a, 2: b}, pcb)
def header(ref, labels, nets, s, pcb, foot=None):
    key = d.custom(ref + '_Header', [(str(i), v, 'passive', 'R') for i, v in enumerate(labels, 1)], 7.62)
    add(ref, key, ' / '.join(labels), foot or f'PinHeader_1x{len(labels):02d}_P2.54mm_Vertical', *s, nets, pcb)

# --- J1: C64/C128 expansion-port edge (2 x 22 contacts, 2.54 mm) -------------------------
TOP = {1: 'GND', 2: '+5V', 3: '+5V', 4: '~{IRQ}', 5: 'R/~{W}', 6: 'DOTCLK', 7: '~{IO1}',
       8: '~{GAME}', 9: '~{EXROM}', 10: '~{IO2}', 11: '~{ROML}', 12: 'BA', 13: '~{DMA}',
       **{14 + i: 'D' + str(7 - i) for i in range(8)}, 22: 'GND'}
LETTERS = 'ABCDEFHJKLMNPRSTUVWXYZ'
BOTTOM = dict(zip(LETTERS, ['GND', '~{ROMH}', '~{RESET}', '~{NMI}', 'PHI2',
                            *['A' + str(15 - i) for i in range(16)], 'GND']))
edge_nets = {'1': 'GND', '22': 'GND', 'A': 'GND', 'Z': 'GND', '2': 'SLOT_5V', '3': 'SLOT_5V',
             '4': 'IRQ_n', '5': 'R_W', '7': 'IO1_n', '10': 'IO2_n', 'C': 'C128_RESET_n',
             'D': 'NMI_n', 'E': 'PHI2', **{str(14 + i): 'D' + str(7 - i) for i in range(8)},
             'Y': 'A0', 'X': 'A1', 'W': 'A2', 'V': 'A3', 'U': 'A4'}
d.custom('C128_Expansion_Edge_44', [(str(n), TOP[n], 'passive', 'L') for n in range(1, 23)] +
         [(k, BOTTOM[k], 'passive', 'R') for k in LETTERS], 10.16)
add('J1', 'C128_Expansion_Edge_44', 'C64/C128 EXPANSION EDGE', 'C128_Expansion_Edge_44', 38.1, 132.08,
    edge_nets, at(0, 0))

# --- A1: Pico W. GP4..11 data, GP12..16 A0..A4, GP17 PHI2, GP18 IOWR_n, GP19 IORD_n ----------
pico_names = {1: 'GP0 / UART TX', 2: 'GP1 / UART RX', 3: 'GND', 4: 'GP2 / UART CTS', 5: 'GP3 / UART RTS',
 6: 'GP4 / D0', 7: 'GP5 / D1', 8: 'GND', 9: 'GP6 / D2', 10: 'GP7 / D3', 11: 'GP8 / D4', 12: 'GP9 / D5',
 13: 'GND', 14: 'GP10 / D6', 15: 'GP11 / D7', 16: 'GP12 / A0', 17: 'GP13 / A1', 18: 'GND',
 19: 'GP14 / A2', 20: 'GP15 / A3', 21: 'GP16 / A4', 22: 'GP17 / PHI2', 23: 'GND', 24: 'GP18 / IOWR_n',
 25: 'GP19 / IORD_n', 26: 'GP20 / RESET_n', 27: 'GP21 / BUS_DIR', 28: 'GND', 29: 'GP22 / INT_EN', 30: 'RUN',
 31: 'GP26 / SPARE', 32: 'GP27 / SPARE', 33: 'AGND', 34: 'GP28 / WIFI_LED', 35: 'ADC_VREF',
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
             **{n: 'PA' + str(i) for i, n in enumerate((16, 17, 19, 20, 21))},
             22: 'PHI2_3V3', 24: 'IOWR_3V3_n', 25: 'IORD_3V3_n', 26: 'RESET_3V3_n', 27: 'BUS_DIR',
             29: 'INT_EN', 30: 'PICO_RUN', 31: 'SPARE26', 32: 'SPARE27', 34: 'WIFI_LED',
             36: '+3V3_IO', 39: 'PICO_VSYS'}
add('A1', 'Pico_W_RP2040', 'Raspberry Pi Pico W / WH', 'Pico_W_Socketed', 279.4, 81.28, pico_nets, at(*PICO, 270))

# --- Buffers -----------------------------------------------------------------------------
custom('SN74LVC245AN', {1: 'DIR / A to B', **{i + 2: 'A' + str(i) for i in range(8)}, 10: 'GND',
       **{18 - i: 'B' + str(i) for i in range(8)}, 19: 'OE_n', 20: 'VCC'},
       powers=(10, 20), bidir=tuple(range(2, 10)) + tuple(range(11, 19)))
# U1 data: A = Pico, B = C128 D0..D7. DIR HIGH (A to B) drives the C128 bus; R1 holds it LOW
# (bus to Pico) whenever the Pico is absent, unpowered or in reset.
add('U1', 'SN74LVC245AN', 'SN74LVC245AN', 'DIP-20_W7.62mm', 160.02, 63.5,
    {1: 'BUS_DIR', 10: 'GND', 19: 'GND', 20: '+3V3_IO', **{i + 2: 'PD' + str(i) for i in range(8)},
     **{18 - i: 'D' + str(i) for i in range(8)}}, at(25.4, -21.59, 270))
pairs = [(2, 18), (4, 16), (6, 14), (8, 12), (11, 9), (13, 7), (15, 5), (17, 3)]
bufnames = {1: '1OE_n', 19: '2OE_n', 10: 'GND', 20: 'VCC'}
for i, (a, y) in enumerate(pairs): bufnames[a] = ('1A' if i < 4 else '2A') + str(i % 4 + 1); bufnames[y] = ('1Y' if i < 4 else '2Y') + str(i % 4 + 1)
custom('SN74LVC244AN', dict(sorted(bufnames.items())), outputs=tuple(y for a, y in pairs), powers=(10, 20))
# U2: A0..A4, PHI2 and the two strobes to 3.3 V, always enabled. The group-2 inputs face the
# edge and their outputs the Pico, so they carry the strobes and A0; group 1 carries A1..A4.
u2 = {1: 'GND', 19: 'GND', 10: 'GND', 20: '+3V3_IO'}
for (a, y), (ni, no) in zip(pairs, [('A1', 'PA1'), ('A2', 'PA2'), ('A3', 'PA3'), ('A4', 'PA4'),
                                     ('PHI2', 'PHI2_3V3'), ('IOWR_n', 'IOWR_3V3_n'), ('IORD_n', 'IORD_3V3_n'), ('A0', 'PA0')]):
    u2[a], u2[y] = ni, no
add('U2', 'SN74LVC244AN', 'SN74LVC244AN', 'DIP-20_W7.62mm', 160.02, 127.0, u2, at(-2.54, -36.83, 270))
# U3: 74HCT138 at 5 V. Enabled by PHI2 high and the selected I/O page; A = R/W.
# Y1 (R/W high) = IORD_n, Y0 (R/W low) = IOWR_n. All cartridge accesses happen while PHI2 is high.
custom('74HCT138', {1: 'A', 2: 'B', 3: 'C', 4: 'G2A_n', 5: 'G2B_n', 6: 'G1', 7: 'Y7', 8: 'GND',
                    9: 'Y6', 10: 'Y5', 11: 'Y4', 12: 'Y3', 13: 'Y2', 14: 'Y1', 15: 'Y0', 16: 'VCC'},
       outputs=(7, 9, 10, 11, 12, 13, 14, 15), powers=(8, 16))
add('U3', '74HCT138', '74HCT138N', 'DIP-16_W7.62mm', 160.02, 190.5,
    {1: 'R_W', 2: 'GND', 3: 'GND', 4: 'IOSEL_n', 5: 'GND', 6: 'PHI2', 8: 'GND',
     14: 'IORD_n', 15: 'IOWR_n', 16: 'SLOT_5V'}, at(-26.67, -13.97, 90))
header('JP2', ['/IO1 $DE00', 'SELECT', '/IO2 $DF00'], {1: 'IO1_n', 2: 'IOSEL_n', 3: 'IO2_n'},
       (215.9, 177.8), at(-5.08, -13.97, 180))
res('R8', '10k', 'IOSEL_n', 'SLOT_5V', (215.9, 203.2), at(-1.27, -13.97, 90))

# --- Open-collector interrupt (2N3904 + 2.2k, as the MSX /WAIT), JP3 picks /NMI or /IRQ ---
add('Q1', NPN, '2N3904', 'TO-92_Inline', 254.0, 228.6, {1: 'GND', 2: 'Q1_B', 3: 'INT_OC'}, at(15.24, -30.48, 0))
res('R3', '2.2k', 'INT_EN', 'Q1_B', (226.06, 228.6), at(3.81, -27.94, 90))
res('R2', '10k', 'INT_EN', 'GND', (226.06, 254.0), at(7.62, -27.94, 90))
header('JP3', ['/NMI (SwiftLink)', 'INT', '/IRQ'], {1: 'NMI_n', 2: 'INT_OC', 3: 'IRQ_n'},
       (279.4, 228.6), at(21.59, -35.56, 90))
res('R1', '10k', 'BUS_DIR', 'GND', (226.06, 152.4), at(11.43, -27.94, 90))
# /RESET to 3.3 V: 5 V x 10k / 14.7k = 3.4 V. A dead C128 reads as reset.
res('R6', '4.7k', 'C128_RESET_n', 'RESET_3V3_n', (226.06, 279.4), at(-26.67, -70.485, 90))
res('R7', '10k', 'RESET_3V3_n', 'GND', (226.06, 304.8), at(-22.86, -70.485, 90))

# --- Power: slot +5 V -> JP1 -> D1 -> VSYS; the Pico's own Schottky isolates USB ---------
header('JP1', ['SLOT 5V', 'FEED'], {1: 'SLOT_5V', 2: 'SLOT_FEED'}, (48.26, 264.16), at(-15.24, -86.36, 90))
add('D1', D, '1N5819', 'D_DO-41_SOD81_P10.16mm_Horizontal', 101.6, 264.16,
    {1: 'PICO_VSYS', 2: 'SLOT_FEED'}, at(1.27, -86.36, 180))
cap('C1', '100uF / 10V low ESR', 'PICO_VSYS', 'GND', (101.6, 299.72), at(-15.24, -74.93, 0), True, 'CP_Radial_D5.0mm_P2.00mm')
cap('C2', '100uF / 10V low ESR', '+3V3_IO', 'GND', (127.0, 299.72), at(-8.89, -74.93, 0), True, 'CP_Radial_D5.0mm_P2.00mm')
add('SW1', SW, 'PICO RESET', 'SW_PUSH_6mm', 50.8, 304.8, {1: 'PICO_RUN', 2: 'GND'}, at(-26.67, -86.36, 0))

# --- RS232: MAX3232 with both channels; DB9 male wired DCE like PICOTRON/232/W ------------
names = ['C1+', 'V+', 'C1-', 'C2+', 'C2-', 'V-', 'T2OUT', 'R2IN', 'R2OUT', 'T2IN', 'T1IN', 'R1OUT', 'R1IN', 'T1OUT', 'GND', 'VCC']
custom('MAX3232_DIP', {n: names[n - 1] for n in range(1, 17)}, outputs=(7, 9, 12, 14), powers=(15, 16), passive=(1, 2, 3, 4, 5, 6))
add('U4', 'MAX3232_DIP', 'MAX3232EPE+ / SP3232EEP', 'DIP-16_W7.62mm', 525.78, 81.28,
    {1: 'C1_PLUS', 2: 'VPLUS', 3: 'C1_MINUS', 4: 'C2_PLUS', 5: 'C2_MINUS', 6: 'VMINUS', 7: 'RS232_RTS',
     8: 'RS232_CTS', 9: 'PICO_CTS', 10: 'PICO_RTS', 11: 'PICO_TX', 12: 'PICO_RX', 13: 'RS232_RX',
     14: 'RS232_TX', 15: 'GND', 16: '+3V3_IO'}, at(26.67, -74.93, 270))
for ref, a, b, s, pcb in [('C9', 'C1_PLUS', 'C1_MINUS', (485.14, 132.08), at(24.13, -78.105, 90)),
                          ('C10', 'C2_PLUS', 'C2_MINUS', (510.54, 132.08), at(20.32, -78.105, 90)),
                          ('C11', 'VPLUS', 'GND', (535.94, 132.08), at(27.305, -78.105, 90)),
                          ('C12', 'VMINUS', 'GND', (561.34, 132.08), at(16.51, -78.105, 90))]:
    cap(ref, '220nF / 25V X7R', a, b, s, pcb)
d.custom('DB9_Male', [(str(n), 'SHIELD' if n == 0 else str(n), 'passive', 'L') for n in range(10)], 7.62)
add('J2', 'DB9_Male', 'DB9 MALE / DCE', 'DSUB-9_Pins_Horizontal_P2.77x2.84mm_EdgePinOffset4.94mm_Housed_MountingHolesOffset7.48mm',
    566.42, 60.96, {0: 'GND', 2: 'RS232_TX', 3: 'RS232_RX', 5: 'GND', 7: 'RS232_CTS', 8: 'RS232_RTS'},
    at(-7.62, -T + 7.78, 180))

# --- Decoupling, indicators and test points ------------------------------------------------
decaps = [('C3', 'U1', '+3V3_IO', at(20.32, -24.765, 0)), ('C4', 'U2', '+3V3_IO', at(-7.62, -25.4, 0)),
          ('C5', 'U3', 'SLOT_5V', at(-26.67, -25.4, 0)), ('C7', 'U4', '+3V3_IO', at(12.7, -78.105, 90))]
for n, (ref, chip, rail, pcb) in enumerate(decaps):
    cap(ref, '100nF / ' + chip, rail, 'GND', (360.68 + n * 25.4, 340.36), pcb)
res('R5', '10k', 'PICO_TX', '+3V3_IO', (226.06, 330.2), at(-19.05, -70.485, 90))
# LEDs along the top edge, their resistors just below: WI-FI, RX, TX, PWR from the left.
for led, rr, value, net_k, anode, rail, sx, x in [
        ('D5', 'R4', 'WI-FI (WHITE)', 'GND', 'LED_WIFI_A', 'WIFI_LED', 330.2, 7.62),
        ('D4', 'R11', 'DB9 RX', 'PICO_RX', 'LED_RX_A', '+3V3_IO', 368.3, 12.7),
        ('D3', 'R10', 'DB9 TX', 'PICO_TX', 'LED_TX_A', '+3V3_IO', 406.4, 17.78),
        ('D2', 'R9', '3V3 POWER', 'GND', 'LED_PWR_A', '+3V3_IO', 444.5, 22.86)]:
    res(rr, '68' if rr == 'R4' else '2.2k', rail, anode, (sx, 248.92), at(x + 2.54, -85.725, 90))
    add(led, LED, value, 'LED_D3.0mm', sx, 274.32, {1: net_k, 2: anode}, at(x, -97.155, 0))
for ref, net, s, pcb in [('TP1', 'GND', (360, 110), at(-26.67, -66.04, 0)),
                         ('TP2', 'PHI2', (405, 110), at(-17.78, -25.4, 0)),
                         ('TP3', 'IORD_n', (360, 135), at(-13.97, -25.4, 0)),
                         ('TP4', 'IOWR_n', (405, 135), at(-10.16, -25.4, 0)),
                         ('TP5', 'BUS_DIR', (360, 160), at(-22.86, -66.04, 0)),
                         ('TP6', 'SPARE26', (405, 160), at(-19.05, -66.04, 0)),
                         ('TP7', 'SPARE27', (360, 185), at(-15.24, -66.04, 0))]:
    header(ref, [net], {1: net}, s, pcb, 'TestPoint_THTPad_D2.0mm_Drill1.0mm')
for i, net in enumerate(['SLOT_5V', 'PICO_VSYS', 'GND']):
    d.add('#FLG' + str(i + 1).zfill(2), FLAG, 'PWR_FLAG', '', 50.8 + i * 30.48, 381.0, {1: net})

d.note(TITLE + ' - DESIGN STUDY ' + REV, 20.32, 15.24, 2.5)
d.note('C64/C128 expansion port: 5 V bus, all cartridge accesses while PHI2 is high.\n'
       'I/O decoded on A0..A4 inside the I/O1 page ($DE00) or, by JP2, I/O2 ($DF00).\n'
       '/GAME and /EXROM stay open: the C128 still starts in native mode.\n'
       'Contacts 1-22 on the component side, A-Z behind them on the back.', 20.32, 22.86, 1.2)
d.note('Pico, Pico W, Pico 2 or Pico 2 W: same footprint (Wi-Fi modem on the W boards only).\n'
       'GP4..11 data, GP12..16 A0..A4, GP17 PHI2, GP18 IOWR_n, GP19 IORD_n, GP20 RESET_n.\n'
       'GP21 HIGH turns U1 toward the C128 for the card\'s own reads (R1 holds it LOW).\n'
       'GP22 HIGH pulls /NMI or /IRQ (JP3) low through Q1. GP28 lights the Wi-Fi LED.', 236.22, 22.86, 1.2)
d.note('U1/U2 run at 3.3 V with 5 V-tolerant LVC inputs: use genuine SN74LVC parts.\n'
       'U3 74HCT138 at 5 V: enabled by PHI2 and the selected page, A = R/W,\n'
       'so Y1 is the read strobe and Y0 the write strobe. R8 disables it with JP2 open.', 120.65, 22.86, 1.2)
d.note('Registers (base $DE00, every 8 bytes): +0..+3 6551 (SwiftLink), +4 PICOTRON link\n'
       '(DB9 or Wi-Fi Hayes modem; bit 7 saves it), +5/+6 signature "PT", +7 Turbo232 speed.\n'
       'The Z80 reaches them with IN/OUT (BC = $DExx).',
       405.13, 193.04, 1.2)
d.note('DB9 DCE as on PICOTRON/232/W: 2 TX out, 3 RX in, 5 GND,\n7 RTS in (to UART CTS), 8 CTS out (from UART RTS).', 492.76, 43.18, 1.2)
d.note('POWER: expansion-port +5 V via JP1 and D1 to VSYS; USB via the Pico\'s own diode.\n'
       'U3 runs from the port\'s 5 V only; R6/R7 bring /RESET to 3.3 V.\n'
       'Untested design study: never built or run on a real C128 or C64.', 20.32, 337.82, 1.2)
d.note('Antenna: Pico W end overhangs a recess in the left edge; no copper, tracks or vias there.', 20.32, 350.52, 1.1)

def footprints():
    out = HW / 'lib/PICOTRON.pretty'
    for f in out.glob('*.kicad_mod'): f.unlink()
    wanted = {c['foot'].split(':')[1] for c in components if c['foot']}
    for name in wanted - {'C128_Expansion_Edge_44'}:
        srcs = [SRC_FP / (name + '.kicad_mod'), MSX_FP / (name + '.kicad_mod')] + sorted(STD_FP.glob('*.pretty/' + name + '.kicad_mod'))
        src = next(f for f in srcs if f.is_file())
        shutil.copy2(src, out / (name + '.kicad_mod'))
    (out / 'C128_Expansion_Edge_44.kicad_mod').write_text(edge_footprint())
    for name in wanted: assert (out / (name + '.kicad_mod')).is_file(), name

def edge_x(k):
    """Contact k (1..22, or its letter) from the left, seen from the component side."""
    i = k - 1 if isinstance(k, int) else LETTERS.index(k)
    return round(-26.67 + 2.54 * i, 3)

def edge_footprint():
    """44 gold fingers, 2.54 mm pitch: 1-22 on F.Cu, A-Z directly behind them on B.Cu."""
    pads, silk = [], []
    for side, keys in (('F', range(1, 23)), ('B', LETTERS)):
        for k in keys:
            x = edge_x(k)
            pads.append(f'(pad "{k}" smd rect (at {x:.2f} 0.445) (size 1.6 7.6) (layers "{side}.Cu" "{side}.Mask") '
                        f'(uuid "{uid("edge-pad" + str(k))}"))')
        for k in (1, 22) if side == 'F' else ('A', 'Z'):
            mirror = ' (justify mirror)' if side == 'B' else ''
            silk.append(f'(fp_text user "{k}" (at {edge_x(k):.2f} -4.55 0) (layer "{side}.SilkS") (uuid "{uid("edge-num" + str(k))}") '
                        f'(effects (font (size 0.8 0.8) (thickness 0.12)){mirror}))')
    return ('(footprint "C128_Expansion_Edge_44" (version 20260206) (generator "picotron232w") (layer "F.Cu") '
            '(descr "Commodore 64/128 expansion-port cartridge edge, 2 x 22 contacts, 2.54 mm pitch; 1-22 on the component side") '
            '(tags "C64 C128 cartridge edge connector") '
            f'(property "Reference" "J1" (at 0 -7 0) (layer "F.Fab") (hide yes) (uuid "{uid("edge-ref")}") (effects (font (size 1 1) (thickness 0.15)))) '
            f'(property "Value" "C128_Expansion_Edge_44" (at 0 6 0) (layer "F.Fab") (hide yes) (uuid "{uid("edge-val")}") (effects (font (size 1 1) (thickness 0.15)))) '
            '(attr smd) '
            f'(fp_rect (start -28.7 -3.4) (end 28.7 4.445) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{uid("edge-crt")}")) '
            + ' '.join(silk) + ' ' + ' '.join(pads) + ')\n')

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
    'SN74LVC244AN': ('Texas Instruments SN74LVC244AN', 'Genuine TI LVC only; A0..A4, PHI2 and both strobes to 3.3 V.'),
    '74HCT138N': ('74HCT138 (TI CD74HCT138E, Nexperia 74HCT138N)', 'Runs from the port\'s 5 V; HC is not a substitute (TTL input levels needed).'),
    'MAX3232EPE+ / SP3232EEP': ('Analog Devices MAX3232EPE+ or MaxLinear SP3232EEP-L', '3.3 V part: MAX232 is not a substitute; socket it.'),
    'Raspberry Pi Pico W / WH': ('Raspberry Pi Pico WH (or Pico 2 WH)', 'Module with male headers in 2 x 1x20 female sockets, 8.5 mm; USB at the right edge, antenna over the left-edge recess. A Pico or Pico 2 without Wi-Fi gives the DB9 only.'),
    '2N3904': ('onsemi 2N3904 (TO-92)', 'Open-collector /NMI or /IRQ driver (JP3).'),
    '1N5819': ('Vishay 1N5819', 'Band (cathode) toward VSYS.'),
    'C64/C128 EXPANSION EDGE': ('PCB edge contacts', 'Order hard gold (ENIG minimum) with a 30-45 degree bevel; 1.6 mm board.'),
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
        if value.startswith('100nF'):
            value = '100nF'
            notes = 'Ceramic X7R, 5 mm pitch; decoupling ' + ', '.join(c['value'].split(' / ')[1] for c in components if c['ref'] in refs)
        if value.startswith('220nF'): notes = 'MAX3232 charge pump; ceramic X7R, 5 mm pitch.'
        if value.startswith('100uF'): part, notes = 'Panasonic EEU-FR1A101', 'Low ESR, D5 x H11 mm, 2 mm pitch.'
        if foot.endswith('LED_D3.0mm'): notes = {'D2': '3 mm green LED.', 'D3': '3 mm red LED.', 'D4': '3 mm green LED.', 'D5': '3 mm white LED, driven from GP28 through R4.'}[refs[0]]
        if refs[0].startswith('JP'): notes = {'JP1': 'Header + shunt; fitted = Pico powered from the port.',
                                              'JP2': 'Header + shunt; 1-2 = I/O1 ($DE00, default), 2-3 = I/O2 ($DF00). Open = card off the bus.',
                                              'JP3': 'Header + shunt; 1-2 = /NMI (SwiftLink default), 2-3 = /IRQ.'}[refs[0]]
        if refs[0].startswith('R'): notes = 'Axial 0.25 W, 7.62 mm pitch.' + (' Pull-down: U1 faces the Pico until GP21 drives it.' if refs == ['R1'] else '')
        if refs[0] == 'SW1': notes = 'Pico RUN reset; 6 mm tactile.'
        w.writerow([' '.join(refs), len(refs), value, part, foot, notes])
    (DOC / 'BOM.csv').write_text(out.getvalue())

def accessories():
    """Parts the BOM does not list: sockets, shunts and connector hardware."""
    import csv, io
    out = io.StringIO(); w = csv.writer(out, lineterminator='\n')
    w.writerow(['Item', 'Quantity', 'Constraint'])
    w.writerows([
        ['Pico W socket strip', 2, '1x20 female; 2.54mm; 17.78mm row spacing; model height 8.5mm'],
        ['1x20 male header', 2, 'Only for a Pico W / Pico 2 W bought without headers; solder to the Pico'],
        ['DIP20 socket', 2, 'Optional U1/U2; 7.62mm row spacing'],
        ['DIP16 socket', 2, 'Optional U3; recommended for U4 (makes a MAX3232/SP3232 swap easy)'],
        ['2.54mm jumper shunt', 3, 'JP1 fitted = Pico powered from the port; JP2 on 1-2 (I/O1); JP3 on 1-2 (/NMI); omitted from renders'],
        ['DB9 jack screws or board locks', 2, '4-40 UNC; only if the DB9 comes without them'],
        ['Cable strain relief', 1, 'The card has no shell or mounting holes: support the DB9 cable so it does not lever the edge connector'],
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
        f = HW / tab; f.write_text(f.read_text().replace('PICOTRON/232/W', 'PICOTRON/232/W C128'))
    footprints(); project(); bom(); accessories()
    (HW / 'placement.json').write_text(json.dumps({'_board_top': T, **{r: list(v) for r, v in positions.items()}}, indent=2) + '\n')
    print(TITLE + ':', len(positions), 'footprints')

if __name__ == '__main__': build()
