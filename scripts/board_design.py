#!/usr/bin/env python3
"""Generate the independent PICOTRON/232/W Pico W prototype schematic and local libraries.

Uses local S-expression drawing helpers and checked footprints.
The checked-in KiCad files remain independently editable.
"""
import copy, json, uuid
from pathlib import Path
import schematic_helpers as d
from sexpr import A, parse, dump, nodes, node

ROOT = d.ROOT
HW = ROOT / 'hardware/board'
DOC = ROOT / 'docs/hardware'
NAME = 'PICOTRON-232-W'
HW.mkdir(parents=True, exist_ok=True)
(HW/'lib/PICOTRON.pretty').mkdir(parents=True, exist_ok=True)
(DOC/'review').mkdir(parents=True, exist_ok=True)
def uid(s): return str(uuid.uuid5(uuid.NAMESPACE_URL, 'enhanced-rs232-cpc/revD/'+s))
d.HW, d.NAME, d.uid, d.ROOTID = HW, NAME, uid, uid('sheet')
d.symbols, d.components, d.extras = {}, [], []
ROOTID = d.ROOTID
components = d.components
positions = {}
POWER_NETS=('CPC_5V','HOST_FEED','EXT_5V','PICO_VSYS','+3V3_IO')
def custom(name, names, outputs=(), powers=(), bidir=(), passive=(), width=15.24):
    pins=[]
    for n, label in names.items():
        typ = ('power_in' if n in powers else 'bidirectional' if n in bidir else
               'output' if n in outputs else 'passive' if n in passive else 'input')
        pins.append((str(n),label,typ,'L' if n <= len(names)/2 else 'R'))
    return d.custom(name,pins,width)
def add(ref,key,value,foot,x,y,nets,pcb):
    x,y=round(round(x/1.27)*1.27,4),round(round(y/1.27)*1.27,4)
    d.add(ref,key,value,'PICOTRON:'+foot if foot else '',x,y,nets)
    if foot: positions[ref]=pcb
    return ref
def note(*args): d.note(*args)
R=d.std('Device','R'); C=d.std('Device','C'); CP=d.std('Device','C_Polarized')
D=d.std('Device','D_Schottky'); LED=d.std('Device','LED')
FLAG=d.std('power','PWR_FLAG')
SW=d.std('Switch','SW_Push')
RF='R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal'
CF='C_Disc_D5.0mm_W2.5mm_P5.00mm'
def res(n,value,a,b,s,pcb): add('R'+str(n),R,value,RF,*s,{1:a,2:b},pcb)
def cap(n,value,a,b,s,pcb,polar=False,foot=None):
    add('C'+str(n),CP if polar else C,value,foot or CF,*s,{1:a,2:b},pcb)
def header(ref,labels,nets,s,pcb,foot=None):
    key=d.custom(ref+'_Header',[(str(i),v,'passive','R') for i,v in enumerate(labels,1)],7.62)
    add(ref,key,' / '.join(labels),foot or f'PinHeader_1x{len(labels):02d}_P2.54mm_Vertical',*s,nets,pcb)

# Connector numbering is preserved from the independently checked revision A.
used={2:'GND',8:'A10',13:'A5',18:'A0',**{n:'D'+str(26-n) for n in range(19,27)},
      27:'CPC_5V',29:'M1_n',31:'IORQ_n',32:'RD_n',33:'WR_n',39:'READY',
      41:'CPC_RESET_n',49:'GND',50:'CLK'}
for ref,key,x,foot,pcb in [('J1','CPC_Edge_50',38.1,'EDAC_395-050-520-201_CPC',(84.52,55,0)),
                         ('J4','MX4_50',104.14,'IDC-Header_2x25_P2.54mm_Horizontal',(145.48,153,270))]:
    d.custom(key,[(str(n),d.edge_names[n if ref=='J1' else 51-n],'passive','R') for n in range(1,51)],10.16)
    add(ref,key,'CPC EDGE' if ref=='J1' else 'MX4 / FIT ONE HOST',foot,x,101.6,
        used if ref=='J1' else {51-k:v for k,v in used.items()},pcb)

