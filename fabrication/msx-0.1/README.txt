PICOTRON/232/W MSX by salvogendut 2026
Design study 0.1 - PICOTRON-232-W-MSX - UNBUILT, NOT REVIEWED

This package has passed KiCad ERC/DRC and the drill/outline check below, but
no board has been made or tested and nobody has reviewed the layout. Treat
it as a prototype order. The MSX firmware is not written yet.

MSX cartridge, two-layer through-hole, 1.6 mm board thickness.
Board envelope 101.60 x 85.72 mm, including the 65.0 mm wide contact tab.
Minimum checked clearance 0.20 mm, minimum routed width 0.20 mm.

EDGE CONNECTOR: order gold fingers (hard gold, or ENIG at least) with a
bevelled contact edge (about 30-45 degrees). The 25 contacts on each side
run to the board edge on purpose. Contacts 1-49 (odd) are on B_Cu and
2-50 (even) on F_Cu.

F_Cu / B_Cu: top and bottom copper, ground pour on both.
F_Mask / B_Mask: solder-mask openings.
F_Silkscreen / B_Silkscreen: top and bottom legends.
Edge_Cuts: closed board profile.
PTH.drl: 398 round plated holes (including vias). No slots.
NPTH.drl: 2 non-plated holes (two 4.9 mm cartridge-shell holes).
PDF drill maps are for inspection, not machining layers.

Excellon: decimal millimetres. All layers and drills share the same
absolute origin; none is mirrored. Do not mirror the bottom Gerber or
drills at fabrication import.

Project reference: https://github.com/salvogendut/picotron232w
See docs/msx/README.md for the design, BOM, checks and licensing notes.
