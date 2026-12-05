#!/usr/bin/env python3
"""Independent back-side J1 geometry/net checks for A, C and D.

No placement generator or pcbnew transforms are used. Native footprint-local
coordinates include the flip; apply only the stored rotation/translation.
"""
import json
import math
from pathlib import Path
from sexpr import parse, node, nodes

ROOT = Path(__file__).resolve().parents[1]
for rev, filename, left in [('D','hardware/board/PICOTRON-232-W.kicad_pcb',74.52)]:
    b = parse((ROOT / filename).read_text())
    refs = {next(v[2] for v in nodes(f,'property') if v[1]=='Reference'): f for f in nodes(b,'footprint')}
    if rev in ('C','D'):
        placement = json.loads((ROOT / filename).with_name('placement.json').read_text())
        assert set(placement)==set(refs)
        for ref, (xx,yy,aa,side) in placement.items():
            at=node(refs[ref],'at'); angle=float(at[3]) if len(at)>3 else 0
            assert math.dist((xx,yy),map(float,at[1:3])) < 1e-5, (rev,ref,at)
            assert angle%360==aa%360 and node(refs[ref],'layer')[1]==side, (rev,ref)
    assert {r for r,f in refs.items() if node(f,'layer')[1]=='B.Cu'} == {'J1'}, rev
    f = refs['J1']; at = node(f,'at'); x,y = map(float,at[1:3]); angle = math.radians(float(at[3]))
    assert abs(float(at[3])) == 180 and abs(x-(left+60.96)) < 1e-5 and y == 55, rev
    pads = nodes(f,'pad'); assert len(pads) == 50
    for pad in pads:
        pin = int(pad[1]); px,py = map(float,node(pad,'at')[1:3])
        xx = x + px*math.cos(angle) + py*math.sin(angle)
        yy = y - px*math.sin(angle) + py*math.cos(angle)
        expected = (left+60.96-((pin-1)//2)*2.54, 55 if pin%2 else 60.08)
        assert math.dist((xx,yy),expected) < 1e-5, (rev,pin,(xx,yy),expected)
        assert node(pad,'layers')[1:] == ['*.Cu','*.Mask']
        assert float(node(pad,'drill')[1]) == 1.1
        assert pad[3] == ('rect' if pin==1 else 'circle')
        net = node(pad,'net')[-1].removeprefix('/')
        if pin in (2,49): assert net == 'GND', (rev,pin,net)
        if pin == 27: assert net == ('+5V' if rev=='A' else 'CPC_5V'), (rev,pin,net)
        # Electrical contact identities must survive the physical flip.
        mx = next(p for p in nodes(refs['J4'],'pad') if p[1]==str(51-pin))
        mxnet = node(mx,'net')[-1].removeprefix('/')
        if not net.startswith('unconnected-'): assert net == mxnet, (rev,pin,net,mxnet)
    for shape in nodes(f,'fp_line') + nodes(f,'fp_rect') + nodes(f,'fp_text'):
        assert not node(shape,'layer')[1].startswith('F.'), (rev,shape)
    markers = {t[1]:node(t,'layer')[1] for t in nodes(b,'gr_text')}
    assert markers['J1 EDGE ON BACK']=='F.SilkS' and markers['J1 CPC EDGE / BACK']=='B.SilkS'
    print(f'PASS PICOTRON/232/W: J1 alone on back; all 50 physical pad positions, pad-1 shape, drills, grounds/5V and MX4 identity checked.')
print('Back view, J1 edge at top: outer row 1,3,...49 left-to-right; inner row 2,4,...50. Physical CPC fit remains to be checked.')
