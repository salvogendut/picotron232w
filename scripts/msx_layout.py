#!/usr/bin/env python3
"""Place the PICOTRON/232/W MSX cartridge and export a routing DSN, or import a routed SES.

Run with KiCad's pcbnew Python (e.g. flatpak run --command=python3 org.kicad.kicad).
Reads only files written by msx_design.py and the exported netlist; never touches hardware/board.

  msx_layout.py              place parts, draw outline/legends, export docs/msx/review/unrouted.dsn
  msx_layout.py routed.ses   import the route and add the ground planes
  msx_layout.py finish drc.rpt   solid-bond GND pads the report lists as starved thermals
"""
import json, sys
from pathlib import Path
import xml.etree.ElementTree as ET
import pcbnew as p

ROOT = Path(__file__).resolve().parents[1]
HW, DOC, NAME = ROOT / 'hardware/msx', ROOT / 'docs/msx', 'PICOTRON-232-W-MSX'
OX, OY = 100.0, 150.0                   # edge-connector centre
_placed = json.loads((ROOT / 'hardware/msx/placement.json').read_text())
T = _placed['_board_top']               # body top edge at OY - T
PICO = (_placed['A1'][0] - OX, _placed['A1'][1] - OY)   # Pico W pad 1 (rotated 90)
POWER_NETS = ('SLOT_5V', 'SLOT_FEED', 'PICO_VSYS', '+3V3_IO')
M = p.FromMM
def V(x, y): return p.VECTOR2I(M(round(x, 6)), M(round(y, 6)))
def R(x, y): return (OX + x, OY + y)

# Cartridge outline after the MSXhdmi_tn20k board (101.6 mm wide, 65.0 mm tab, lower-left
# relief), with a taller body and the PICOTRON antenna recess on the right edge.
px, py = PICO
NOTCH_X = px + 40.33
OUTLINE = [R(-32.512, 4.445), R(32.512, 4.445), R(32.512, -5.715), R(46.355, -5.715),
           R(46.355, py - 1.89), R(NOTCH_X, py - 1.89), R(NOTCH_X, py - 15.89), R(46.355, py - 15.89),
           R(46.355, -T), R(-55.245, -T), R(-55.245, -18.415), R(-45.085, -18.415),
           R(-45.085, -5.715), R(-32.512, -5.715)]
HOLES = [R(-28.1, -16.6), R(28.1, -11.5)]
board_path = HW / (NAME + '.kicad_pcb')
pro = HW / (NAME + '.kicad_pro'); saved = pro.read_bytes()

ROUTE_CLEARANCE = .25   # routed at 0.25 mm so Freerouting's rounding still clears the 0.20 mm rule
def settings(board, clearance=.2):
    t = p.TITLE_BLOCK(); t.SetTitle('PICOTRON/232/W MSX by salvogendut 2026')
    t.SetRevision('0.1'); t.SetDate('2026-12-23'); t.SetCompany('salvogendut'); board.SetTitleBlock(t)
    ds = board.GetDesignSettings(); nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(M(clearance)); nc.SetTrackWidth(M(.3)); nc.SetViaDiameter(M(.7)); nc.SetViaDrill(M(.35))
    ds.SetBoardThickness(M(1.6))

def text(board, value, x, y, size=.9, layer=p.F_SilkS, angle=0, thick=.12):
    t = p.PCB_TEXT(board); t.SetText(value); t.SetPosition(V(x, y))
    t.SetTextSize(V(size, size)); t.SetTextThickness(M(thick)); t.SetLayer(layer)
    t.SetTextAngle(p.EDA_ANGLE(angle, p.DEGREES_T))
    if layer == p.B_SilkS: t.SetMirrored(True)
    board.Add(t)

def rule_area(board, name, pts, tracks=True, vias=True, fills=True, layers=(p.F_Cu, p.B_Cu)):
    z = p.ZONE(board); z.SetZoneName(name); z.SetIsRuleArea(True)
    ls = p.LSET()
    for l in layers: ls.AddLayer(l)
    z.SetLayerSet(ls); z.SetDoNotAllowTracks(tracks); z.SetDoNotAllowVias(vias)
    z.SetDoNotAllowZoneFills(fills); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    po = z.Outline(); po.NewOutline()
    for x, y in pts: po.Append(M(x), M(y))
    board.Add(z)