# RP2040 physical header numbers; GP12..19 form the PIO control snapshot.
pico_names={1:'GP0 / UART TX',2:'GP1 / UART RX',3:'GND',4:'GP2 / D0',5:'GP3 / D1',6:'GP4 / D2',7:'GP5 / D3',8:'GND',
 9:'GP6 / D4',10:'GP7 / D5',11:'GP8 / D6',12:'GP9 / D7',13:'GND',14:'GP10 / DIR',15:'GP11 / DISABLE',
 16:'GP12 / A0',17:'GP13 / A5',18:'GND',19:'GP14 / A10',20:'GP15 / M1_n',21:'GP16 / IORQ_n',22:'GP17 / RD_n',
 23:'GND',24:'GP18 / WR_n',25:'GP19 / RESET_n',26:'GP20 / CLK',27:'GP21 / READY',28:'GND',29:'GP22 / WAIT_EN_n',30:'RUN',
 31:'GP26',32:'GP27',33:'AGND',34:'GP28',35:'ADC_VREF',36:'3V3 OUT',37:'3V3_EN',38:'GND',39:'VSYS',40:'VBUS / USB ONLY'}
custom('Pico_W_RP2040',pico_names,outputs=(36,),powers=(3,8,13,18,23,28,33,38,39,40),
       bidir=tuple(n for n in range(1,41) if n not in (3,8,13,18,23,28,33,35,36,37,38,39,40)),width=22.86)
pico_nets={**{n:'GND' for n in (3,8,13,18,23,28,33,38)},1:'PICO_TX',2:'PICO_RX',
 **{n:'PD'+str(i) for i,n in enumerate((4,5,6,7,9,10,11,12))},14:'BUS_DIR',15:'BUS_DISABLE',
 16:'A0_3V3',17:'A5_3V3',19:'A10_3V3',20:'M1_3V3_n',21:'IORQ_3V3_n',22:'RD_3V3_n',24:'WR_3V3_n',
 25:'RESET_3V3_n',26:'CLK_3V3',27:'READY_3V3',29:'WAIT_EN_n',30:'PICO_RUN',31:'GP26',32:'GP27',34:'GP28',36:'+3V3_IO',39:'PICO_VSYS'}
for sub in nodes(d.symbols['Pico_W_RP2040'],'symbol'):
    for pin in nodes(sub,'pin'):
        if node(pin,'number')[1]=='36': pin[1]=A('power_out')
add('A1','Pico_W_RP2040','Raspberry Pi Pico W / WH','Pico_W_Socketed',224.79,85.09,pico_nets,(57,71,0))

custom('SN74LVC245AN',{1:'DIR / A to B',**{i+2:'A'+str(i) for i in range(8)},10:'GND',
 **{18-i:'B'+str(i) for i in range(8)},19:'OE_n',20:'VCC'},powers=(10,20),bidir=tuple(range(2,10))+tuple(range(11,19)))
add('U1','SN74LVC245AN','SN74LVC245AN','DIP-20_W7.62mm',321.31,57.15,{1:'BUS_DIR',10:'GND',19:'BUS_DISABLE',20:'+3V3_IO',
 **{i+2:'PD'+str(i) for i in range(8)},**{18-i:'BD'+str(i) for i in range(8)}},(92,91,0))
# One isolated DIP16 resistor array preserves all eight 33-ohm series resistors.
RN=d.std('Device','R_Pack08')
add('RN1',RN,'8x33R / 4116R-1-330LF','Bourns_4116R_1_DIP16',220.98,300.99,
    {**{i+1:'BD'+str(i) for i in range(8)},**{16-i:'D'+str(i) for i in range(8)}},(59,75,0))
# U3 bank 1 buffers CLK/READY/UART; bank 2 implements low-or-Z WAIT.
pairs=[(2,18),(4,16),(6,14),(8,12),(11,9),(13,7),(15,5),(17,3)]
bufnames={1:'1OE_n',19:'2OE_n',10:'GND',20:'VCC'}
for i,(a,y) in enumerate(pairs):bufnames[a]='A'+str(i);bufnames[y]='Y'+str(i)
custom('SN74LVC244AN',dict(sorted(bufnames.items())),outputs=tuple(y for a,y in pairs),powers=(10,20))
controls=[('A0','A0_3V3'),('A5','A5_3V3'),('A10','A10_3V3'),('M1_n','M1_3V3_n'),
          ('IORQ_n','IORQ_3V3_n'),('RD_n','RD_3V3_n'),('WR_n','WR_3V3_n'),('CPC_RESET_n','RESET_3V3_n')]
