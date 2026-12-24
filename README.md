![PICOTRON/232/W — RS232 serial interface for Amstrad CPC](picotron232w-logo.png)

# PICOTRON/232/W 1.0

**PICOTRON/232/W by salvogendut 2026**

A through-hole **RS232 and Wi-Fi interface for the Amstrad CPC**, powered by a
Raspberry Pi Pico W / Pico WH. The original **RP2040 Pico / Pico H** can also
run the **RS232-only** firmware on this carrier. This is the standalone successor to Revision D
of Enhanced RS232 for CPC. All new development takes place in this repository.
The [roadmap](ROADMAP.md) records planned network services and next steps.
Version **1.0** carries forward the complete Revision D design and software,
including the USB `sysinst` configuration and live Status screens.

The hardware has a 110 × 100 mm carrier, four interface ICs, a MAX3232 DB9 port,
a socketed Pico W, and alternative MX4/50-contact CPC edge connectors.
The assembly uses through-hole parts and the ready-made Pico module.
The **PJ-002A power jack has plated slots**; older round-hole boards are a
different mechanical revision. The CPC edge socket mounts on the **back**.

The owner traced the original board’s CPC boot failure to fitting the J1 edge
socket on the front. With J1 mounted on the back of the new board, the CPC
boots normally. NETTEST and DIAG passed. PICO4EWN connected to a remote Telnet
server over Wi-Fi and to a local Sun SPARCstation 20 over DB9 RS232. Earlier
MX4 and DB9 loopback results are also recorded. Bus timing and power measurements
remain open.
[Evidence and outstanding checks](docs/hardware/VALIDATION.md).

## Start here