def ground_planes(board):
    for layer in (p.F_Cu, p.B_Cu):
        z = p.ZONE(board); z.SetLayer(layer); z.SetNet(board.FindNet('/GND'))
        z.SetLocalClearance(M(.25)); z.SetMinThickness(M(.2))
        z.SetThermalReliefGap(M(.25)); z.SetThermalReliefSpokeWidth(M(.35))
        z.SetPadConnection(p.ZONE_CONNECTION_THERMAL)
        po = z.Outline(); po.NewOutline()
        for x, y in OUTLINE: po.Append(M(x), M(y))
        board.Add(z)
    filler = p.ZONE_FILLER(board); filler.Fill(board.Zones())

if len(sys.argv) > 2 and sys.argv[1] == 'finish':
    # Bond GND pads whose thermal spokes land on isolated islands (as route_finish.py does
    # for the CPC board): read their positions from a kicad-cli DRC report, then refill.
    import re
    board = p.LoadBoard(str(board_path)); fixed = 0
    report = Path(sys.argv[2]).read_text().split('\n[')
    spots = [tuple(map(float, m)) for item in report if item.startswith('starved_thermal')
             for m in re.findall(r'@\(([-\d.]+) mm, ([-\d.]+) mm\): PTH pad', item)]
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            x, y = p.ToMM(pad.GetPosition().x), p.ToMM(pad.GetPosition().y)
            if pad.GetNetname() == '/GND' and any(abs(x - a) < .01 and abs(y - b) < .01 for a, b in spots):
                pad.SetLocalZoneConnection(p.ZONE_CONNECTION_FULL); fixed += 1
    p.ZONE_FILLER(board).Fill(board.Zones())
    p.SaveBoard(str(board_path), board); pro.write_bytes(saved)
    print('Solid-bonded', fixed, 'GND pads; zones refilled.'); sys.exit(0)

if len(sys.argv) > 1:
    board = p.LoadBoard(str(board_path)); settings(board)
    board.GetDesignSettings().m_NetSettings.GetNetClassByName('Power').SetClearance(M(.2))
    assert p.ImportSpecctraSES(board, sys.argv[1])
    for tr in board.GetTracks():
        if not isinstance(tr, p.PCB_VIA) and tr.GetWidth() < M(.2): tr.SetWidth(M(.2))
    ground_planes(board)
    p.SaveBoard(str(board_path), board); pro.write_bytes(saved)
    print('Imported MSX route; ground planes added and filled.'); sys.exit(0)

components = json.loads((HW / 'component-manifest.json').read_text())
positions = json.loads((HW / 'placement.json').read_text())
board = p.BOARD(); board.SetCopperLayerCount(2); settings(board, ROUTE_CLEARANCE)
root = ET.parse(DOC / 'review/netlist.xml').getroot(); pinmap = {}
for el in root.findall('./nets/net'):
    net = p.NETINFO_ITEM(board, el.attrib['name']); board.Add(net)
    for nd in el.findall('node'): pinmap[nd.attrib['ref'], nd.attrib['pin']] = net
power = p.NETCLASS('Power'); power.SetClearance(M(ROUTE_CLEARANCE)); power.SetTrackWidth(M(.65))
power.SetViaDiameter(M(.7)); power.SetViaDrill(M(.35))
board.GetDesignSettings().m_NetSettings.SetNetclass('Power', power)
for name in POWER_NETS:
    net = board.FindNet('/' + name); assert net, name
    net.SetNetClass(power)
    board.GetDesignSettings().m_NetSettings.SetNetclassPatternAssignment('/' + name, 'Power')
lib = str(HW / 'lib/PICOTRON.pretty')
SHORT = {'U1': '74LVC245 DATA', 'U2': '74LVC245 ADDR', 'U3': '74LVC244 CTRL', 'U4': '74HCT32',
         'U5': 'MAX3232', 'U6': 'SST39SF010A UNAPI ROM (OPTIONAL)', 'D1': '1N5819', 'D2': 'PWR',
         'D3': 'TX', 'D4': 'RX', 'D5': 'WI-FI', 'JP1': 'SLOT PWR', 'JP2': 'ROM WR', 'SW1': 'RESET',
         'Q1': '/WAIT', 'Q2': 'LED'}
