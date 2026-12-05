"""Mount the CPC socket on the back, preserving its numbered electrical pins.

Call after placement/legends and before routing. Coordinates are always viewed
from the PCB front. The back assembly view mirrors X, with the J1 edge at top.
"""
import pcbnew as p


def apply(board):
    f = next(f for f in board.GetFootprints() if f.GetReference() == 'J1')
    pads = list(f.Pads())
    cx = (min(pad.GetPosition().x for pad in pads) + max(pad.GetPosition().x for pad in pads)) // 2
    cy = (min(pad.GetPosition().y for pad in pads) + max(pad.GetPosition().y for pad in pads)) // 2
    if f.GetLayer() == p.F_Cu:
        # A real footprint flip mirrors pads, silk, Fab, courtyard and 3D model.
        # Do not renumber contacts to keep the old front-side routing.
        f.Flip(p.VECTOR2I(cx, cy), p.FLIP_DIRECTION_LEFT_RIGHT)
    assert f.GetLayer() == p.B_Cu
    f.Reference().SetVisible(False)
    f.Value().SetVisible(False)
    for item in list(f.GraphicalItems()):
        if isinstance(item, p.PCB_TEXT) and item.GetText().startswith('${REFERENCE} '):
            f.RemoveNative(item)
    for item in list(board.GetDrawings()):
        if isinstance(item, p.PCB_TEXT) and item.GetText() in {
            'J1 CPC EDGE', 'J1: 1=SOUND 2=GND 27=5V 49=GND',
            'J1 EDGE ON BACK', 'J1 CPC EDGE / BACK',
        }:
            board.RemoveNative(item)
    for label, yy, layer in [('J1 EDGE ON BACK', cy, p.F_SilkS),
                             ('J1 CPC EDGE / BACK', p.FromMM(63.5), p.B_SilkS)]:
        t = p.PCB_TEXT(board)
        t.SetText(label); t.SetPosition(p.VECTOR2I(cx, yy)); t.SetLayer(layer)
        t.SetTextSize(p.VECTOR2I(p.FromMM(.8), p.FromMM(.8)))
        t.SetTextThickness(p.FromMM(.12)); t.SetMirrored(layer == p.B_SilkS)
        board.Add(t)
