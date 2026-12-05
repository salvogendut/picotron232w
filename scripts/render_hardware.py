#!/usr/bin/env python3
"""Render the real PICOTRON/232/W Pico W PCB with two alternative module/host assemblies."""
import argparse,copy,hashlib,os,shutil,subprocess,tempfile
from pathlib import Path
from sexpr import parse,dump,nodes,node
ROOT=Path(__file__).resolve().parents[1];HW=ROOT/'hardware/board'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--kicad-cli',default='kicad-cli');p.add_argument('--models',default=os.environ.get('KICAD10_3DMODEL_DIR'),required=False)
p.add_argument('--output',type=Path,default=ROOT/'docs/hardware')
a=p.parse_args();assert a.models,'Set KICAD10_3DMODEL_DIR or --models'
a.output.mkdir(exist_ok=True,parents=True)
source=HW/'PICOTRON-232-W.kicad_pcb';before=hashlib.sha256(source.read_bytes()).hexdigest();original=parse(source.read_text())
with tempfile.TemporaryDirectory(prefix='cpc-pico-render-') as tmp:
    for variant,omitted,side in [('edge',{'J4'},'top'),('edge-back',{'J4'},'bottom'),('mx4',{'J1'},'top')]:
        b=copy.deepcopy(original);models=0
        for f in nodes(b,'footprint'):
            ref=next(v[2] for v in nodes(f,'property') if v[1]=='Reference')
            for m in list(nodes(f,'model')):
                if ref in omitted or node(m,'hide'):
                    f.remove(m);continue
                m[1]=str(Path(m[1].replace('${KICAD10_3DMODEL_DIR}',a.models).replace('${KIPRJMOD}',str(HW))).resolve())
                source_model=Path(m[1]); assert source_model.is_file(),(ref,m[1]);models+=1
                # Flatpak's renderer may not see the host's library directory.
                # Stage every resolved model beside the temporary PCB so a
                # wrapper only needs access to the temporary directory.
                staged=Path(tmp)/'models'/source_model.parent.name/source_model.name
                staged.parent.mkdir(parents=True,exist_ok=True)
                if not staged.exists():shutil.copy2(source_model,staged)
                m[1]=str(staged)
        outboard=Path(tmp)/(variant+'.kicad_pcb');outboard.write_text(dump(b)+'\n')
        subprocess.run([a.kicad_cli,'pcb','render',str(outboard),'--output',str(a.output/(variant+'-3d.png')),
                        '--side',side,'--width','2000','--height','1500','--rotate','330,0,20','--zoom','.78','--quality','high','--background','opaque'],check=True)
        print(variant,models,'component models',flush=True)
assert hashlib.sha256(source.read_bytes()).hexdigest()==before
print('Checked PCB unchanged; SHA256',before)
