#!/usr/bin/env python3
"""Shared schematic drawing helpers for PICOTRON/232/W.
Run with KiCad's Python environment. Native files remain editable independently.
"""
from pathlib import Path
import re,json,uuid,copy,os,sys,math
ROOT=Path(__file__).resolve().parents[1]; HW=ROOT/'hardware/board'; NAME='PICOTRON-232-W'
LIB=Path(os.environ.get('KICAD10_SYMBOL_DIR','/var/lib/flatpak/runtime/org.kicad.kicad.Library/x86_64/stable/active/files/symbols'))
FP=Path(os.environ.get('KICAD10_FOOTPRINT_DIR',str(LIB.parent/'footprints')))
from sexpr import A,parse,dump,nodes,node
def uid(s):return str(uuid.uuid5(uuid.NAMESPACE_URL,'enhanced-rs232-cpc/revA/'+s))
def q(s):return json.dumps(str(s))
def eff(size=1.27,extra=''):return f'(effects (font (size {size} {size})) {extra})'
ROOTID=uid('sheet'); symbols={}; components=[]; extras=[]
def custom(name,pins,width=12.7):
 # pins: num, name, electrical type, side; evenly spaced each side on 2.54 grid.
 counts={s:sum(p[3]==s for p in pins) for s in ('L','R')}; seen={'L':0,'R':0}
 height=max(counts.values())*2.54/2+1.27
 body=f'(symbol {q(name+"_0_1")} (rectangle (start {-width} {height}) (end {width} {-height}) (stroke (width 0.254) (type default)) (fill (type background))))'
 pp=[]
 for num,n,ty,s in pins:
  y=round((counts[s]-1)*1.27-seen[s]*2.54,3);seen[s]+=1;x=(-1 if s=='L' else 1)*(width+5.08);angle=0 if s=='L' else 180
  pp.append(f'(pin {ty} line (at {x} {y} {angle}) (length 5.08) (name {q(n)} {eff(1.0)}) (number {q(num)} {eff(1.0)}))')
 txt=f'(symbol {q(name)} (pin_names (offset 1.016)) (in_bom yes) (on_board yes) (property "Reference" "U" (at 0 {height+5.08} 0) {eff()}) (property "Value" {q(name)} (at 0 {height+2.54} 0) {eff()}) {body} (symbol {q(name+"_1_1")} {"".join(pp)}))'
 symbols[name]=parse(txt);return name

def std(lib,name):
 key=lib+'_'+name
 tree=parse((LIB/(lib+'.kicad_sym')).read_text())
 sym=copy.deepcopy(next(x for x in nodes(tree,'symbol') if x[1]==name))
 base_name=name
 if node(sym,'extends'):
  base_name=node(sym,'extends')[1]
  base=copy.deepcopy(next(x for x in nodes(tree,'symbol') if x[1]==base_name))
  override={x[1]:x for x in nodes(sym,'property')}
  base=[override.get(x[1],x) if isinstance(x,list) and x[0]=='property' else x for x in base]
  sym=base
 sym[1]=key
 for x in nodes(sym,'symbol'):x[1]=x[1].replace(base_name+'_',key+'_',1)
 symbols[key]=sym;return key

def pins_of(sym):
 return [p for sub in nodes(sym,'symbol') for p in nodes(sub,'pin')]

def add(ref,key,val,foot,x,y,nets,angle=0):
 components.append(dict(ref=ref,key=key,value=val,foot=foot,x=x,y=y,nets={str(k):v for k,v in nets.items()},angle=angle,uuid=uid(ref)))

def note(text,x,y,size=1.4):extras.append(f'(text {q(text)} (at {x} {y} 0) {eff(size,"(justify left)")} (uuid {uid(text)}))')

