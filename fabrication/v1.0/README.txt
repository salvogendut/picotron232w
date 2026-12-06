PICOTRON/232/W by salvogendut 2026
Hardware version 1.0 - PICOTRON-232-W

Two-layer through-hole carrier; 1.6 mm board thickness.
Board envelope 110 x 100 mm, with a 14 mm antenna-side recess.
Minimum checked clearance 0.20 mm, minimum routed width 0.20 mm.

F_Cu / B_Cu: top and bottom copper.
F_Mask / B_Mask: solder-mask openings.
F_Silkscreen / B_Silkscreen: top and bottom legends.
Edge_Cuts: closed board profile.
PTH.drl: 364 round plated holes (including vias) and 3 plated slots.
NPTH.drl: intentionally empty (no non-plated holes).
PDF drill maps are for inspection, not machining layers.

Excellon: decimal millimetres. Slots use G85 routing.
All exported layers/drills use the same absolute origin; none is mirrored.
Do not mirror the bottom Gerber or drills at fabrication import.
PJ-002A: pin 1 slot 3.5 x 1.0 mm, pins 2/3 slots 3.0 x 1.0 mm;
slot dimensions are total finished slot envelope, not straight tool travel.
J1 edge socket mounts on the back of the PCB; fit either J1 or J4.

Project reference: https://github.com/salvogendut/picotron232w
See the repository assembly drawings, BOM, validation and licensing records.
ERC/DRC and drill comparison pass. The original board had J1 on the front
and prevented the CPC from booting. The owner confirmed normal CPC boot on
the new board with J1 on the back. Power and bus timing measurements remain open.
