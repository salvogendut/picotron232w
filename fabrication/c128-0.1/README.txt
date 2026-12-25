PICOTRON/232/W C128 by salvogendut 2026
Design study 0.1 - PICOTRON-232-W-C128 - UNBUILT, NOT REVIEWED

This package has passed KiCad ERC/DRC and the drill/outline check below, but
no board has been made or tested and nobody has reviewed the layout. Treat
it as a prototype order. Nothing here has run on a real C128 or C64.

Commodore 64/128 expansion-port cartridge, two-layer through-hole,
1.6 mm board thickness. Board envelope 57.80 x 104.44 mm; the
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
PTH.drl: 241 round plated holes (including vias). No slots.
NPTH.drl: 0 non-plated holes (none: the DB9's two 3.2 mm mounting holes are plated, on GND).
PDF drill maps are for inspection, not machining layers.

Excellon: decimal millimetres. All layers and drills share the same
absolute origin; none is mirrored. Do not mirror the bottom Gerber or
drills at fabrication import.

Project reference: https://github.com/salvogendut/picotron232w
See docs/c128/README.md for the design, BOM, checks and licensing notes.
