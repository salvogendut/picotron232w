# PICOTRON/232/W local library and render provenance

The standard KiCad symbols/footprints retain **CC-BY-SA 4.0 with the KiCad
library exception**; see the [included license](../../../LICENSES/KICAD-LICENSE.md).
R/C/CP/diode/LED/switch/power-flag symbols and the **R_Pack08** isolated array
symbol derive from installed KiCad 10 libraries. Custom single-block module,
IC and connector symbols are drawn from the [primary references](../../../docs/hardware/SOURCES.md).

Standard pad geometry (except the J5 replacement below) and EDAC/IDC/legacy DB9 footprints
inherited from the predecessor project are now in the local `PICOTRON` library. Their
[existing provenance](../../../docs/history/library-through-hole.md) and
[original connector attribution](../../../docs/history/library-original.md) apply.
All generators use this repository's checked local files. The older project is
not a build dependency.

`Pico_W_Socketed` derives from the existing common Pico THT footprint: the
40-pin pad arrangement, USB cable area and courtyard are retained. Old
non-wireless component artwork is replaced by a 51 × 21 mm module outline
and 14 × 9 mm antenna area. D adds a matching right-edge carrier recess and
both-layer no-copper/no-track/no-via rule area. The Pico W is mounted on 8.5 mm
female sockets. Standard KiCad `RaspberryPi_Pico_WH.step` sits at that height
above `RaspberryPi_Pico_PinSockets_H8.50mm.step`; the non-wireless model is
not displayed. KiCad's installed STEP models are not copied into this repo.

RN1 retains standard DIP16 pad positions in `Bourns_4116R_1_DIP16`, with a
21.97 × 6.81 mm maximum body outline and expanded courtyard following the
manufacturer drawing. It uses a generic DIP16 body model. It is a
passive isolated resistor array, not a fifth carrier IC. The model is not a
manufacturer-specific representation of the Bourns package; check the actual
part's marking, pin pairing and mechanical dimensions.

J5 uses `BarrelJack_CUI_PJ-002A_Horizontal`, derived from C's KiCad
PJ-102AH artwork with three plated slots sized from the Same Sky PJ-002A
drawing (2025-03-11, p.2): pin 1 is 3.5 × 1 mm, pins 2/3 are 3 × 1 mm.
Pad centres and body outline are retained; copper margins are 0.5 mm and
silkscreen/courtyard clear the larger pads. This is a project adaptation,
not an unmodified upstream or manufacturer CAD footprint.
`scripts/jack_model.py` regenerates the footprint and an original simplified
PJ-002A VRML model through the shared `jack_mesh.generate` helper. The body
and contact positions follow the drawing; tab widths are 3/2.5/2.5 mm and
their 0.4 mm thickness is illustrative. It is not manufacturer MCAD and
does not certify mating fit. The earlier footprint remains archived in the predecessor project.
The EDAC simplified model and original DB9 model retain project-relative
references to `docs/render-models`; see that folder's attribution. Other parts
use installed KiCad models. Optional DIP sockets and the JP3 shunt are not
rendered. `scripts/render_hardware.py` renders temporary edge/MX4 assemblies and
checks that the source PCB is unchanged.

These visualizations are not evidence of real connector mating, socket height
tolerances, USB cable clearance or RF performance. No project-wide license is
inferred or added to the original USIFAC material.

The 2026-11-04 J1 placement uses KiCad's actual back-side footprint flip,
including pads, silk, Fab, courtyard and the connector model. The library
footprint retains its original local pad numbers/geometry. Front/back assembly
views document the resulting contact positions; no model-only inversion or
pad renumbering is used. The socket body centre and all other part positions
are retained. Mating orientation and case clearance still need a physical check.