for c in components:
    if not c['foot']: continue
    name = c['foot'].split(':')[1]
    f = p.FootprintLoad(lib, name); assert f, name
    f.SetReference(c['ref']); f.SetValue(c['value']); f.SetFPID(p.LIB_ID('PICOTRON', name))
    x, y, angle = positions[c['ref']]; f.SetPosition(V(x, y)); f.SetOrientationDegrees(angle)
    if c['ref'] == 'A1':
        for item in f.GraphicalItems():
            if item.GetLayer() == p.F_SilkS: item.SetLayer(p.F_Fab)
    for pad in f.Pads():
        if (c['ref'], pad.GetNumber()) in pinmap: pad.SetNet(pinmap[c['ref'], pad.GetNumber()])
    board.Add(f)
# Hierarchical paths: '/<root sheet uuid>/<symbol uuid>' as in board_layout.py.
sch = (HW / (NAME + '.kicad_sch')).read_text()
rootid = sch.split('(uuid ', 1)[1].split(')', 1)[0].strip().strip('"')
for f in board.GetFootprints():
    c = next(c for c in components if c['ref'] == f.GetReference())
    f.SetPath(p.KIID_PATH('/' + rootid + '/' + c['uuid']))
for i, (x, y) in enumerate(HOLES, 1):
    h = p.FootprintLoad(lib, 'MountingHole_4.9mm_NPTH'); h.SetReference('H%d' % i)
    h.SetPosition(V(x, y)); board.Add(h)
for a, b in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
    sh = p.PCB_SHAPE(board); sh.SetShape(p.SHAPE_T_SEGMENT); sh.SetLayer(p.Edge_Cuts); sh.SetWidth(M(.05))
    sh.SetStart(V(*a)); sh.SetEnd(V(*b)); board.Add(sh)
# Antenna: nothing on any copper layer under or beside the Pico W antenna end.
rule_area(board, 'Pico W antenna / no copper, tracks or vias',
          [R(NOTCH_X - .3, py - 15.59), R(46.355, py - 15.59), R(46.355, py - 2.19), R(NOTCH_X - .3, py - 2.19)])
# 0.35 mm track/via keepout inside every outline edge (except the contact edge) so the
# autorouter honours the 0.30 mm copper-to-edge rule.
for (ax, ay), (bx, by) in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
    if ay == by == OY + 4.445: continue
    k = .35
    if ax == bx: pts = [(ax - k, min(ay, by) - k), (ax + k, min(ay, by) - k), (ax + k, max(ay, by) + k), (ax - k, max(ay, by) + k)]
    else: pts = [(min(ax, bx) - k, ay - k), (max(ax, bx) + k, ay - k), (max(ax, bx) + k, ay + k), (min(ax, bx) - k, ay + k)]
    rule_area(board, 'Edge clearance', pts, fills=False)
# Gold fingers: no copper pour or vias on the tab, no tracks across the contact area.
rule_area(board, 'Edge fingers / no pour or vias', [R(-32.512, -3.6), R(32.512, -3.6), R(32.512, 4.445), R(-32.512, 4.445)],
          tracks=False)
# Tracks may not pass between fingers: finger_guard() checks this after routing.

for f in board.GetFootprints():
    ref = f.GetReference()
    f.Value().SetVisible(False)
    if ref.startswith(('TP', 'H', 'D', 'JP')) and ref != 'D1' or ref in ('A1', 'J1', 'J2', 'R1', 'R2', 'R3') \
            or ref in ('C1', 'C3', 'C4', 'C5', 'C6', 'C7', 'C8', 'C9', 'C10', 'C11', 'C12'):
        f.Reference().SetVisible(False); continue
    f.Reference().SetTextSize(V(.8, .8)); f.Reference().SetTextThickness(M(.12))
    if ref.startswith('U'):
        f.Reference().SetVisible(False)
        lab = p.PCB_TEXT(f); f.Add(lab); lab.SetText(ref + ' ' + SHORT[ref]); lab.SetLayer(p.F_SilkS)
        lab.SetTextSize(V(.8, .8)); lab.SetTextThickness(M(.12))
        lab.SetPosition(f.GetBoundingBox(False).Centre())
        lab.SetTextAngle(p.EDA_ANGLE(90 if round(f.GetOrientationDegrees()) % 180 == 0 else 0, p.DEGREES_T))
