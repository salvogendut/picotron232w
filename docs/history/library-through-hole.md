# Revision C THT local library and rendering provenance

Symbols and standard footprints were copied from the installed KiCad 10 library on 2026-10-09, retaining **CC-BY-SA 4.0 with the KiCad library exception**. See [the included KiCad license](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/hardware/lib/KICAD-LICENSE.md) and upstream [symbols](https://gitlab.com/kicad/libraries/kicad-symbols) / [footprints](https://gitlab.com/kicad/libraries/kicad-footprints).

The R, C, polarized C, Schottky diode, LED, 2N3904, pushbutton and power-flag symbols derive from those libraries. The single-block IC, module and connector symbols are newly drawn from documented pin functions. Embedded symbol copies are in the schematic. Electrical references are listed in [revision C THT sources](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/docs/pico-rev-C-tht/SOURCES.md).

DIP20/16, axial resistor/DO-41 diode, disc/radial capacitor, TO-220/92, LED, switch, header and barrel-jack footprints retain standard pad geometry. All carrier pads are through-hole; modules remain assembled daughterboards. The axial resistor body/lead outlines are retained on front Silk, with body height adjusted from 2.74 to the nominal 2.50 mm to clear paired reference/value legends; pad, Fab and courtyard geometry is unchanged. J5 uses the stock `Connector_BarrelJack:BarrelJack_CUI_PJ-102AH_Horizontal` footprint checked against the manufacturer's mechanical/pin drawing. The EDAC/IDC/DB9 footprints are carried forward from revision A; see [their provenance](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/hardware/lib/PROVENANCE.md). Original DB9 credits and project license status are unchanged.

`Pico_Socketed` derives from `Module:RaspberryPi_Pico_Common_THT`: the non-wireless Pico does not need the shared footprint's Pico W antenna keepout, which is removed; the USB clearance drawing remains. `ESP01S_Socketed` derives from `RF_Module:ESP-01`; `D1_Mini_Socketed` from `RF_Module:WEMOS_D1_mini_light`, using the same two-row D1 mini header geometry. Module outline graphics are on Fab to document overhangs without off-board silk. The two PCB RF rule areas are separate and apply to both copper layers.

## 3D models

The installed KiCad library has no PJ-102AH 3D model despite the stock footprint referencing one. `scripts/tht_models.py` generates the original `models/PJ-102AH-simplified.wrl`: 9 × 14.4 × 11 mm body, 6.5 mm front opening, 2 mm centre pin and three 3.5 mm leads on the footprint coordinates. Dimensions follow the CUI drawing linked in the sources. The rectangular housing, contacts and moulded details are simplified; this is a dimensional illustration, not manufacturer MCAD or proof of mating fit.

The native PCB has portable project-relative references to the custom models, and standard KiCad references for other components. Standard STEP models are supplied by the installed KiCad 3D library, not duplicated here. The original RP2040 Pico H model sits above its 8.5 mm socket model. No Pico W model is displayed.

- `models/ESP01S-socketed-simplified.wrl` and `models/D1-mini-socketed-simplified.wrl` are original generated dimensional illustrations, produced for B by [scripts/pico_models.py](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/scripts/pico_models.py) and reused unchanged in C. They show module board outlines, correct header positions/pitch, 8.5 mm sockets, male header spacers, antenna direction and representative major components. USB, RF shields, IC details and antenna trace shapes are simplified. They do not certify a supplier's mechanical tolerances or depict a manufactured sample.
- The EDAC socket and original DB9 model are reused from [docs/render-models](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/docs/render-models/README.md), retaining their attribution and licensing. The EDAC visualization is simplified; the DB9 is the KiCad model corresponding to the original footprint.
- [scripts/tht_render.py](https://github.com/salvogendut/enhanced-rs232-4-CPC/blob/c21f7037ae9cb7919a285f4bd32d643b82306b59/scripts/tht_render.py) renders temporary copies with J1/A2 or J4/A3 populated. It omits only the other assembly's models and verifies that the source PCB hash is unchanged. Jumper shunts and optional DIP sockets are omitted from the illustrations; their required positions are in the assembly notes.

The original project has no supplied project-wide license. This file does not relicense that material or imported library content. Physical connector mating, module fit, USB cable clearance and RF performance need real-part checks.

The 2026-11-04 J1 placement uses KiCad's actual back-side footprint flip,
including pads, silk, Fab, courtyard and the connector model. The library
footprint retains its original local pad numbers/geometry. Front/back assembly
views document the resulting contact positions; no model-only inversion or
pad renumbering is used. The socket body centre and all other part positions
are retained. Mating orientation and case clearance still need a physical check.
