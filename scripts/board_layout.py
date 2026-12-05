#!/usr/bin/env python3
"""Place PICOTRON/232/W, export routing DSN, or import a routed SES.

Run with KiCad's pcbnew Python module. Never writes an earlier revision.
"""
import sys
import xml.etree.ElementTree as ET
import pcbnew as p
from board_design import HW, DOC, NAME, ROOTID, components, positions, POWER_NETS

M = p.FromMM
def V(x, y):
    return p.VECTOR2I(M(round(x, 6)), M(round(y, 6)))

OUTLINE = [(50, 50), (160, 50), (160, 72.11), (149.63, 72.11),
           (149.63, 86.11), (160, 86.11), (160, 150), (50, 150)]
pro = HW / (NAME + '.kicad_pro')
saved = pro.read_bytes()
board_path = HW / (NAME + '.kicad_pcb')

def settings(board):
    title=p.TITLE_BLOCK();title.SetTitle('PICOTRON/232/W by salvogendut 2026')
    title.SetRev('1.0');title.SetDate('2026-12-05');title.SetCompany('salvogendut')
    board.SetTitleBlock(title)
    nc = board.GetDesignSettings().m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(M(.2)); nc.SetTrackWidth(M(.3))
    nc.SetViaDiameter(M(.7)); nc.SetViaDrill(M(.35))
    board.GetDesignSettings().SetBoardThickness(M(1.6))

def text(board, value, x, y, size=.9, layer=p.F_SilkS):
    t = p.PCB_TEXT(board); t.SetText(value); t.SetPosition(V(x, y))
    t.SetTextSize(V(size, size)); t.SetTextThickness(M(.12)); t.SetLayer(layer)
    if layer == p.B_SilkS: t.SetMirrored(True)
    board.Add(t)

def legends(board):
    display = {'U1':'74LVC245AN', 'U2':'74LVC244AN', 'U3':'74LVC244AN',
               'U4':'MAX3232EPE+', 'RN1':'8x33R ISO', 'D5':'PWR', 'D6':'TX', 'D7':'RX'}
    for f in board.GetFootprints():
        ref = f.GetReference()
        x, y = p.ToMM(f.GetPosition().x), p.ToMM(f.GetPosition().y)
        angle = f.GetOrientationDegrees()
        value = display.get(ref, f.GetValue().split(' / ')[0])
        if ref.startswith('C'):
            value = {'100uF':'100u/10V','100nF':'100n','220nF':'220n'}[value]
        if ref.startswith(('U','RN')):
            xx, yy, aa = x + 3.81, y + (8.89 if ref in ('U4','RN1') else 11.43), 90
        elif ref.startswith('R'):
            xx, yy, aa = (x + 3.81, y - 2.0, 0) if angle == 0 else (x + 2.2, y - 3.81, 90)
        elif ref.startswith('C'):
            xx, yy, aa = (x + 2.5, y - 2.8, 0) if angle == 0 else (x - 2.5, y - 2.5, 90)
        elif ref in ('D1','D2'):
            xx, yy, aa = x + 5.08, y - 2.2, 0
        elif ref in ('D5','D6','D7'):
            xx, yy, aa = x + 1.27, y - 3.1, 0
        else:
            f.Reference().SetVisible(False); f.Value().SetVisible(False)
            continue
        if ref == 'C1': xx, yy, aa = 98, 72, 0
        if ref == 'C2': xx, yy, aa = 136.5, 65, 0
        t = p.PCB_TEXT(f); f.Add(t); t.SetText('${REFERENCE} ' + value)
        t.SetPosition(V(xx, yy)); t.SetTextSize(V(.8, .8)); t.SetTextThickness(M(.12))
        t.SetLayer(p.F_SilkS); t.SetTextAngle(p.EDA_ANGLE(aa, p.DEGREES_T)); t.SetKeepUpright(True)
        f.Reference().SetVisible(False); f.Value().SetVisible(False)

if len(sys.argv) > 1:
    board = p.LoadBoard(str(board_path)); settings(board)
    assert p.ImportSpecctraSES(board, sys.argv[1])
    for track in board.GetTracks():
        if not isinstance(track, p.PCB_VIA) and track.GetWidth() < M(.2):
            track.SetWidth(M(.2))
    for layer in (p.F_Cu, p.B_Cu):
        z = p.ZONE(board); z.SetLayer(layer); z.SetNet(board.FindNet('/GND'))
        z.SetLocalClearance(M(.25)); z.SetMinThickness(M(.2))
        z.SetThermalReliefGap(M(.25)); z.SetThermalReliefSpokeWidth(M(.35))
        z.SetPadConnection(p.ZONE_CONNECTION_THERMAL)
        po = z.Outline(); po.NewOutline()
        for x, y in OUTLINE: po.Append(M(x), M(y))
        board.Add(z)
    p.SaveBoard(str(board_path), board); pro.write_bytes(saved)
    print('Imported PICOTRON/232/W route; added ground planes and minimum widths.')
    sys.exit(0)