edge_names={1:'SOUND',2:'GND',**{n:'A'+str(18-n) for n in range(3,19)},**{n:'D'+str(26-n) for n in range(19,27)},27:'+5V',28:'~{MREQ}',29:'~{M1}',30:'~{RFSH}',31:'~{IORQ}',32:'~{RD}',33:'~{WR}',34:'~{HALT}',35:'~{INT}',36:'~{NMI}',37:'~{BUSRQ}',38:'~{BUSAK}',39:'READY',40:'~{BUSRESET}',41:'~{RESET}',42:'~{ROMEN}',43:'ROMDIS',44:'~{RAMRD}',45:'RAMDIS',46:'CURSOR',47:'LPEN',48:'~{EXP}',49:'GND',50:'CLK4MHz'}
def schematic():
 chunks=[f'(kicad_sch (version 20250114) (generator "eeschema") (uuid {ROOTID}) (paper "A3") (title_block (title "PICOTRON/232/W by salvogendut 2026") (date "2026-12-05") (rev "1.0") (company "salvogendut"))']
 libtxt=[]
 for k,v in symbols.items():
  s=copy.deepcopy(v);s[1]='PICOTRON:'+k;libtxt.append(dump(s))
 chunks.append('(lib_symbols '+'\n'.join(libtxt)+')')
 for c in components:
  r,k,x,y=c['ref'],c['key'],c['x'],c['y'];sym=symbols[k];angle=c['angle']
  ps=pins_of(sym); maxy=max(float(node(p,'at')[2]) for p in ps)
  props=''
  for field,val,dy,hide in [('Reference',r,-maxy-7.62,False),('Value',c['value'],-maxy-5.08,False),('Footprint',c['foot'],0,True)]:
   px,py,justify=x,y+dy,''
   if k in ('Device_R','Device_C','Device_C_Polarized','Transistor_BJT_2N3904') and field in ('Reference','Value'):
    px=x+5.08;py=y+(-1.27 if field=='Reference' else 1.27);justify='(justify left)'
   props+=f'(property {q(field)} {q(val)} (at {px} {py} 0) {eff(1.27,"(hide yes)" if hide else justify)})'
  chunks.append(f'(symbol (lib_id {q("PICOTRON:"+k)}) (at {x} {y} {angle}) (unit 1) (in_bom {"no" if r.startswith("#") else "yes"}) (on_board {"no" if r.startswith("#") else "yes"}) (dnp no) (uuid {c["uuid"]}) {props} (instances (project {q(NAME)} (path {q("/"+ROOTID)} (reference {q(r)}) (unit 1)))))')
  for p in ps:
   n=str(node(p,'number')[1]);at=node(p,'at');px=x+float(at[1]);py=y-float(at[2]);a=int(at[3]);net=c['nets'].get(n)
   if net is None:
    # NC pin type must not receive a no-connect flag (it already declares NC).
    if p[1]!='no_connect':chunks.append(f'(no_connect (at {px} {py}) (uuid {uid(r+"-nc"+n)}))')
    continue
   dx,dy={0:(-5.08,0),180:(5.08,0),90:(0,5.08),270:(0,-5.08)}[a]
   ex,ey=round(px+dx,4),round(py+dy,4)
   chunks.append(f'(wire (pts (xy {px} {py}) (xy {ex} {ey})) (stroke (width 0) (type default)) (uuid {uid(r+"-w"+n)}))')
   chunks.append(f'(label {q(net)} (at {ex} {ey} 0) {eff(1.0,"(justify "+("right" if dx<0 else "left")+" bottom)")} (uuid {uid(r+"-l"+n)}))')
 chunks+=extras;chunks.append('(sheet_instances (path "/" (page "1"))) )')
 (HW/(NAME+'.kicad_sch')).write_text('\n'.join(chunks)+'\n')
 (HW/'lib'/'PICOTRON.kicad_sym').write_text('(kicad_symbol_lib (version 20250114) (generator "kicad_symbol_editor")\n'+'\n'.join(dump(s) for s in symbols.values())+'\n)\n')
 (HW/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "PICOTRON") (type "KiCad") (uri "${KIPRJMOD}/lib/PICOTRON.kicad_sym") (options "") (descr "PICOTRON/232/W symbols")))\n')
 (HW/'fp-lib-table').write_text('(fp_lib_table (version 7) (lib (name "PICOTRON") (type "KiCad") (uri "${KIPRJMOD}/lib/PICOTRON.pretty") (options "") (descr "PICOTRON/232/W footprints")))\n')
 (HW/'component-manifest.json').write_text(json.dumps(components,indent=2)+'\n')
 print('Wrote schematic:',len(components),'symbols')

if __name__=='__main__':schematic()
