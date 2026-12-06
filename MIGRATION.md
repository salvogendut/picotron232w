# Standalone project 1.0

PICOTRON/232/W takes over all new development of the former Revision D from
`enhanced-rs232-4-CPC`, commit `c21f7037ae9cb7919a285f4bd32d643b82306b59`.
The former project remains an archive of earlier revisions. The import includes
the latest USB `sysinst` setup/status work, formerly firmware 0.5.0.

| Former location | Standalone location |
| --- | --- |
| `hardware/pico-rev-D` | `hardware/board`, project `PICOTRON-232-W`, library `PICOTRON` |
| `docs/pico-rev-D` | `docs/hardware` |
| `firmware/rev-d-bringup` | `firmware/pico-w`; binaries `picotron232w_cpc.uf2` and `picotron232w_bench.uf2` |
| `firmware/REV-D-PICO-W.md` | `firmware/HARDWARE-CONTRACT.md` |
| `software/rev-d-diag` | `software/diagnostics` |
| `software/rev-d-nettest` | `software/nettest` |
| `software/usi4ewenterm` | `software/pico4ewenterm`; application PICO4EWEN, CPC files `PICO4EWN.*` |
| Revision D fabrication | `fabrication/v1.0` and `fabrication/PICOTRON-232-W-1.0.zip` |

Project/hardware version is **1.0**, firmware version is **1.0.0**. PICO4EWEN
starts at **1.0.0**, inheriting USI4EWEN 0.2.0. Install the matching new
`PICO4EWN.BAS`, `PICO4EWN.BIN` and `CHARSET.BIN`, or use the new DSK. Hardware electrical geometry,
placement and routing are retained; visible legends, project/library identifiers
and title blocks are updated. The exact product credit is
**PICOTRON/232/W by salvogendut 2026**. Manufacturing outputs and renders are
regenerated, not simply renamed.

The existing two-sector settings journal and record format remain compatible
with firmware 0.4.0/0.5.0. An ordinary UF2 update preserves settings; full-chip
erasure does not. The `REV:D` token in the CPC control-31 identity reply is
intentionally retained as a **wire compatibility alias** for existing BASIC
probes. It now reports firmware 1.0.0. It is not a PCB/project revision label;
the USB console and setup screens use PICOTRON/232/W. PerryNet HELLO reports
firmware 1.0. The I/O ports and CPC reset behavior remain compatible.

Historical validation records retain the original firmware numbers and
observations. The original board worked through MX4. The owner traced its
edge-connector boot failure to a front-mounted J1 socket and confirmed CPC operation with J1
on the back of the new board. See the [physical test record](docs/hardware/VALIDATION.md#new-board-cpc-tests)
and [release checks](docs/RELEASE-1.0.md).

All imported source paths and original SHA256s are recorded in
[the import manifest](docs/history/import.json). Links to older revisions point
to the immutable upstream snapshot; build, export and rendering workflows use
local files and the documented external toolchains, never the older checkout.
