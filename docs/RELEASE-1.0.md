# PICOTRON/232/W 1.0 release checks

2026-12-05. Project/hardware **1.0**, Pico W firmware **1.0.0**, terminal
**PICO4EWEN 1.0.0**. Source import is pinned in [the manifest](history/import.json).
All new development belongs in this repository. The README uses the supplied banner.

## Deliverables

- Native KiCad project and local `PICOTRON` libraries carry the exact title/credit
  **PICOTRON/232/W by salvogendut 2026**. Previous project/maintainer markings
  are removed from native design and new manufacturing outputs.
- Schematic PDF, numbered assembly SVGs, BOM/pin maps, three complete 3D views,
  Gerbers/drills/maps and the fabrication ZIP are regenerated.
- Firmware is rebuilt as `picotron232w_cpc.uf2` (automatic CPC arming) and
  `picotron232w_bench.uf2` (disarmed bench). Both have `sysinst`, live Status,
  persistent Wi-Fi/startup configuration, RS232 and PerryNet.
- The terminal is rebuilt as **PICO4EWEN**. CPC storage uses **`PICO4EWN`** to
  fit eight-character names: the BAS loader, BIN and DSK all match. Install the
  new loader together with the binary and charset, or use the complete disk.
- DIAG and NETTEST remain ASCII/CRLF/CP-M-EOF BASIC programs with DATA disks.

## Automated and visual checks

| Check | Result / evidence |
| --- | --- |
| KiCad 10.0.8 ERC | 0 violations; [report](hardware/review/erc.json) |
| DRC, refilled zones, schematic parity | 0 violations, 0 unconnected items, 0 parity errors; [report](hardware/review/drc.json) |
| Independent hardware pin/package checks | PASS; [connectivity](hardware/review/connectivity.txt), [rear connector](hardware/review/rear-edge.txt) |
| Electrical/physical design invariance | 1302 segments, 59 vias, 41 footprints unchanged except library identifiers; zone shapes unchanged; [comparison](hardware/review/migration-geometry.json) |
| Fabrication drill/profile checks | 364 round PTH, 3 PTH slots, 0 NPTH; [report](hardware/review/fabrication.txt) |
| Firmware build and host tests | Both targets PASS with pinned SDK/toolchain; [build](../firmware/pico-w/review/build.txt), [artifact checks](../firmware/pico-w/review/binaries.txt) |
| Firmware logic | Register/safety, Wi-Fi adapter, 186 PerryNet checks, flash journal migration, sysinst/Status, concurrent queues, PIO and SRAM placement PASS |
| CPC diagnostics ROM cases | 12 PASS; [report](../software/diagnostics/review/emulator.json) |
| CPC network ROM cases | 8 PASS; [report](../software/nettest/review/emulator.json) |
| PICO4EWEN shipped-binary groups | 21 PASS; [report](../software/pico4ewenterm/review/client-tests.json) |
| PICO4EWEN CPC ROM cases | 13 PASS across 464/664/6128 and failure/retry/serial scenarios; [report](../software/pico4ewenterm/review/rom-tests.json) |
| Relative software benchmark | Safe/Fast retained; [report](../software/pico4ewenterm/review/performance.json) |
| Artwork | Schematic, front/back assembly, Gerber legends and complete board renders visually reviewed |

The zone refill removed one exactly collinear redundant vertex; it did not
change the ground-plane shape. Firmware build tools and emulator tests are
software checks, not tests of a newly flashed physical Pico or manufactured PCB.
Older dated validation files retain the version and board names actually tested.

## Compatibility and remaining work

Ports remain **FBD0/FBD1**, with the same partial decode, pins and reset behavior.
Settings records remain compatible with predecessor 0.4.0/0.5.0. The control-31
`REV:D` identity field is intentionally retained as a legacy wire alias; its
firmware field is now 1.0.0. USB status/setup and program metadata use PICOTRON.

On 2026-12-06 the owner reported that the newly assembled board passed NETTEST
and DIAG, and PICO4EWN connected over both Telnet and DB9 RS232. The CPC booted
with J1 fitted on the back. The owner did not report the installed UF2 version.
Intermittent Wi-Fi joins on earlier hardware, measured bus timing, power checks
and sustained Fast-mode traffic remain open in the
[hardware roadmap](hardware/VALIDATION.md) and
[firmware validation](../firmware/pico-w/VALIDATION.md).