| Task | Files and instructions |
| --- | --- |
| Assemble the board | [Hardware guide](docs/hardware/README.md), [BOM](docs/hardware/BOM.csv), [accessories](docs/hardware/assembly-accessories.csv) |
| Open the design | [KiCad project](hardware/board/PICOTRON-232-W.kicad_pro), [schematic PDF](docs/hardware/schematic.pdf) |
| Check placement and pin numbers | [Front assembly](docs/hardware/assembly-top.svg), [back assembly](docs/hardware/assembly-back.svg), [Pico pinout](docs/hardware/pico-pinmap.csv), [CPC/MX4 contacts](docs/hardware/connector-pinmap.csv) |
| Fabrication files | [Version 1.0 Gerber/drill ZIP](fabrication/PICOTRON-232-W-1.0.zip), [manufacturing notes](fabrication/v1.0/README.txt) |
| Flash a Pico / Pico H for RS232 | [CPC firmware](firmware/pico-w/dist/pico-rs232/picotron232_pico_cpc.uf2), [disarmed bench firmware](firmware/pico-w/dist/pico-rs232/picotron232_pico_bench.uf2), [setup and first test](firmware/pico-w/README.md#plain-pico-rs232) |
| Flash a Pico W / WH for CPC use | [picotron232w_cpc.uf2](firmware/pico-w/dist/picotron232w_cpc.uf2), [flashing and diagnostic guide](docs/hardware/BRINGUP-GUIDE.md) |
| Isolated Pico W / WH bench testing | [picotron232w_bench.uf2](firmware/pico-w/dist/picotron232w_bench.uf2); bus starts disarmed |
| Configure Wi-Fi and startup settings | [USB sysinst setup and live Status](firmware/pico-w/SETUP.md) |
| Reach a DB9 device over Wi-Fi | [Development firmware and TCP bridge setup](firmware/pico-w/SETUP.md#wi-fi-to-rs232-bridge-development-build) |
| Test from CPC BASIC | [DIAG.BAS / disk](software/diagnostics/README.md), [NETTEST.BAS / disk](software/nettest/README.md) |
| Use a terminal on the CPC | [PICOTERM](software/picoterm/README.md): 80-column ANSI/ASCII over Wi-Fi/Telnet or RS232; [PICO4EWEN](software/pico4ewenterm/README.md): Ewenterm port |
| Build and verify | [Development guide](DEVELOPMENT.md), [firmware reference](firmware/pico-w/README.md) |
| See the MSX cartridge version (design study, unbuilt) | [MSX section](#msx-cartridge-design-study), [design notes](docs/msx/README.md) |

## USB setup and status

Firmware **1.0.0** includes the setup UI. Connect the Pico's native USB socket
and open its console (normally `/dev/ttyACM0` on Linux):

```sh
minicom -D /dev/ttyACM0 -b 115200 -8 -o
```

Disable hardware/software flow control and **local echo**. Use an ANSI terminal
of at least 80 × 24 characters. Type `sysinst` and press Enter to configure
Wi-Fi credentials, automatic connection, power-on transport and serial baud.
Choose **S** to save to the Pico, **J** to join the saved network, and **V** for
Status. `sysinst status` opens Status directly: current transport/baud, bus
state, connected AP, signal strength, IP, gateway, DNS and saved configuration.
Passwords remain hidden. [Complete instructions](firmware/pico-w/SETUP.md).

The fixed I/O ports are **`&FBD0` data** and **`&FBD1` control/status**. The
partial decode uses A5=0, A10=0 and A0 as the register selector; aliases remain.
DB9 uses 8N1 with no flow control. CPC reset/control 0 restores RS232 at 115200;
saved power-on preferences apply when the Pico restarts. Wi-Fi can connect
while the CPC stream is set to RS232.
[Protocol and PerryNet compatibility](firmware/pico-w/PERRYNET.md).

## Board views

| Components / edge connector | Back / edge connector | MX4 assembly |
| --- | --- | --- |
| [![Front 3D view](docs/hardware/edge-3d.png)](docs/hardware/edge-3d.png) | [![Back 3D view](docs/hardware/edge-back-3d.png)](docs/hardware/edge-back-3d.png) | [![MX4 3D view](docs/hardware/mx4-3d.png)](docs/hardware/mx4-3d.png) |

These are renders of the native board. Fit one host connector. Optional DIP
sockets and the JP3 shunt are omitted; dimensions and mating fit still need
checks with the purchased parts. Custom models and local KiCad libraries are
included; standard models come from the KiCad 10 library.

## MSX cartridge (design study)

| Component side | Back | Top |
| --- | --- | --- |
| [![MSX cartridge, component side](docs/msx/msx-3d.png)](docs/msx/msx-3d.png) | [![MSX cartridge, back](docs/msx/msx-back-3d.png)](docs/msx/msx-back-3d.png) | [![MSX cartridge, top view](docs/msx/msx-top.png)](docs/msx/msx-top.png) |

**PICOTRON/232/W MSX 0.1** puts the same Pico W, DB9 RS232 port and Wi-Fi on an
MSX cartridge. It is laid out like the MSXhdmi cartridge: Pico across the top,
interface chips in a row above the contacts, signal names printed beside the
fingers.

- **Wi-Fi through Oduvaldo Pavan Junior's ESP UNAPI.** The Pico W presents the
  ESP interface of the SM-X/OCM machines at I/O ports 06h/07h (plus F2h). His
  BIOS and RAM driver, and the UNAPI programs that use them (HGET, TELNET,
  SNTP, MSXHUB and others), should run unmodified.
- **RS232 as a 16550 UART** at 80h, register-compatible with the msx-ram-serial
  card, so its FOSSIL driver and the software built on it work unchanged.
- **Optional ROM:** an SST39SF010A holds the 16 KB UNAPI BIOS. It is
  write-protected unless JP2 is fitted.

**Status: unbuilt.** ERC and DRC are clean, the board is routed and the
Gerbers pass a drill and outline check. No board has been made, nobody has
reviewed the layout, and the MSX firmware is not written yet. Order gold
fingers with a bevelled edge.

[Design notes](docs/msx/README.md) · [schematic PDF](docs/msx/schematic.pdf) ·
[BOM](docs/msx/BOM.csv) · [accessories](docs/msx/assembly-accessories.csv) · [KiCad project](hardware/msx/PICOTRON-232-W-MSX.kicad_pro) ·
[Gerber/drill ZIP 0.1 (unreviewed)](fabrication/PICOTRON-232-W-MSX-0.1.zip) ·
[manufacturing notes](fabrication/msx-0.1/README.txt)

## Photos from the CPC bench

| CPC 464 with interface and DB9 cable | Sun SPARCstation 20 serial console |
| --- | --- |
| [![Interface connected to the CPC 464](docs/photos/20261205_172504.jpg)](docs/photos/20261205_172504.jpg) | [![SPARCstation power-on self-test on the CPC display](docs/photos/20261205_171519.jpg)](docs/photos/20261205_171519.jpg) |

| Aardwolf MUD login | BBS welcome screen | Synchronet BBS |
| --- | --- | --- |
| [![Aardwolf character prompt](docs/photos/20261205_153645.jpg)](docs/photos/20261205_153645.jpg) | [![Bulletin board welcome screen](docs/photos/20261205_163850.jpg)](docs/photos/20261205_163850.jpg) | [![Synchronet login screen](docs/photos/20261205_163932.jpg)](docs/photos/20261205_163932.jpg) |

## Project lineage and licensing

The import is pinned to source commit `c21f7037ae9cb7919a285f4bd32d643b82306b59`.
Project **1.0 / firmware 1.0.0** starts from Revision D firmware 0.5.0 and
USI4EWEN 0.2.0, now renamed **PICO4EWEN 1.0.0**. Its CPC files use
`PICO4EWN` to fit eight-character filenames. The copper, pad geometry, connector mapping and GPIO assignment
are inherited; project identifiers, title blocks and board legends carry the
PICOTRON/232/W name and credit. Gerbers, schematic, assembly drawings and 3D
renders are regenerated from that design.

[Import and compatibility notes](MIGRATION.md), [scoped licenses and credits](LICENSE.md).
Original PICOTRON work uses the [BSD 3-Clause License](LICENSES/BSD-3-Clause.txt).
The banner is the image supplied for this project. Third-party notices and
historical test records are retained separately; historical results are not
new physical tests of the rebranded release.
