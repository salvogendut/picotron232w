#!/usr/bin/env python3
"""Export PICOTRON/232/W assembly tables from the native schematic manifest."""
from pathlib import Path
import csv,json,shutil
ROOT=Path(__file__).resolve().parents[1];DOC=ROOT/'docs/hardware'
components=json.loads((ROOT/'hardware/board/component-manifest.json').read_text())
def table(name,fields,rows):
    with (DOC/name).open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(fields);w.writerows(rows)
rows=[]
for c in components:
    r=c['ref']
    if r.startswith('#'):continue
    value=c['value'];note='';mpn=''
    if r.startswith('U'):mpn=value;note='DIP socket optional; use specified 3.3V LVC/MAX3232 part, not HC/HCT or MAX232.'
    elif r=='RN1':mpn='Bourns 4116R-1-330LF';note='8 isolated 33-ohm resistors, +/-1 ohm; DIP16 7.62mm; pairs 1-16 through 8-9; NOT bussed. Generic DIP16 model.'
    elif r in ('C1','C2'):mpn='Panasonic EEUFR1A101';note='Low ESR: 100uF 10V; D5 x H11mm; lead pitch 2mm; impedance 0.300 ohm at 100kHz. Bulk bypass; Pico W provides regulation.'
    elif r.startswith('C'):note='Radial X7R ceramic; lead pitch 5mm; body fits D5 x W2.5mm; 25V minimum for 220nF; 50V for 100nF.'
    elif r.startswith('R'):note='Axial 0.25W; 5% or better; 6.3 x 2.5mm body; 7.62mm lead pitch.'
    elif r in ('D1','D2'):mpn='Vishay 1N5819';note='Axial DO-41; 1A 40V Schottky; 10.16mm lead pitch; band marks cathode/pad1.'
    elif r in ('D5','D6','D7'):note='High-efficiency 3mm through-hole red/green LED, suitable for about 0.5-0.7mA with 2.2k; cathode pad1; anode pad2. '+('3.3V rail power indicator.' if r=='D5' else 'UART low-bit indicator driven by U3; no pulse stretching.')
    elif r=='A1':mpn='Raspberry Pi Pico WH / RP2040';note='Module with male headers; 2 x 1x20 female sockets, 2.54mm pitch; 17.78mm row spacing; USB faces left/inward; antenna faces the right-edge cutout. Pico W with fitted male headers is equivalent.'
    elif r=='J1':mpn='EDAC 395-050-520-201';note='BACK side, opposite components; fit J1 OR J4; straight 50-way edge socket; 5.08mm solder-row spacing.'
    elif r=='J4':note='FRONT side; fit J1 OR J4; keyed 2x25 right-angle IDC male; 2.54mm row/pin pitch; check key and cable mapping.'
    elif r=='J2':note='Male DB9 horizontal, legacy footprint; inspect drawing/part before ordering. DCE: 2 TX OUT, 3 RX IN, 5 GND.'
    elif r=='J5':mpn='Same Sky / CUI PJ-002A';note='Horizontal through-hole jack with plated slots: pin1 3.5x1mm; pins2/3 3x1mm. Mating plug 5.5mm OD / 2.1mm ID, center positive; REGULATED 5V ONLY. Pad1 center, pad2 sleeve/GND, pad3 sleeve switch unused. Older round-hole boards do not fit PJ-002A.'
    elif r=='JP3':note='1x2 header plus optional shunt; fitted enables CPC power; remove for external-only operation.'
    elif r.startswith('SW'):note='Through-hole 6mm tactile switch; compare 6.5 x 4.5mm pin spacing.'
    elif r.startswith('TP'):note='Bare plated test pad; no component required.'
    else:note='2.54mm vertical header; see numbered assembly drawing.'
    rows.append([r,1,value,mpn,c['foot'],note])
table('BOM.csv',['Reference','Quantity','Value','Suggested part','Footprint','Assembly / constraints'],rows)
# Separate purchases that are not independent PCB footprints.
table('assembly-accessories.csv',['Item','Quantity','Constraint'],[
 ['Pico W socket strip',2,'1x20 female; 2.54mm; 17.78mm row spacing; model height 8.5mm'],
 ['DIP20 socket',3,'Optional U1/U2/U3; 7.62mm row spacing'],
 ['DIP16 socket',2,'Optional U4 and RN1; 7.62mm row spacing'],
 ['2.54mm jumper shunt',1,'JP3 only; fit only after confirming the CPC power budget; omitted from renders']])
a1=next(c for c in components if c['ref']=='A1')
gpio={1:0,2:1,4:2,5:3,6:4,7:5,9:6,10:7,11:8,12:9,14:10,15:11,16:12,17:13,19:14,20:15,21:16,22:17,24:18,25:19,26:20,27:21,29:22,31:26,32:27,34:28}
notes={0:'UART0 TX; U3 buffer to fixed DB9 path; R17 pullup',1:'UART0 RX; MAX3232 and U3 buffer',10:'1=Pico to CPC; change only while GP11 high',11:'U1 OE_n directly; external 10k pullup; high=disabled',22:'LOW enables U3 bank2 to sink READY; HIGH releases; external 10k pullup; incompatible with rev C',26:'Spare J6 pad2',27:'Spare J6 pad3',28:'Spare J6 pad4'}
rows=[]
for pin in range(1,41):
    g=gpio.get(pin);n=a1['nets'].get(str(pin),'NC')
    note=notes.get(g,'PIO data bus' if g is not None and 2<=g<=9 else 'PIO control snapshot' if g is not None and 12<=g<=19 else '')
    if pin==36:note='3.3V OUTPUT powers all carrier logic/MAX3232; no external LDO'
    if pin==39:note='VSYS input from diode-OR host/external feeds and onboard USB diode'
    if pin==40:note='Unconnected on carrier; Pico USB powers whole card through VSYS/SMPS'
    rows.append([pin,'' if g is None else g,n,note])
table('pico-pinmap.csv',['Pico physical pin','GPIO','Net','Purpose / boot state'],rows)
assert (DOC/'connector-pinmap.csv').is_file()
print('Wrote BOM, accessory list, physical Pico pin map and CPC/MX4 table.')
