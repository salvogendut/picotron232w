#!/usr/bin/env python3
"""Export and check the PICOTRON/232/W C128 Gerbers, drills and fabrication zip.

Same layer set and drill settings as the CPC board's export_hardware.py. After export,
every Excellon hole is checked against the PCB's pads and vias, and the Gerber outline
against the PCB's Edge.Cuts. The board is an unbuilt design study: the README in the
package says so.
"""
import argparse, hashlib, math, re, subprocess, zipfile
from collections import Counter
from pathlib import Path
from sexpr import parse, node, nodes

ROOT = Path(__file__).resolve().parents[1]
HW, NAME, REV, DATE = ROOT / 'hardware/c128', 'PICOTRON-232-W-C128', '0.1', (2026, 12, 24, 0, 0, 0)
FAB = ROOT / ('fabrication/c128-' + REV)
ZIP = ROOT / ('fabrication/' + NAME + '-' + REV + '.zip')
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--kicad-cli', default='flatpak run --command=kicad-cli org.kicad.kicad')
a = ap.parse_args()

board = HW / (NAME + '.kicad_pcb'); before = hashlib.sha256(board.read_bytes()).hexdigest()
FAB.mkdir(parents=True, exist_ok=True)
for old in FAB.iterdir(): old.unlink()
def run(*cmd): subprocess.run(a.kicad_cli.split() + [str(c) for c in cmd], check=True, stdout=subprocess.DEVNULL)
run('pcb', 'export', 'gerbers', board, '--output', str(FAB) + '/',
    '--layers', 'F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,Edge.Cuts', '--subtract-soldermask')
run('pcb', 'export', 'drill', board, '--output', str(FAB) + '/', '--format', 'excellon',
    '--excellon-units', 'mm', '--excellon-separate-th', '--generate-map', '--map-format', 'pdf')
assert hashlib.sha256(board.read_bytes()).hexdigest() == before, 'PCB changed during export'

# --- holes: PCB pads and vias against the Excellon files --------------------------------
pcb = parse(board.read_text()); expected = {'PTH': Counter(), 'NPTH': Counter()}
for f in nodes(pcb, 'footprint'):
    at = node(f, 'at'); x, y = map(float, at[1:3]); r = math.radians(float(at[3]) if len(at) > 3 else 0)
    for p in nodes(f, 'pad'):
        drill = node(p, 'drill')
        if not drill: continue
        assert len(drill) == 2, ('slot drills are not expected on this board', f, p[1])
        px, py = map(float, node(p, 'at')[1:3])
        xx, yy = x + px * math.cos(r) + py * math.sin(r), y - px * math.sin(r) + py * math.cos(r)
        expected['NPTH' if p[2] == 'np_thru_hole' else 'PTH'][round(xx, 3), round(-yy, 3), round(float(drill[1]), 3)] += 1
for v in nodes(pcb, 'via'):
    x, y = map(float, node(v, 'at')[1:3]); expected['PTH'][round(x, 3), round(-y, 3), round(float(node(v, 'drill')[1]), 3)] += 1
counts = {}
for kind in ('PTH', 'NPTH'):
    tools, actual, tool = {}, Counter(), None
    for line in (FAB / (NAME + '-' + kind + '.drl')).read_text().splitlines():
        if m := re.fullmatch(r'T(\d+)C([\d.]+)', line): tools[int(m[1])] = float(m[2])
        elif m := re.fullmatch(r'T(\d+)', line): tool = int(m[1])
        elif m := re.fullmatch(r'X(-?[\d.]+)Y(-?[\d.]+)', line): actual[round(float(m[1]), 3), round(float(m[2]), 3), tools[tool]] += 1
        elif 'G85' in line or line.startswith(('X', 'Y', 'G00', 'G01', 'M15', 'M16')): raise AssertionError(('unexpected Excellon motion', line))
    missing, extra = expected[kind] - actual, actual - expected[kind]
    for (x, y, d), n in missing.items():   # KiCad rounds to 1 um; a tie can land 1 um away
        for _ in range(n):
            near = [k for k, c in extra.items() if c and k[2] == d and abs(k[0] - x) <= .001001 and abs(k[1] - y) <= .001001]
            assert len(near) == 1, (kind, (x, y, d), near); extra[near[0]] -= 1
    assert not +extra, (kind, extra)
    counts[kind] = sum(actual.values())
    print(f'PASS: {counts[kind]} {kind} holes match the PCB pads/vias (diameter and position, 1 um export rounding).')