board = p.BOARD(); board.SetCopperLayerCount(2); settings(board)
root = ET.parse(DOC / 'review/netlist.xml').getroot(); pinmap = {}
for el in root.findall('./nets/net'):
    net = p.NETINFO_ITEM(board, el.attrib['name']); board.Add(net)
    for nd in el.findall('node'): pinmap[nd.attrib['ref'], nd.attrib['pin']] = net
power = p.NETCLASS('Power'); power.SetClearance(M(.2)); power.SetTrackWidth(M(.65))
power.SetViaDiameter(M(.7)); power.SetViaDrill(M(.35))
board.GetDesignSettings().m_NetSettings.SetNetclass('Power', power)
for name in POWER_NETS:
    net = board.FindNet('/' + name); assert net, name
    net.SetNetClass(power)
    board.GetDesignSettings().m_NetSettings.SetNetclassPatternAssignment('/' + name, 'Power')
for c in components:
    if not c['foot']: continue
    name = c['foot'].split(':')[1]
    f = p.FootprintLoad(str(HW / 'lib/PICOTRON.pretty'), name); assert f, name
    f.SetReference(c['ref']); f.SetValue(c['value']); f.SetFPID(p.LIB_ID('PICOTRON', name))
    f.SetPath(p.KIID_PATH('/' + ROOTID + '/' + c['uuid']))
    x, y, angle = positions[c['ref']]; f.SetPosition(V(x, y)); f.SetOrientationDegrees(angle)
    if c['ref'] == 'A1':
        for item in f.GraphicalItems():
            if item.GetLayer() == p.F_SilkS: item.SetLayer(p.F_Fab)
    for pad in f.Pads():
        if (c['ref'], pad.GetNumber()) in pinmap: pad.SetNet(pinmap[c['ref'], pad.GetNumber()])
    board.Add(f)
for start, end in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
    sh = p.PCB_SHAPE(); sh.SetShape(p.SHAPE_T_SEGMENT); sh.SetLayer(p.Edge_Cuts); sh.SetWidth(M(.05))
    sh.SetStart(V(*start)); sh.SetEnd(V(*end)); board.Add(sh)
z = p.ZONE(board); z.SetZoneName('Pico W antenna / no copper, tracks or vias'); z.SetIsRuleArea(True)
layers = p.LSET(); layers.AddLayer(p.F_Cu); layers.AddLayer(p.B_Cu); z.SetLayerSet(layers)
z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True)
po = z.Outline(); po.NewOutline()
for x, y in ((149.33,71.81),(160,71.81),(160,86.41),(149.33,86.41)): po.Append(M(x),M(y))
board.Add(z)
legends(board)
text(board, 'PICOTRON/232/W 1.0', 105, 52, 1.0)
text(board, 'J1 CPC EDGE', 105, 63.4, .8)
text(board, 'A1 PICO W / WH', 129, 91.5, .9)
text(board, 'USB', 103, 82.5, .8)
text(board, 'SW3 RESET', 81.5, 108, .8)
text(board, 'JP3 HOST PWR', 62, 106.5, .8)
text(board, 'J5 5V ONLY / CTR +', 62, 113.3, .8)
text(board, 'J6 GP26-28', 85, 125.8, .8)
text(board, 'J4 MX4', 132, 135.7, .8)
text(board, 'J2 RS232', 142, 96.5, .8)
for ref, x in [('TP1',100),('TP2',105),('TP3',110),('TP4',115)]: text(board, ref, x, 132, .8)
for x in (57.54,62.54,67.54): text(board, '+', x, 147, .85)
text(board, 'Version 1.0 / RP2040 Pico W', 120, 93.5, .9, p.B_SilkS)
text(board, 'PICOTRON/232/W by salvogendut 2026', 105, 92, .8, p.B_SilkS)
text(board, 'PICOTRON/232/W by salvogendut 2026', 105, 125.5, .8, p.B_SilkS)
text(board, 'MX4 pad = 51 - CPC edge contact', 105, 145.5, .8, p.B_SilkS)
from rear_edge import apply as mount_rear_edge
mount_rear_edge(board)
p.SaveBoard(str(board_path), board); pro.write_bytes(saved)
assert p.ExportSpecctraDSN(board, str(DOC / 'review/unrouted.dsn'))
print('Placed PICOTRON/232/W:', len(list(board.GetFootprints())), 'footprints; 110 x 100 mm with antenna recess.')
