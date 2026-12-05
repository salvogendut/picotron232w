#!/usr/bin/env python3
"""Finish the accepted rear-edge routes; retain the 0.20 mm design rules."""
import argparse
from pathlib import Path
import pcbnew as p

ROOT = Path(__file__).resolve().parents[1]
BOARDS={'D':'hardware/board/PICOTRON-232-W.kicad_pcb'}
SOLID={'D':{('J6','1'),('C1','2'),('U3','17'),('U2','10'),('J1','49')}}


def apply(board, revision):
    # Every ground pin already has a routed conductor. Bond only those local
    # copper regions where thermal spokes otherwise terminate in small islands.
    for f in board.GetFootprints():
        for pad in f.Pads():
            if (f.GetReference(),pad.GetNumber()) in SOLID[revision]:
                assert pad.GetNetname()=='/GND'
                pad.SetLocalZoneConnection(p.ZONE_CONNECTION_FULL)
    for track in board.GetTracks():
        if isinstance(track,p.PCB_VIA): continue
        if track.GetWidth() < p.FromMM(.2): track.SetWidth(p.FromMM(.2))
        if revision=='D' and track.GetNetname()=='/PICO_RUN':
            # The 17.7173 mm vertical run passes between BD2 and PICO_VSYS.
            # A 0.20 mm trace fits the corridor with >=0.20 mm clearance.
            a,z=track.GetStart(),track.GetEnd()
            if a.x==z.x==p.FromMM(86.2936): track.SetWidth(p.FromMM(.2))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('revision',choices=BOARDS)
    args=ap.parse_args();path=ROOT/BOARDS[args.revision];pro=path.with_suffix('.kicad_pro')
    saved=pro.read_bytes();board=p.LoadBoard(str(path));apply(board,args.revision)
    p.SaveBoard(str(path),board);pro.write_bytes(saved)
    print(args.revision, 'ground bonds and route widths finished; run DRC/refill next.')