aux=[('CLK','CLK_3V3'),('READY','READY_3V3'),('PICO_TX','RS_TX'),('RS_RX','PICO_RX')]
for ref,signals,sch,pcb in [('U2',controls,(411.48,57.15),(91,100,0)),('U3',aux,(501.65,57.15),(110,100,0))]:
    nets={1:'GND',19:'GND' if ref=='U2' else 'WAIT_EN_n',10:'GND',20:'+3V3_IO'}
    for (a,y),(ni,no) in zip(pairs,signals): nets[a]=ni; nets[y]=no
    if ref=='U3':
        # Bank-2 inputs are hard grounded: pin 9 can only sink or disconnect.
        nets.update({11:'GND',13:'GND',15:'GND',17:'GND',9:'READY'})
    add(ref,'SN74LVC244AN','SN74LVC244AN','DIP-20_W7.62mm',*sch,nets,pcb)
res(3,'10k','WAIT_EN_n','+3V3_IO',(226.06,133.35),(110,128,0))
res(4,'10k','BUS_DISABLE','+3V3_IO',(175.26,133.35),(83,101,90))
res(5,'100k','BUS_DIR','GND',(175.26,160.02),(83,113,90))
res(6,'10k','CPC_RESET_n','CPC_5V',(48.26,190.5),(120,70,0))
res(7,'100k','M1_n','GND',(100.33,190.5),(120,74,0))
# Power OR-ing: removing JP3 prevents drawing card power from the CPC.
header('JP3',['CPC 5V','HOST POWER'],{1:'CPC_5V',2:'HOST_FEED'},(173.99,191.77),(57,136,90))
custom('PJ002A',{1:'CENTER +5V',2:'SLEEVE GND',3:'SWITCH / NC'},passive=(1,2,3),width=10.16)
add('J5','PJ002A','PJ-002A / 5V CENTER +','BarrelJack_CUI_PJ-002A_Horizontal',173.99,223.52,{1:'EXT_5V',2:'GND'},(64.3,151,270))
# Host and external feeds each need only one diode into Pico VSYS.
# The Pico W already includes its USB VBUS-to-VSYS Schottky diode.
for ref,a,k,sch,pcb in [('D1','HOST_FEED','PICO_VSYS',(219.71,170.18),(73,116,0)),
                     ('D2','EXT_5V','PICO_VSYS',(219.71,196.85),(73,123,0))]:
    add(ref,D,'1N5819','D_DO-41_SOD81_P10.16mm_Horizontal',*sch,{1:k,2:a},pcb)
cap(1,'100uF / 10V low ESR','PICO_VSYS','GND',(223.52,226.06),(97,68,0),True,'CP_Radial_D5.0mm_P2.00mm')
cap(2,'100uF / 10V low ESR','+3V3_IO','GND',(275.59,226.06),(145,64.5,0),True,'CP_Radial_D5.0mm_P2.00mm')
add('SW3',SW,'PICO RESET','SW_PUSH_6mm',271.78,133.35,{1:'PICO_RUN',2:'GND'},(79,101,0))
# Hold the UART buffer input high while the module GPIO is undriven.
res(17,'10k','PICO_TX','+3V3_IO',(360.68,353.06),(83,92,0))

names=['C1+','V+','C1-','C2+','C2-','V-','T2OUT','R2IN','R2OUT','T2IN','T1IN','R1OUT','R1IN','T1OUT','GND','VCC']
custom('MAX3232_DIP',{n:names[n-1] for n in range(1,17)},outputs=(7,9,12,14),powers=(15,16),passive=(1,2,3,4,5,6))
add('U4','MAX3232_DIP','MAX3232EPE+','DIP-16_W7.62mm',440.69,280.67,{1:'C1_PLUS',2:'VPLUS',3:'C1_MINUS',4:'C2_PLUS',5:'C2_MINUS',6:'VMINUS',
 10:'GND',11:'RS_TX',12:'RS_RX',13:'RS232_RX',14:'RS232_TX',15:'GND',16:'+3V3_IO'},(148,132,0))
for n,a,b,s,pcb in [(4,'C1_PLUS','C1_MINUS',(396.24,325.12),(140,131,90)),(5,'C2_PLUS','C2_MINUS',(439.42,325.12),(140,143,90)),
                    (6,'VPLUS','GND',(482.6,325.12),(159,128,0)),(7,'VMINUS','GND',(525.78,325.12),(162,146,90))]:
    cap(n,'220nF / 25V X7R',a,b,s,pcb)
d.custom('DB9_Male',[(str(n),'SHIELD' if n==0 else str(n),'passive','L') for n in range(10)],7.62)
add('J2','DB9_Male','DB9 MALE / DCE','DSUB-9_Pins_Horizontal_P2.77x2.84mm_EdgePinOffset4.94mm_Housed_MountingHolesOffset7.48mm',516.89,255.27,
    {0:'GND',2:'RS232_TX',3:'RS232_RX',5:'GND'},(182.22,142,90))

