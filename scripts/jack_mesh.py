#!/usr/bin/env python3
"""Original dimensional PJ-002A illustration; not a manufacturer STEP model.

CUI drawing: 9 x 14.4 x 11 mm body, front opening diameter 6.5 mm,
axis 6.5 mm above the PCB, centre pin diameter 2 mm, lead length 3.5 mm.
The housing contour, contacts and moulded detail are simplified.
"""
import math
from pathlib import Path
from model_mesh import Mesh
from sexpr import parse,dump,node,nodes
ROOT=Path(__file__).resolve().parents[1]
HW=ROOT/'hardware/board'
MODEL='${KIPRJMOD}/lib/models/PJ-002A-simplified.wrl'
def generate(output=None, name='PJ-002A', terminals=None):
    m=Mesh(name+': original simplified dimensional model from CUI drawing')
    # Model Y reverses footprint Y: mouth at -13.7, rear at +0.7.
    m.box(0,-1.75,5.5,9,4.9,11,'.055 .060 .065')
    pts=[]
    for y in (-13.7,-4.2):
        for ring in ('outer','inner'):
            for i in range(64):
                a=2*math.pi*i/64;c,s=math.cos(a),math.sin(a)
                r=min(4.5/max(abs(c),1e-9),(4.5 if s>=0 else 6.5)/max(abs(s),1e-9)) if ring=='outer' else 3.25
                pts.append((r*c,y,6.5+r*s))
    faces=[]
    for i in range(64):
        j=(i+1)%64
        faces.extend([(i,j,64+j,64+i),(128+i,192+i,192+j,128+j),
                      (i,128+i,128+j,j),(64+i,64+j,192+j,192+i)])
    coords=', '.join(' '.join(f'{v/2.54:.6f}' for v in p) for p in pts)
    indices=', '.join(','.join(map(str,f))+',-1' for f in faces)
    m.lines.append(f'Shape {{ appearance Appearance {{ material Material {{ diffuseColor .055 .060 .065 }} }} geometry IndexedFaceSet {{ solid FALSE coord Coordinate {{ point [{coords}] }} coordIndex [{indices}] }} }}')
    # Nickel centre contact, along the plug axis; VRML Cylinder defaults to Y.
    m.lines.append('Transform { translation 0 -3.425197 2.559055 children [ Shape { appearance Appearance { material Material { diffuseColor .72 .73 .75 specularColor .7 .7 .7 shininess .6 } } geometry Cylinder { radius .393701 height 3.543307 } } ] }')
    for x,y,dx,dy in (terminals if terminals is not None else [(0,0,.4,3.0),(0,-6,.4,2.5),(4.7,-3,2.5,.4)]):
        m.box(x,y,-1.75,dx,dy,3.5,'.72 .73 .75')
    (output or HW/'lib/models/PJ-002A-simplified.wrl').write_text('\n'.join(m.lines)+'\n')
def attach(fp):
    for model in list(nodes(fp,'model')):fp.remove(model)
    fp.append(parse(f'(model "{MODEL}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))'))
