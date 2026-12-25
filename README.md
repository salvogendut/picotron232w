![PICOTRON/232/W — RS232 serial interface for Amstrad CPC](picotron232w-logo.png)

# PICOTRON/232/W 1.0

**PICOTRON/232/W by salvogendut 2026**

An **RS232 and Wi-Fi interface for the Amstrad CPC**, built around a Raspberry
Pi Pico W / WH. A plain Pico / Pico H runs the RS232-only firmware on the same
board. The 110 × 100 mm through-hole carrier has a MAX3232 DB9 port and
alternative CPC edge and MX4 connectors. An [MSX cartridge](#msx-cartridge) is
in design, and a [Commodore 128 cartridge](#commodore-128-cartridge) is an
untested prototype.

**Status:** built and working. NETTEST and DIAG pass, and PICO4EWN has reached
a remote Telnet server over Wi-Fi and a Sun SPARCstation 20 over the DB9. Bus
timing and power measurements are still open
([validation](docs/hardware/VALIDATION.md)).

**Assembly:** the CPC edge socket J1 goes on the **back** of the board; on the
front, the CPC doesn't boot. The PJ-002A power jack needs **plated slots**.

## Start here

| Task | Where |
| --- | --- |
| Assemble the board | [Hardware guide](docs/hardware/README.md) · [BOM](docs/hardware/BOM.csv) · [accessories](docs/hardware/assembly-accessories.csv) · [front](docs/hardware/assembly-top.svg) and [back](docs/hardware/assembly-back.svg) assembly · [Pico pinout](docs/hardware/pico-pinmap.csv) · [CPC/MX4 contacts](docs/hardware/connector-pinmap.csv) |
| Order or edit the board | [Gerber/drill ZIP 1.0](fabrication/PICOTRON-232-W-1.0.zip) · [manufacturing notes](fabrication/v1.0/README.txt) · [KiCad project](hardware/board/PICOTRON-232-W.kicad_pro) · [schematic PDF](docs/hardware/schematic.pdf) |
| Flash a Pico W / WH | [picotron232w_cpc.uf2](firmware/pico-w/dist/picotron232w_cpc.uf2) · [bring-up guide](docs/hardware/BRINGUP-GUIDE.md) · for bench tests with the bus disarmed: [picotron232w_bench.uf2](firmware/pico-w/dist/picotron232w_bench.uf2) |
| Flash a Pico / Pico H (RS232 only) | [picotron232_pico_cpc.uf2](firmware/pico-w/dist/pico-rs232/picotron232_pico_cpc.uf2) · [bench image](firmware/pico-w/dist/pico-rs232/picotron232_pico_bench.uf2) · [set-up](firmware/pico-w/README.md#plain-pico-rs232) |
| Set up Wi-Fi and start-up options | [sysinst over USB](firmware/pico-w/SETUP.md) · [Wi-Fi to RS232 bridge](firmware/pico-w/SETUP.md#wi-fi-to-rs232-bridge-development-build) |
| Test from CPC BASIC | [DIAG](software/diagnostics/README.md) · [NETTEST](software/nettest/README.md) |
| Use a terminal | [PICOTERM](software/picoterm/README.md): 80-column ANSI over Telnet or RS232 · [PICO4EWEN](software/pico4ewenterm/README.md) |
| Build and verify | [Development guide](DEVELOPMENT.md) · [firmware reference](firmware/pico-w/README.md) · [roadmap](ROADMAP.md) |

## Quick facts

- **CPC ports:** `&FBD0` data, `&FBD1` control/status
  ([protocol](firmware/pico-w/PERRYNET.md)).
- **DB9:** 8N1, no flow control. A CPC reset brings back RS232 at 115200.
- **Set-up:** connect the Pico's USB port (`/dev/ttyACM0` on Linux), open an
  ANSI terminal of at least 80 × 24 with local echo off, and type `sysinst`.

## Board views

| Components / edge connector | Back / edge connector | MX4 assembly |
| --- | --- | --- |
| [![Front 3D view](docs/hardware/edge-3d.png)](docs/hardware/edge-3d.png) | [![Back 3D view](docs/hardware/edge-back-3d.png)](docs/hardware/edge-back-3d.png) | [![MX4 3D view](docs/hardware/mx4-3d.png)](docs/hardware/mx4-3d.png) |

Fit one host connector, edge or MX4.

## MSX cartridge

| Component side | Back | Top |
| --- | --- | --- |
| [![MSX cartridge, component side](docs/msx/msx-3d.png)](docs/msx/msx-3d.png) | [![MSX cartridge, back](docs/msx/msx-back-3d.png)](docs/msx/msx-back-3d.png) | [![MSX cartridge, top view](docs/msx/msx-top.png)](docs/msx/msx-top.png) |

> [!WARNING]
> **The cartridge is untested on real hardware.** The MSX cartridge and its
> firmware have never been built or run on a real MSX. Of the MSX software,
> only MSX PICOTERM's Telnet side has run on a real machine: a OneChipBook,
> through its built-in ESP-01S Wi-Fi module and UNAPI firmware. Its RS232
> side has run only in an emulator. All of it is provided as is, without
> warranty of any kind. We decline any responsibility for malfunctions, data
> loss, or damage to your MSX, the cartridge, the Pico or anything connected
> to them. Build and use them at your own risk.

**PICOTRON/232/W MSX 0.1** puts the Pico W, the DB9 and Wi-Fi on an MSX
cartridge:

- **Wi-Fi as Oduvaldo Pavan Junior's ESP UNAPI** at ports 06h/07h, so his BIOS,
  driver and the UNAPI programs that use them run unmodified.
- **DB9 as a 16550 UART** at 80h, compatible with the msx-ram-serial FOSSIL
  driver.
- **Optional flash** (SST39SF010A) for the 16 KB UNAPI BIOS.

**Status: unbuilt.** ERC and DRC are clean and the board is routed, but no board
has been made or reviewed. The [firmware](firmware/msx/README.md) builds for
Pico W, Pico 2 W and, RS232 only, Pico and Pico 2. It passes its host tests but
has not run on an MSX.

[Design notes](docs/msx/README.md) · [schematic PDF](docs/msx/schematic.pdf) ·
[BOM](docs/msx/BOM.csv) · [accessories](docs/msx/assembly-accessories.csv) ·
[KiCad project](hardware/msx/PICOTRON-232-W-MSX.kicad_pro) ·
[Gerber/drill ZIP 0.1 (unreviewed)](fabrication/PICOTRON-232-W-MSX-0.1.zip) ·
[firmware](firmware/msx/README.md) · [MSX PICOTERM](software/picoterm-msx/README.md)

## Commodore 128 cartridge

| Component side | Back | Top |
| --- | --- | --- |
| [![C128 cartridge, component side](docs/c128/c128-3d.png)](docs/c128/c128-3d.png) | [![C128 cartridge, back](docs/c128/c128-back-3d.png)](docs/c128/c128-back-3d.png) | [![C128 cartridge, top view](docs/c128/c128-top.png)](docs/c128/c128-top.png) |

> [!WARNING]
> **The C128 cartridge is an untested prototype.** The cartridge, its
> firmware and PICOTERM-128 have never been built or run on a real C128.
> PICOTERM-128 has run only in the [1986](https://github.com/salvogendut/1986)
> emulator, whose PICOTRON/232/W card models the cartridge. All of it is
> provided as is, without warranty of any kind. We decline any responsibility
> for malfunctions, data loss, or damage to your C128, the cartridge, the Pico
> or anything connected to them. Build and use them at your own risk.

**PICOTRON/232/W C128 0.1** puts the Pico W and the DB9 on a Commodore 128
expansion-port cartridge:

- **A SwiftLink/Turbo232-compatible 6551** at `$DE00` (or `$DF00`), so
  SwiftLink terminal programs see an ordinary serial chip. Under CP/M, the Z80
  reaches it at the same addresses.
- **DB9 or Wi-Fi:** a link register switches the 6551's line between the DB9
  and a Hayes-style Wi-Fi modem inside the Pico.
- **PICOTERM-128:** an 80-column Telnet and RS232 terminal for CP/M 3 on the
  VDC display.

**Status: untested prototype.** ERC and DRC are clean and the board is
routed, but no board has been made, reviewed or tested. Check the edge contact
orientation against a real C128 before you power a card. The
[firmware](firmware/c128/README.md) builds for Pico W, Pico 2 W and, RS232
only, Pico and Pico 2. It passes its host tests and PIO bus model but has not
run on a C128.

[Design notes](docs/c128/README.md) · [schematic PDF](docs/c128/schematic.pdf) ·
[BOM](docs/c128/BOM.csv) · [accessories](docs/c128/assembly-accessories.csv) ·
[KiCad project](hardware/c128/PICOTRON-232-W-C128.kicad_pro) ·
[Gerber/drill ZIP 0.1 (unreviewed)](fabrication/PICOTRON-232-W-C128-0.1.zip) ·
[firmware](firmware/c128/README.md) · [PICOTERM-128](software/picoterm-c128/README.md)

## Photos from the CPC bench

| CPC 464 with interface and DB9 cable | Sun SPARCstation 20 serial console |
| --- | --- |
| [![Interface connected to the CPC 464](docs/photos/20261205_172504.jpg)](docs/photos/20261205_172504.jpg) | [![SPARCstation power-on self-test on the CPC display](docs/photos/20261205_171519.jpg)](docs/photos/20261205_171519.jpg) |

| Aardwolf MUD login | BBS welcome screen | Synchronet BBS |
| --- | --- | --- |
| [![Aardwolf character prompt](docs/photos/20261205_153645.jpg)](docs/photos/20261205_153645.jpg) | [![Bulletin board welcome screen](docs/photos/20261205_163850.jpg)](docs/photos/20261205_163850.jpg) | [![Synchronet login screen](docs/photos/20261205_163932.jpg)](docs/photos/20261205_163932.jpg) |

## Licence and history

Original PICOTRON work is under the [BSD 3-Clause License](LICENSES/BSD-3-Clause.txt).
Firmware and third-party parts keep their own terms, listed in
[LICENSE.md](LICENSE.md). PICOTRON/232/W is the standalone successor to
Revision D of Enhanced RS232 for CPC. [MIGRATION.md](MIGRATION.md) records the
import and what changed.
