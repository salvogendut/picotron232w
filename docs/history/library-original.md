# Local library provenance

The KiCad community's standard symbol and footprint data was taken from the
installed KiCad 10 library extension on 2026-10-07. Upstream projects are
https://gitlab.com/kicad/libraries/kicad-symbols and
https://gitlab.com/kicad/libraries/kicad-footprints . These copied portions,
including modified library entries, retain **CC-BY-SA 4.0 with the KiCad library
exception**. See `KICAD-LICENSE.md` and its linked full legal text.

`Enhanced.kicad_sym` contains these standard symbols, locally renamed:
Device:R, C, C_Polarized, D, LED; Transistor_BJT:2N3904 (inheritance flattened);
and power:PWR_FLAG. The PIC16F1579, CD4002, MAX232 and connector rectangle symbols
were drawn for this redesign from the documented pin functions. Embedded copies
are also stored in the native schematic.

Standard footprints copied: DIP-14/16/20_W7.62mm; TO-92_Inline; LED_D3.0mm;
R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal;
D_DO-35_SOD27_P7.62mm_Horizontal; C_Disc_D5.0mm_W2.5mm_P5.00mm;
CP_Radial_D5.0mm_P2.00mm; PinHeader_1x04_P2.54mm_Vertical;
and IDC-Header_2x25_P2.54mm_Horizontal. The latter's silkscreen nose is clipped
to stay on this board; pad, fabrication and courtyard geometry is retained.

The DB9 footprint is extracted from the supplied original PCB, with placement
and net assignments removed and local rotations normalized. Its custom geometry
is preserved; it was not replaced with a differently dimensioned standard part.
Original credit: Kiragregis / USIfAC by ikonsgr74. No original project-wide
license was supplied, so this document does not relicense that source material.

The EDAC socket footprint is newly drawn from dimensional facts in EDAC's
395-050-520-201 drawing and 345/395 series datasheet. It uses CPC contact numbers.
Manufacturer drawings are linked in `../../docs/SOURCES.md`, not redistributed.

3D model paths in standard footprints refer to the installed KiCad library.
Standard models are optional and are not bundled here. Separate documentation
renders use the original DB9 model and a simplified EDAC model in
[docs/render-models](../../docs/render-models/README.md), with their provenance
recorded there. Those models are applied to temporary copies for rendering;
the checked PCB and footprint model references remain unchanged.

The 2026-11-04 J1 placement uses KiCad's actual back-side footprint flip,
including pads, silk, Fab, courtyard and the connector model. The library
footprint retains its original local pad numbers/geometry. Front/back assembly
views document the resulting contact positions; no model-only inversion or
pad renumbering is used. The socket body centre and all other part positions
are retained. Mating orientation and case clearance still need a physical check.
