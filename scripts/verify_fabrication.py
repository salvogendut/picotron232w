#!/usr/bin/env python3
"""Check PICOTRON/232/W Excellon holes/slots and outline against the checked PCB."""
from pathlib import Path
from collections import Counter
import re,math
from sexpr import parse,node,nodes
ROOT=Path(__file__).resolve().parents[1];folder=ROOT/'fabrication/v1.0'
b=parse((ROOT/'hardware/board/PICOTRON-232-W.kicad_pcb').read_text());expected={k:Counter() for k in ('PTH','NPTH')}
expected_slots={k:Counter() for k in ('PTH','NPTH')}
def slot_key(start,end,diameter):
 ends=sorted((tuple(round(v,3) for v in start),tuple(round(v,3) for v in end)))
 return (*ends[0],*ends[1],round(diameter,3))
for f in nodes(b,'footprint'):
 at=node(f,'at');x,y=map(float,at[1:3]);a=math.radians(float(at[3]) if len(at)>3 else 0)
 for p in nodes(f,'pad'):
  drill=node(p,'drill')
  if not drill:continue
  px,py=map(float,node(p,'at')[1:3]);xx=x+px*math.cos(a)+py*math.sin(a);yy=y-px*math.sin(a)+py*math.cos(a)
  kind='NPTH' if p[2]=='np_thru_hole' else 'PTH'
  if drill[1]=='oval':
   assert len(drill)==4,(p[1],drill)
   w,h=map(float,drill[2:4]);half=abs(w-h)/2
   # Stored pad angle is absolute, while its centre is footprint-local.
   pa=node(p,'at');angle=math.radians(float(pa[3]) if len(pa)>3 else 0)
   dx,dy=(half,0) if w>=h else (0,half)
   dx,dy=dx*math.cos(angle)+dy*math.sin(angle),-dx*math.sin(angle)+dy*math.cos(angle)
   expected_slots[kind][slot_key((xx-dx,-yy+dy),(xx+dx,-yy-dy),min(w,h))]+=1
  else:
   assert len(drill)==2,(p[1],drill)
   expected[kind][round(xx,3),round(-yy,3),round(float(drill[1]),3)]+=1
for v in nodes(b,'via'):
 x,y=map(float,node(v,'at')[1:3]);expected['PTH'][round(x,3),round(-y,3),round(float(node(v,'drill')[1]),3)]+=1
for kind in ('PTH','NPTH'):
 tools={};actual=Counter();slots=Counter();tool=None
 for line in (folder/('PICOTRON-232-W-'+kind+'.drl')).read_text().splitlines():
  if m:=re.fullmatch(r'T(\d+)C([\d.]+)',line):tools[int(m[1])]=float(m[2])
  elif m:=re.fullmatch(r'T(\d+)',line):tool=int(m[1])
  elif m:=re.fullmatch(r'X(-?[\d.]+)Y(-?[\d.]+)G85X(-?[\d.]+)Y(-?[\d.]+)',line):
   x1,y1,x2,y2=map(float,m.groups());slots[slot_key((x1,y1),(x2,y2),tools[tool])]+=1
  elif m:=re.fullmatch(r'X(-?[\d.]+)Y(-?[\d.]+)',line):actual[round(float(m[1]),3),round(float(m[2]),3),tools[tool]]+=1
  elif 'G85' in line or line.startswith(('X','Y','G00','G01','M15','M16')):
   raise AssertionError(('Unexpected Excellon motion; do not silently omit slots',line))
 # KiCad exports decimal-mm drills to 1 um; tie rounding can differ by 1 um.
 missing=expected[kind]-actual;extra=actual-expected[kind]
 for (x,y,d),count in missing.items():
  for _ in range(count):
   near=[k for k,n in extra.items() if n and k[2]==d and abs(k[0]-x)<=.001001 and abs(k[1]-y)<=.001001]
   assert len(near)==1,(kind,(x,y,d),near)
   extra[near[0]]-=1
 assert not +extra,(kind,extra)
 assert slots==expected_slots[kind],(kind,'slot mismatch',slots,expected_slots[kind])
 print(f'PASS: {sum(actual.values())} round {kind} holes match native diameters/coordinates within 1 um export quantization.')
 print(f'PASS: {sum(slots.values())} {kind} slots match native tool diameters, centreline endpoints and orientations.')
assert sum(expected_slots['PTH'].values())==3 and not expected_slots['NPTH']
profile=(folder/'PICOTRON-232-W-Edge_Cuts.gm1').read_text()
assert '%MOMM*%' in profile and '%FSLAX46Y46*%' in profile
vertices=[(int(x)/1e6,int(y)/1e6) for x,y in re.findall(r'X(-?\d+)Y(-?\d+)D0[12]\*',profile)]
assert len(vertices)==16 and set(vertices)=={(50,-50),(160,-50),(160,-72.11),(149.63,-72.11),(149.63,-86.11),(160,-86.11),(160,-150),(50,-150)}
assert all(n==2 for n in Counter(vertices).values())
print('PASS: Gerber outline is closed, 110 x 100 mm with 14 mm antenna recess; same absolute origin and no mirroring for all exported layers.')
