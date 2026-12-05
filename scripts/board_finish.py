#!/usr/bin/env python3
"""Finish the accepted PICOTRON/232/W back-side edge-connector route."""
from pathlib import Path
import pcbnew as p
from route_finish import apply
from jack_model import clear_power_route
from sexpr import parse, dump
path=Path(__file__).resolve().parents[1]/'hardware/board/PICOTRON-232-W.kicad_pcb'
pro=path.with_suffix('.kicad_pro');saved=pro.read_bytes()
board=p.LoadBoard(str(path));apply(board,'D')
p.SaveBoard(str(path),board);pro.write_bytes(saved)
tree=parse(path.read_text());clear_power_route(tree);path.write_text(dump(tree)+'\n')
print('PICOTRON/232/W: ground bonds, PICO_RUN width and PJ-002A power-route clearance applied.')
