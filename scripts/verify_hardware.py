#!/usr/bin/env python3
"""Independent PICOTRON/232/W Pico W connector, package, isolation and assembly checks.

Uses exported KiCad XML and native PCB, never imports the circuit generator.
Package pin functions follow the primary datasheets linked in docs/hardware.
"""
from pathlib import Path
import csv, json, itertools, xml.etree.ElementTree as ET
from sexpr import parse, node, nodes
ROOT=Path(__file__).resolve().parents[1]
xml=ET.parse(ROOT/'docs/hardware/review/netlist.xml').getroot()
pins={};members={}
for net in xml.findall('./nets/net'):
    name=net.attrib['name'].removeprefix('/')
    members[name]=set()
    for p in net.findall('node'):
        k=(p.attrib['ref'],p.attrib['pin']);pins[k]=name;members[name].add(k)
checks=0
def expect(ref,pin,net):
    global checks
    actual=pins[ref,str(pin)]
    assert actual==net,(ref,pin,net,actual)
    checks+=1
def nc(ref,pin):
    global checks
    n=pins[ref,str(pin)]
    assert n.startswith('unconnected-') and len(members[n])==1,(ref,pin,n)
    checks+=1
# Independent complete host contact intent, including both grounds and NCs.
used={2:'GND',8:'A10',13:'A5',18:'A0',19:'D7',20:'D6',21:'D5',22:'D4',23:'D3',24:'D2',25:'D1',26:'D0',
      27:'CPC_5V',29:'M1_n',31:'IORQ_n',32:'RD_n',33:'WR_n',39:'READY',41:'CPC_RESET_n',49:'GND',50:'CLK'}
rows=list(csv.DictReader((ROOT/'docs/cpc-mx4-pinout.csv').open()))
assert len(rows)==50
for row in rows:
    edge=int(row['CPC edge contact']);mx=int(row['MX4 pad']);assert mx==51-edge
    for ref,p in [('J1',edge),('J4',mx)]:
        expect(ref,p,used[edge]) if edge in used else nc(ref,p)
# Actual Pico header pins, GPIO grouping and all grounds/supplies.
gpio={0:1,1:2,2:4,3:5,4:6,5:7,6:9,7:10,8:11,9:12,10:14,11:15,12:16,13:17,14:19,15:20,
      16:21,17:22,18:24,19:25,20:26,21:27,22:29,26:31,27:32,28:34}
intent={0:'PICO_TX',1:'PICO_RX',**{i+2:'PD'+str(i) for i in range(8)},10:'BUS_DIR',11:'BUS_DISABLE',
        12:'A0_3V3',13:'A5_3V3',14:'A10_3V3',15:'M1_3V3_n',16:'IORQ_3V3_n',17:'RD_3V3_n',
        18:'WR_3V3_n',19:'RESET_3V3_n',20:'CLK_3V3',21:'READY_3V3',22:'WAIT_EN_n',26:'GP26',27:'GP27',28:'GP28'}
for g,p in gpio.items():expect('A1',p,intent[g])
for p in (3,8,13,18,23,28,33,38):expect('A1',p,'GND')
expect('A1',30,'PICO_RUN');expect('A1',39,'PICO_VSYS')
expect('A1',36,'+3V3_IO')
for p in (35,37,40):nc('A1',p)
for i in range(8):
    expect('U1',2+i,'PD'+str(i));expect('U1',18-i,'BD'+str(i))
    expect('RN1',i+1,'BD'+str(i));expect('RN1',16-i,'D'+str(i))
for p,n in {1:'BUS_DIR',19:'BUS_DISABLE',10:'GND',20:'+3V3_IO'}.items():expect('U1',p,n)
# Datasheet channel pin pairs, listed independently of the schematic generator.
for ref,channels in {
 'U2':[(2,18,'A0','A0_3V3'),(4,16,'A5','A5_3V3'),(6,14,'A10','A10_3V3'),(8,12,'M1_n','M1_3V3_n'),
       (11,9,'IORQ_n','IORQ_3V3_n'),(13,7,'RD_n','RD_3V3_n'),(15,5,'WR_n','WR_3V3_n'),(17,3,'CPC_RESET_n','RESET_3V3_n')],
 'U3':[(2,18,'CLK','CLK_3V3'),(4,16,'READY','READY_3V3'),(6,14,'PICO_TX','RS_TX'),(8,12,'RS_RX','PICO_RX')]
}.items():
    for a,y,ni,no in channels:expect(ref,a,ni);expect(ref,y,no)
    for p in (1,10):expect(ref,p,'GND')
    expect(ref,19,'GND' if ref=='U2' else 'WAIT_EN_n')
    expect(ref,20,'+3V3_IO')