# Contact names above the fingers (front = even contacts, back = odd), MSXhdmi style.
names = {2: '/CS2', 4: 'SLT', 6: 'RFSH', 8: 'INT', 10: 'BDIR', 12: 'MRQ', 14: 'RD', 16: '', 18: 'A15',
         20: 'A10', 22: 'A6', 24: 'A8', 26: 'A13', 28: 'A0', 30: 'A2', 32: 'A4', 34: 'D0', 36: 'D2',
         38: 'D4', 40: 'D6', 42: 'CLK', 44: 'SW', 46: 'SW', 48: '+12', 50: '-12',
         1: '/CS1', 3: 'C12', 5: '', 7: 'WAIT', 9: 'M1', 11: 'IORQ', 13: 'WR', 15: 'RST', 17: 'A9',
         19: 'A11', 21: 'A7', 23: 'A12', 25: 'A14', 27: 'A1', 29: 'A3', 31: 'A5', 33: 'D1', 35: 'D3',
         37: 'D5', 39: 'D7', 41: 'GND', 43: 'GND', 45: '+5V', 47: '+5V', 49: 'SND'}
for n, label in names.items():
    if not label: continue
    x = 30.48 - 2.54 * ((n - 1) // 2)
    t = p.PCB_TEXT(board); t.SetText(label); t.SetTextSize(V(.8, .8)); t.SetTextThickness(M(.12))
    back = n % 2 == 1
    t.SetLayer(p.B_SilkS if back else p.F_SilkS); t.SetMirrored(back)
    t.SetTextAngle(p.EDA_ANGLE(90, p.DEGREES_T))
    t.SetHorizJustify(p.GR_TEXT_H_ALIGN_RIGHT if back else p.GR_TEXT_H_ALIGN_LEFT)
    t.SetPosition(V(*R(x, -6.3))); board.Add(t)
text(board, 'PICOTRON/232/W MSX', *R(0, -15.2), 1.4, thick=.22)
text(board, 'design study 0.1 - Wi-Fi UNAPI + RS232', *R(0, -12.9), .8)
for x, label in [(-27.94, 'WIFI'), (-22.86, 'RX'), (-17.78, 'TX'), (-12.7, 'PWR')]:
    text(board, label, *R(x, -76.0), .8)
text(board, 'JP2 ROM WE', *R(25.9, -17.78), .8)
text(board, 'R3 R1 R2', *R(32.4, -51.4), .8)
text(board, 'C1', *R(-47.4, -21.0), .8)
text(board, 'JP1 SLOT PWR', *R(-50.4, -45.4), .8)
text(board, 'PICOTRON/232/W MSX by salvogendut 2026', *R(-24.0, -44.2), .9, p.B_SilkS)
text(board, 'I/O 06h/07h ESP UNAPI - F2h - 80h..87h 16550', *R(-24.0, -46.6), .8, p.B_SilkS)
text(board, 'JP2 fitted = UNAPI flash writable', *R(-24.0, -49.0), .8, p.B_SilkS)
(HW / (NAME + '.kicad_dru')).write_text('(version 1)\n'
    '(rule "MSX gold fingers reach the board edge"\n'
    '  (condition "A.Parent == \'J1\'")\n  (constraint edge_clearance (min 0mm)))\n')
p.SaveBoard(str(board_path), board); pro.write_bytes(saved)
assert p.ExportSpecctraDSN(board, str(DOC / 'review/unrouted.dsn'))
dsn = DOC / 'review/unrouted.dsn'   # keep the checked-in file free of local paths
dsn.write_text(dsn.read_text().replace('(pcb ' + str(dsn), '(pcb unrouted.dsn', 1))
bb = board.GetBoardEdgesBoundingBox()
print('Placed MSX cartridge:', len(list(board.GetFootprints())), 'footprints;',
      round(p.ToMM(bb.GetWidth()), 2), 'x', round(p.ToMM(bb.GetHeight()), 2), 'mm')
