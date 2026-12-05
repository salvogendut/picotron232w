#!/usr/bin/env python3
"""Export schematic, front/back assembly and CAM for a checked rear-edge revision."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
from sexpr import parse, dump, nodes, node

ROOT = Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--kicad-cli',default='kicad-cli')
args=ap.parse_args()
hw=ROOT/'hardware/board';name='PICOTRON-232-W';doc=ROOT/'docs/hardware';fab=ROOT/'fabrication/v1.0'
fab.mkdir(parents=True,exist_ok=True)
board = hw/(name+'.kicad_pcb'); before=hashlib.sha256(board.read_bytes()).digest()
def run(*cmd): subprocess.run([args.kicad_cli,*map(str,cmd)],check=True)
run('sch','export','pdf',hw/(name+'.kicad_sch'),'--output',
    doc/'schematic.pdf')
with tempfile.TemporaryDirectory(prefix='rs232-assembly-') as temp:
    tree = parse(board.read_text())
    for f in nodes(tree,'footprint'):
        ref = next(v[2] for v in nodes(f,'property') if v[1]=='Reference')
        if ref.startswith(('U','RN','TP')):
            for t in list(nodes(f,'fp_text')):
                if node(t,'layer')[1]=='F.Fab' and t[2]=='${REFERENCE}': f.remove(t)
    preview = Path(temp)/'assembly.kicad_pcb'; preview.write_text(dump(tree)+'\n')
    for side,prefix in [('top','F'),('back','B')]:
        run('pcb','export','svg',preview,'--output',doc/('assembly-'+side+'.svg'),
            '--layers',prefix+'.SilkS,'+prefix+'.Fab,Edge.Cuts','--mode-single',
            '--fit-page-to-board','--exclude-drawing-sheet','--black-and-white')
run('pcb','export','gerbers',board,'--output',str(fab)+'/',
    '--layers','F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,Edge.Cuts','--subtract-soldermask')
run('pcb','export','drill',board,'--output',str(fab)+'/',
    '--format','excellon','--excellon-units','mm','--excellon-separate-th','--generate-map','--map-format','pdf')
assert hashlib.sha256(board.read_bytes()).digest()==before
print('Checked PCB unchanged. Run the revision review script to number pads/mirror the back drawing and refresh CAM previews.')