# --- outline: Gerber Edge_Cuts against the PCB Edge.Cuts lines ---------------------------
edges = [g for g in nodes(pcb, 'gr_line') if node(g, 'layer')[1] == 'Edge.Cuts']
want = Counter()
for g in edges:
    for k in ('start', 'end'): want[round(float(node(g, k)[1]), 3), round(-float(node(g, k)[2]), 3)] += 1
profile = (FAB / (NAME + '-Edge_Cuts.gm1')).read_text()
assert '%MOMM*%' in profile and '%FSLAX46Y46*%' in profile
got = Counter((round(int(x) / 1e6, 3), round(int(y) / 1e6, 3)) for x, y in re.findall(r'X(-?\d+)Y(-?\d+)D0[12]\*', profile))
assert set(got) == set(want) and all(n == 2 for n in want.values()), (got, want)
xs, ys = [p[0] for p in want], [p[1] for p in want]
size = (max(xs) - min(xs), max(ys) - min(ys))
print(f'PASS: Gerber outline is closed ({len(edges)} edges), {size[0]:.2f} x {size[1]:.2f} mm, same vertices as the PCB.')
for f in FAB.glob('*.g*'):
    assert '%TF.SameCoordinates,Original*%' in f.read_text() or f.suffix == '.gbrjob', f

# --- README, checksums, zip ---------------------------------------------------------------
(FAB / 'README.txt').write_text(f"""PICOTRON/232/W C128 by salvogendut 2026
Design study {REV} - {NAME} - UNBUILT, NOT REVIEWED

This package has passed KiCad ERC/DRC and the drill/outline check below, but
no board has been made or tested and nobody has reviewed the layout. Treat
it as a prototype order. Nothing here has run on a real C128 or C64.

Commodore 64/128 expansion-port cartridge, two-layer through-hole,
1.6 mm board thickness. Board envelope {size[0]:.2f} x {size[1]:.2f} mm; the
whole card is as wide as the contact tab, with a recess in the left edge
under the Pico W antenna.
Minimum checked clearance 0.20 mm, minimum routed width 0.20 mm.

EDGE CONNECTOR: order gold fingers (hard gold, or ENIG at least) with a
bevelled contact edge (about 30-45 degrees). The 22 contacts on each side
run to the board edge on purpose. Contacts 1-22 are on F_Cu (component
side), A-Z on B_Cu, each letter directly behind the same-position number.

F_Cu / B_Cu: top and bottom copper, ground pour on both.
F_Mask / B_Mask: solder-mask openings.
F_Silkscreen / B_Silkscreen: top and bottom legends.
Edge_Cuts: closed board profile.
PTH.drl: {counts['PTH']} round plated holes (including vias). No slots.
NPTH.drl: {counts['NPTH']} non-plated holes (none: the DB9's two 3.2 mm mounting holes are plated, on GND).
PDF drill maps are for inspection, not machining layers.

Excellon: decimal millimetres. All layers and drills share the same
absolute origin; none is mirrored. Do not mirror the bottom Gerber or
drills at fabrication import.

Project reference: https://github.com/salvogendut/picotron232w
See docs/c128/README.md for the design, BOM, checks and licensing notes.
""")
files = sorted(p for p in FAB.iterdir() if p.name != 'SHA256SUMS')
(FAB / 'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in files))
with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED) as z:   # fixed dates: same files, same zip
    for p in sorted(FAB.iterdir()):
        i = zipfile.ZipInfo(p.name, DATE); i.compress_type = zipfile.ZIP_DEFLATED; i.external_attr = 0o100644 << 16
        z.writestr(i, p.read_bytes())
print(f'Wrote {FAB.relative_to(ROOT)}/ ({len(files) + 1} files) and {ZIP.relative_to(ROOT)}; PCB unchanged.')
