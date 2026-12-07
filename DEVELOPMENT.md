# Developing PICOTRON/232/W

This repository is the development home for PICOTRON/232/W 1.0, formerly
Revision D. It does not require the older Enhanced RS232 checkout to build.
Native KiCad files in `hardware/board` are the authoritative editable design.

## Firmware

The inherited pinned Pico SDK 2.2.0 commit, its three submodule commits and
Arm GNU 14.3.Rel1 (GCC 14.3.1) are checked by `build.py`. Set the tool paths:

```sh
export PICO_SDK_PATH=/path/to/pico-sdk
export PICO_TOOLCHAIN_PATH=/path/to/arm-gnu-toolchain-14.3.rel1-x86_64-arm-none-eabi
python3 firmware/pico-w/build.py --publish
```

For the original RP2040 Pico or Pico H, build the serial-only CPC and bench
profiles with the same toolchain. This build requires the SDK and TinyUSB.
It writes `picotron232_pico_cpc.uf2` and `picotron232_pico_bench.uf2` to
`firmware/pico-w/dist/pico-rs232/`.

```sh
python3 firmware/pico-w/build.py --board pico --publish
```

CMake, make, native C compiler and Python are required. Optional `CMAKE`,
`PIOASM_DIR` and `PICOTOOL_DIR` select installed build helpers. The SDK can
build its own helpers if a native C++ compiler is available. The default Pico W outputs
are `firmware/pico-w/dist/picotron232w_cpc.uf2` and
`firmware/pico-w/dist/picotron232w_bench.uf2`.

The checks cover the register protocol, USB setup/status, flash journal and
migration, safety model, Wi-Fi driver adapter, PerryNet, concurrent queues,
assembled PIO, GPIO provenance, SRAM layout and RP2040 UF2 format.
[Latest release evidence](docs/RELEASE-1.0.md).

## CPC programs

```sh
python3 software/diagnostics/build_disk.py
python3 software/nettest/build_disk.py
python3 software/pico4ewenterm/build.py
```

The first two use the local shared formatter in `software/common`. Keep BASIC
sources ASCII with CRLF and a trailing CP/M EOF byte; the builders validate
them. PICO4EWEN uses RASM. Its first standalone application version is 1.0.0; CPC filenames use `PICO4EWN` to fit 8.3.
ROM regression tests require a separately built 1984 emulator and legally
obtained CPC ROMs; see each program's tests. The emulator is a test dependency,
not a runtime dependency of the board or a source dependency on the old project.

## KiCad checks, fabrication and renders

With KiCad 10 and its standard symbol/footprint/3D libraries installed:

```sh
kicad-cli sch erc hardware/board/PICOTRON-232-W.kicad_sch --format json --output docs/hardware/review/erc.json --exit-code-violations
kicad-cli sch export netlist hardware/board/PICOTRON-232-W.kicad_sch --format kicadxml --output docs/hardware/review/netlist.xml
kicad-cli pcb drc hardware/board/PICOTRON-232-W.kicad_pcb --format json --output docs/hardware/review/drc.json --schematic-parity --refill-zones --save-board --exit-code-violations
python3 scripts/verify_hardware.py
python3 scripts/verify_rear_edge.py
python3 scripts/hardware_tables.py
python3 scripts/export_hardware.py
python3 scripts/review_hardware.py
python3 scripts/verify_fabrication.py
python3 scripts/render_hardware.py --models /path/to/kicad/3dmodels
python3 scripts/check_release.py --write
```

The review script needs Gerbonara 1.6.3. Export/render scripts accept
`--kicad-cli /path/to/kicad-cli`. `check_release.py` validates standalone links,
branding, portable model/library paths, and refreshes the fabrication ZIP and
checksums with `--write`. Review the actual artwork and reports before publishing.

The inherited schematic/layout generators are also ported under `scripts`.
`board_design.py` uses checked local footprints and preserves UUID generation;
`board_layout.py` is a placement/routing rebuild tool, not a routine export.
Back up the edited native design before intentionally rebuilding it. Existing
copper is not regenerated just to change branding or documentation.

The owner confirmed CPC operation with the J1 edge socket fitted on the back.
Power and bus timing measurements remain open. Record further board tests and
the installed firmware identity in the [hardware validation log](docs/hardware/VALIDATION.md)
and [firmware validation log](firmware/pico-w/VALIDATION.md).