# All capacitors and discrete components are through-hole.
decaps=[('U1',(96,86,0)),('U2',(121,83,0)),('U3',(142,81,0)),('U4',(158,132,0)),]
for n,(ref,pcb) in enumerate(decaps,8):
    cap(n,'100nF / '+ref,'+3V3_IO','GND',(25.4+(n-8)*48.26,382.27),pcb)
res(18,'2.2k','+3V3_IO','LED_PWR_A',(469.9,213.36),(157,153,0))
add('D5',LED,'3V3 POWER','LED_D3.0mm',520.7,213.36,{1:'GND',2:'LED_PWR_A'},(156,160,0))
# Active-low serial indication, driven by U3 outputs (idle high = dark).
# 2.2k gives approx. 0.5..0.6mA with a high-efficiency red/green LED.
res(27,'2.2k','+3V3_IO','LED_TX_A',(335.28,144.78),(170,151,90))
add('D6',LED,'TX ACTIVITY','LED_D3.0mm',388.62,144.78,{1:'RS_TX',2:'LED_TX_A'},(168,160,0))
res(28,'2.2k','+3V3_IO','LED_RX_A',(335.28,165.10),(174,151,90))
add('D7',LED,'RX ACTIVITY','LED_D3.0mm',388.62,165.10,{1:'PICO_RX',2:'LED_RX_A'},(180,160,0))
note('D6 TX / D7 RX: U3-buffered active-low UART indicators.\nHigh UART idle is dark; raw bit pulses, no pulse stretcher.\nD5 POWER monitors the regulated 3.3V rail.',301,121.92,1.1)
header('J6',['GND','GP26','GP27','GP28'],{1:'GND',2:'GP26',3:'GP27',4:'GP28'},(227.33,42.0),(83,82,0))
for ref,net,s,pcb in [('TP1','GND',(390,207),(92,124,0)),('TP2','BUS_DISABLE',(424,207),(97,124,0)),
                       ('TP3','WAIT_EN_n',(390,231),(102,124,0)),('TP4','READY',(424,231),(107,124,0))]:
    header(ref,[net],{1:net},s,pcb,'TestPoint_THTPad_D2.0mm_Drill1.0mm')
for i,net in enumerate(['CPC_5V','EXT_5V','PICO_VSYS','GND']):
    d.add('#FLG'+str(i+1).zfill(2),FLAG,'PWR_FLAG','',30.48+i*45.72,401.32,{1:net})
note('PICOTRON/232/W by salvogendut 2026 - VERSION 1.0',20.32,15.24,2.5)
note('FIT J1 OR J4. MX4 pad = 51 - CPC contact.\nBoth grounds connected; no expansion pass-through.\nJP3 enables CPC power; remove for external-only power.',20.32,170.18,1.2)
note('Pico W / WH, RP2040. Wi-Fi is onboard.\nGP2..9 data; GP12..19 control snapshot.\n3V3 OUT supplies all carrier ICs.\nGP22 LOW asserts WAIT; HIGH releases it.',170.18,21.59,1.2)
note('U1..U3: 3.3V supply, 5V-tolerant LVC. Use specified parts.\nPIO performs address decode, data direction/enable and WAIT timing.',300.99,20.32,1.2)
note('PIO decode: A5=0, A10=0, /IORQ=0, /M1=1, /RESET=1.\nQualify /RD or /WR. Disable U1 before changing direction.\nR4 defaults U1 disabled. No autonomous timeout/reset interlock.',300.99,88.9,1.2)
note('U3 bank 2: all four inputs hard GND.\n2Y1 pin 9 sinks READY only when 2OE pin 19 is LOW.\nHIGH or undriven GP22 releases READY via R3.\nUnused outputs 7, 5, 3 are unconnected.\nBank 1 remains enabled for clock/sense/UART.',436.88,118.11,1.2)
note('RN1: eight ISOLATED 33R elements, not bussed.\nPin pairs 1-16, 2-15, 3-14, 4-13,\n5-12, 6-11, 7-10, 8-9 = D0..D7.',190.5,332.74,1.2)
note('POWER: regulated 5V only at J5. Center positive.\nD1/D2 feed VSYS directly; Pico W isolates USB internally.\nPico physical pin 36 supplies +3V3_IO; no external LDO.\nUSB now powers the complete carrier. Grounds common.',325.12,211,1.1)
note('Onboard 2.4 GHz Wi-Fi and fixed UART0 DB9 path.\nDB9 stays connected to UART0; destination selected in firmware.\nUSB sysinst configures saved settings and live status.\nPico W firmware 1.0.0 and networking backend are included.',20.32,244,1.2)
note('DB9 DCE signals: 2 TX OUT / 3 RX IN / 5 GND.\nNo hardware flow control. MAX3232 channel 2 unused.',466.09,292.1,1.2)
note('Antenna clearance follows Pico W: board-edge cutout, no copper or components.\nCarrier is THT; Pico WH is a factory-assembled module.\nFirmware, CPC timing, USB/power sequencing and RF need physical validation.',300.99,388.62,1.1)