# No untranslated host voltage on any Pico GPIO.
for p in gpio.values():assert pins['A1',str(p)] not in set(used.values())
for ref,pair in {'R3':('WAIT_EN_n','+3V3_IO'), 'R4':('BUS_DISABLE','+3V3_IO'),
                 'R5':('BUS_DIR','GND'),'R6':('CPC_RESET_n','CPC_5V'),
                 'R7':('M1_n','GND'),'R17':('PICO_TX','+3V3_IO')}.items():
    for p,n in enumerate(pair,1):expect(ref,p,n)
# Bank-2 low-or-Z topology: no software-controlled data can drive READY high.
for pin in (11,13,15,17): expect('U3',pin,'GND')
expect('U3',9,'READY')
for pin in (7,5,3): nc('U3',pin)
assert members['WAIT_EN_n']=={('A1','29'),('U3','19'),('R3','1'),('TP3','1')}
assert members['READY']=={('J1','39'),('J4','12'),('U3','4'),('U3','9'),('TP4','1')}
# Worst-case 10k pullup (+5%) against a 50k reset pulldown, at 3.0V,
# including 5uA LVC and 1uA GPIO input leakage: still above LVC VIH=2.0V.
assert (3.0/10500-6e-6)/(1/10500+1/50000)>2.0
for p,n in {1:'GND',2:'GP26',3:'GP27',4:'GP28'}.items():expect('J6',p,n)
for p,n in {1:'C1_PLUS',2:'VPLUS',3:'C1_MINUS',4:'C2_PLUS',5:'C2_MINUS',6:'VMINUS',10:'GND',11:'RS_TX',12:'RS_RX',13:'RS232_RX',14:'RS232_TX',15:'GND',16:'+3V3_IO'}.items():expect('U4',p,n)
for p,n in {0:'GND',2:'RS232_TX',3:'RS232_RX',5:'GND'}.items():expect('J2',p,n)
for ref,anode,cathode in [('D1','HOST_FEED','PICO_VSYS'),('D2','EXT_5V','PICO_VSYS')]:
    expect(ref,1,cathode);expect(ref,2,anode)
expect('JP3',1,'CPC_5V');expect('JP3',2,'HOST_FEED')
for ref,rail in [('C1','PICO_VSYS'),('C2','+3V3_IO')]:
    expect(ref,1,rail);expect(ref,2,'GND')
for ref in ('C8','C9','C10','C11'):
    expect(ref,1,'+3V3_IO');expect(ref,2,'GND')
# Only the Pico W's 3V3 output is a declared power source on the carrier rail.
rail_nodes=[n for net in xml.findall('./nets/net') if net.attrib['name']=='/+3V3_IO' for n in net.findall('node')]
assert {(n.attrib['ref'],n.attrib['pin']) for n in rail_nodes if n.attrib.get('pintype')=='power_out'}=={('A1','36')}
for ref,aa,bb in [('C4','C1_PLUS','C1_MINUS'),('C5','C2_PLUS','C2_MINUS'),('C6','VPLUS','GND'),('C7','VMINUS','GND')]:
    expect(ref,1,aa);expect(ref,2,bb)
# PJ-002A primary drawing: 1 center, 2 sleeve, 3 normally-closed sleeve switch.
expect('J5',1,'EXT_5V');expect('J5',2,'GND');nc('J5',3)
# The LEDs draw current from U3 buffer outputs, not Pico TX or ESP strap pins.
for ref,res,anode,cathode in [('D5','R18','LED_PWR_A','GND'),('D6','R27','LED_TX_A','RS_TX'),('D7','R28','LED_RX_A','PICO_RX')]:
    expect(ref,1,cathode);expect(ref,2,anode)
    expect(res,1,'+3V3_IO');expect(res,2,anode)
assert members['PICO_TX']=={('A1','1'),('U3','6'),('R17','1')}
assert members['RS_TX']=={('U3','14'),('U4','11'),('D6','1')}
assert members['RS_RX']=={('U4','12'),('U3','8')}
assert members['PICO_RX']=={('U3','12'),('A1','2'),('D7','1')}
# Compare every manifest label to actual XML to catch accidentally joined labels.
for c in json.loads((ROOT/'hardware/board/component-manifest.json').read_text()):
    if c['ref'].startswith('#'):continue  # Virtual power flags are absent from the PCB netlist.
    for p,n in c['nets'].items():expect(c['ref'],p,n)
