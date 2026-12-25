#!/usr/bin/env python3
"""Render the PICOTRON/232/W C128 cartridge PCB (top, back and angled views).

Uses kicad-cli (default: the Flatpak). The checked PCB is never modified: renders use a
temporary copy under ~/.cache (the Flatpak cannot see the host /tmp) with ${KIPRJMOD}
models resolved to absolute repository paths.
"""
import argparse, hashlib, os, subprocess, tempfile
from pathlib import Path
from sexpr import parse, dump, nodes, node

ROOT = Path(__file__).resolve().parents[1]
HW, NAME = ROOT / 'hardware/c128', 'PICOTRON-232-W-C128'
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--kicad-cli', default='flatpak run --command=kicad-cli org.kicad.kicad')
ap.add_argument('--output', type=Path, default=ROOT / 'docs/c128')
a = ap.parse_args()
source = HW / (NAME + '.kicad_pcb'); before = hashlib.sha256(source.read_bytes()).hexdigest()
tree = parse(source.read_text())
# LED colours as fitted: white Wi-Fi, red TX, green RX and power.
LED_MODELS = {'D2': 'LED_D3.0mm_Green.step', 'D4': 'LED_D3.0mm_Green.step', 'D5': 'LED_D3.0mm_Clear.step'}
for f in nodes(tree, 'footprint'):
    ref = next(v[2] for v in nodes(f, 'property') if v[1] == 'Reference')
    for m in nodes(f, 'model'):
        m[1] = m[1].replace('${KIPRJMOD}', str(HW))
        if ref in LED_MODELS: m[1] = m[1].replace('LED_D3.0mm.step', LED_MODELS[ref])
cache = Path.home() / '.cache'; cache.mkdir(exist_ok=True)
# The card is tall and narrow: portrait frames, edge contacts toward the viewer.
VIEWS = [('c128-3d', 'top', '320,0,-25', '.9'), ('c128-back-3d', 'bottom', '320,0,25', '.9'),
         ('c128-top', 'top', None, '.95')]
with tempfile.TemporaryDirectory(prefix='picotron-c128-render-', dir=cache) as tmp:
    pcb = Path(tmp) / (NAME + '.kicad_pcb'); pcb.write_text(dump(tree) + '\n')
    for out, side, rotate, zoom in VIEWS:
        cmd = a.kicad_cli.split() + ['pcb', 'render', str(pcb), '--output', str(a.output / (out + '.png')),
               '--side', side, '--width', '1500', '--height', '2000', '--zoom', zoom,
               '--quality', 'high', '--background', 'opaque']
        if rotate: cmd += ['--rotate', rotate]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        print('rendered', out)
assert hashlib.sha256(source.read_bytes()).hexdigest() == before
print('Checked PCB unchanged; SHA256', before)