# Independent D placement. The right-edge recess clears the Pico W antenna.
positions.update({
 'J1':(74.52,55,0),'J4':(135.48,138,270),'A1':(109,88,90),
 'U1':(73,73,0),'U2':(91,100,0),'U3':(110,100,0),'U4':(132,110,0),
 'R3':(110,128,0),'R4':(84,73,90),'R5':(84,87,90),'R6':(60,67,0),'R7':(60,71,0),
 'JP3':(60,110,90),'J5':(64.3,120,270),'J2':(152.22,113,90),
 'C4':(125,110,90),'C5':(125,122,90),'C6':(141,103,0),'C7':(145,126,90),
 'C8':(74,69,0),'C9':(93,96,0),'C10':(112,96,0),'C11':(142,111,0),
 'R18':(55,137,90),'R27':(61,137,90),'R28':(67,137,90),
 'D5':(55,144,0),'D6':(60,144,0),'D7':(65,144,0),'J6':(86.5,111,0),
 'TP1':(100,130,0),'TP2':(105,130,0),'TP3':(110,134,0),'TP4':(115,134,0),
})
# Synchronize the manifest coordinates used by the board builder.

def footprints():
    for c in components:
        if c['foot']:
            p=HW/'lib/PICOTRON.pretty'/(c['foot'].split(':')[1]+'.kicad_mod')
            assert p.is_file(),p


def build():
    d.schematic()
    sch=HW/(NAME+'.kicad_sch')
    text=sch.read_text().replace('(paper "A3")','(paper "A2")').replace('PICOTRON RS232 for Amstrad CPC','PICOTRON/232/W by salvogendut 2026')
    text=text.replace('2026-10-07','2026-11-04').replace('A - PROTOTYPE','1.0')
    tree=parse(text)
    for sym in nodes(tree,'symbol'):
        if node(sym,'uuid')[1]==uid('J5'):
            sym.append(parse('(property "Datasheet" "https://www.sameskydevices.com/product/resource/pj-002a.pdf" (at 173.99 223.52 0) (effects (font (size 1.27 1.27)) (hide yes)))'))
        if node(sym,'uuid')[1]==uid('RN1'):
            for prop in nodes(sym,'property'):
                if prop[1] in ('Reference','Value'):
                    node(prop,'at')[2]=A('280.67' if prop[1]=='Reference' else '284.48')
        if node(sym,'lib_id') and node(sym,'lib_id')[1].startswith('PICOTRON:TP'):node(sym,'in_bom')[1]=A('no')
    sch.write_text(dump(tree)+'\n')
    for tab in ('sym-lib-table','fp-lib-table'):
        f=HW/tab;f.write_text(f.read_text().replace('Revision A','PICOTRON/232/W Pico W'))
    footprints()
    settings=json.loads((HW/(NAME+'.kicad_pro')).read_text())
    settings['meta']['filename']=NAME+'.kicad_pro'
    settings['board']['design_settings']['rules']['min_track_width']=0.2
    default=settings['net_settings']['classes'][0]
    default.update(track_width=.3,clearance=.2,via_diameter=.7,via_drill=.35)
    settings['net_settings']['classes']=[default,dict(default,name='Power',track_width=.65)]
    settings['net_settings']['netclass_patterns']=[{'netclass':'Power','pattern':'/'+n} for n in POWER_NETS]
    (HW/(NAME+'.kicad_pro')).write_text(json.dumps(settings,indent=2)+'\n')
    (HW/'placement.json').write_text(json.dumps({r: [round(xyz[0] + 60.96, 6), xyz[1], 180, 'B.Cu'] if r == 'J1' else [*xyz, 'F.Cu'] for r, xyz in positions.items()},indent=2)+'\n')
    print('PICOTRON/232/W Pico W:',len(positions),'footprints')
if __name__=='__main__':build()