# Check all native pad nets (including duplicate switch/DB9 shield pads).
b=parse((ROOT/'hardware/board/PICOTRON-232-W.kicad_pcb').read_text());pads=0
ics={}
for f in nodes(b,'footprint'):
    ref=next(p[2] for p in nodes(f,'property') if p[1]=='Reference')
    if ref=='J5':
        assert f[1]=='PICOTRON:BarrelJack_CUI_PJ-002A_Horizontal'
        # Independent manufacturer dimensions, local to the original J5 origin.
        for pin,xy,slot,copper in [('1',(0,0),(3.5,1),(4.5,2)),
                                  ('2',(0,6),(3,1),(4,2)),
                                  ('3',(4.7,3),(1,3),(2,4))]:
            pad=next(p for p in nodes(f,'pad') if p[1]==pin)
            assert tuple(map(float,node(pad,'at')[1:3]))==xy
            assert node(pad,'drill')[1]=='oval'
            assert tuple(map(float,node(pad,'drill')[2:4]))==slot
            assert tuple(map(float,node(pad,'size')[1:3]))==copper
            assert float(node(pad,'at')[3])%360==270
            assert pad[3]==('rect' if pin=='1' else 'oval')
        assert tuple(map(float,node(f,'at')[1:3]))==(64.3,120)
    if ref.startswith('U'):ics[ref]=next(v[2] for v in nodes(f,'property') if v[1]=='Value')
    for p in nodes(f,'pad'):
        assert p[2] in ('thru_hole','np_thru_hole'),(ref,p[1],p[2])
        if p[2]=='np_thru_hole':continue
        actual=node(p,'net')[1].removeprefix('/')
        assert actual==pins[ref,str(p[1])],(ref,p[1],actual,pins[ref,str(p[1])]);pads+=1
assert ics=={'U1':'SN74LVC245AN','U2':'SN74LVC244AN','U3':'SN74LVC244AN','U4':'MAX3232EPE+'}
assert len(nodes(b,'footprint'))==41
refs={next(v[2] for v in nodes(f,'property') if v[1]=='Reference') for f in nodes(b,'footprint')}
assert not refs & {'U5','Q1','R1','R2','A2','A3','J3','D3','D4','JP1','JP2','JP4','SW1','SW2'}
# Antenna cutout / keepout in physical carrier coordinates, independent of generator.
outline=[item for item in nodes(b,'gr_line') if node(item,'layer')[1]=='Edge.Cuts']
actual={tuple(map(float,node(item,side)[1:3])) for item in outline for side in ('start','end')}
assert actual=={(50,50),(160,50),(160,72.11),(149.63,72.11),(149.63,86.11),(160,86.11),(160,150),(50,150)}
ko=next(z for z in nodes(b,'zone') if node(z,'name') and node(z,'name')[1].startswith('Pico W antenna'))
for kind in ('tracks','vias','copperpour'): assert node(node(ko,'keepout'),kind)[1]=='not_allowed'
assert set(node(ko,'layers')[1:])=={'F.Cu','B.Cu'}
# Exact 10k pulls underpin the boot-state calculation above.
values={c.attrib['ref']:c.findtext('value') for c in xml.findall('./components/comp')}
for ref in ('R3','R4','R17'): assert values[ref]=='10k'
assert values['RN1']=='8x33R / 4116R-1-330LF'
assert values['J5']=='PJ-002A / 5V CENTER +'
print(f'PASS: 100 host contacts, {checks} independent/manifest pin assertions, {pads} native THT pads; four ICs, 41 footprints.')
print('PASS: eight isolated 33-ohm pairs; Pico physical 36 powers IO, 39 receives diode-OR feeds, 40 is NC.')
print('PASS: U3 hard-grounded WAIT data, active-low bank enable, boot pullup margin, low/Z topology and READY sense.')
print('PASS: fixed DB9 UART, three LED polarities/resistors, jack polarity, 110 x 100 mm outline and 14 mm antenna recess.')
print('PASS: PJ-002A pad positions, three plated-slot dimensions/orientations and 0.5 mm copper margins.')
print('Static checks only. CPC timing, radio/PIO coexistence, supply sequencing and fault release remain unvalidated.')
