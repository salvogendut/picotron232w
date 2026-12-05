#!/usr/bin/env python3
"""Expand a KiCad SVG for module overhangs, label pads, and draw exported CAM.

Run after the documented native assembly SVG and fabrication exports.
Requires gerbonara 1.6.3 for the two copper/drill SVGs.
"""
from pathlib import Path
from gerbonara import LayerStack
ROOT=Path(__file__).resolve().parents[1];DOC=ROOT/'docs/hardware'
from assembly_review import annotate
annotate(ROOT/'hardware/board/PICOTRON-232-W.kicad_pcb', ROOT/'docs/hardware', 110, (-12, -7, 134, 124))

stack=LayerStack.open(ROOT/'fabrication/v1.0')
for side in ('top','bottom'):
    s=str(stack.to_svg(side_re=side+'|mechanical',margin=2,colors={side+' copper':'#b88738','mechanical outline':'#111111','drill pth':'white','drill npth':'white'}))
    at=s.index('>',s.index('<svg'))+1
    s=s[:at]+'<rect x="-1000" y="-1000" width="2000" height="2000" fill="white"/>'+s[at:]
    (DOC/'review'/('cam-'+side+'.svg')).write_text('\n'.join(x.rstrip() for x in s.splitlines())+'\n')
print('Expanded assembly SVG with physical pad numbers; exported top/bottom copper/drill review views.')
