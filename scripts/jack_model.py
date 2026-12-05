#!/usr/bin/env python3
"""PICOTRON/232/W PJ-002A footprint and simplified model; uses the checked local geometry.

Same Sky PJ-002A drawing, 2025-03-11, p.2: pin 1 slot 3.5 x 1 mm,
pins 2/3 slots 3 x 1 mm. Local X spans the body; the mouth faces +Y.
"""
from pathlib import Path
import uuid
from sexpr import A, parse, dump, node, nodes
from jack_mesh import generate as jack_model

ROOT = Path(__file__).resolve().parents[1]
HW = ROOT / 'hardware/board'
NAME = 'BarrelJack_CUI_PJ-002A_Horizontal'
DATASHEET = 'https://www.sameskydevices.com/product/resource/pj-002a.pdf'
MODEL = '${KIPRJMOD}/lib/models/PJ-002A-simplified.wrl'


def footprint():
    return parse((HW/'lib/PICOTRON.pretty'/f'{NAME}.kicad_mod').read_text())


def generate():
    (HW/'lib/PICOTRON.pretty').mkdir(parents=True, exist_ok=True)
    (HW/'lib/models').mkdir(parents=True, exist_ok=True)
    (HW/'lib/PICOTRON.pretty'/f'{NAME}.kicad_mod').write_text(dump(footprint())+'\n')
    # Tab thickness is illustrative; width/position/length follow the drawing.
    jack_model(HW/'lib/models/PJ-002A-simplified.wrl', 'PJ-002A',
               [(0, 0, 3, .4), (0, -6, 2.5, .4), (4.7, -3, .4, 2.5)])


def clear_power_route(board):
    """Detour the accepted rear-edge route around the longer J5 pin-1 pad.

    Applies only to the known segment geometry; idempotent on the updated PCB.
    Other routing still needs ordinary DRC rather than an assumed correction.
    """
    for track in list(nodes(board, 'segment')):
        start = tuple(map(float, node(track, 'start')[1:3]))
        end = tuple(map(float, node(track, 'end')[1:3]))
        if (start, end) != ((62.4748, 121.5936), (72.9928, 132.1116)): continue
        assert node(track, 'net')[1] == '/CPC_5V' and node(track, 'layer')[1] == 'B.Cu'
        board.remove(track)
        points = [start, (62.4748, 122.95), (63.8312, 122.95), end]
        for i, (a, b) in enumerate(zip(points, points[1:])):
            uid = uuid.uuid5(uuid.NAMESPACE_URL, 'enhanced-rs232-cpc/revD/PJ002A-route-'+str(i))
            board.append(parse(f'(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) '
                               f'(width 0.65) (layer "B.Cu") (net "/CPC_5V") (uuid "{uid}"))'))


if __name__ == '__main__': generate()
