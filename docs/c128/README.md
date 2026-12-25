# PICOTRON/232/W C128 — untested prototype 0.1

A Commodore 128 expansion-port version of PICOTRON/232/W: a Raspberry Pi Pico
on a cartridge board, with the same DB9 RS232 port and, on a Pico W or
Pico 2 W, Wi-Fi. The C128 sees a SwiftLink/Turbo232-compatible 6551 serial
chip. Its line goes either to the DB9 or to a Hayes-style Wi-Fi modem inside the Pico.

| Component side | Back |
| --- | --- |
| [![C128 cartridge, component side](c128-3d.png)](c128-3d.png) | [![C128 cartridge, back](c128-back-3d.png)](c128-back-3d.png) |

[![Top view](c128-top.png)](c128-top.png)

> [!WARNING]
> **The cartridge is an untested prototype.** The C128 cartridge, its
> firmware and its software have never been built or run on a real C128 or
> C64. All of it is provided as is, without warranty of any kind. We decline
> any responsibility for malfunctions, data loss, or damage to your C128 or
> C64, the cartridge, the Pico or anything connected to them. Build and use
> them at your own risk.

**Status: untested prototype.** Scripts generate the schematic and a routed
two-layer PCB, and KiCad ERC/DRC check them ([results](#checks)). Nothing has
been fabricated or measured. The 0.1 silkscreen, schematic and manufacturing
notes still call this revision a design study. The
[firmware](../../firmware/c128/README.md) builds for Pico, Pico W, Pico 2 and
Pico 2 W and passes its host tests and PIO bus model. It has not run on a
C128. The CPC and MSX boards are unchanged.

- [KiCad project](../../hardware/c128/PICOTRON-232-W-C128.kicad_pro), [schematic PDF](schematic.pdf), [BOM](BOM.csv),
  [sockets, shunts and DB9 hardware](assembly-accessories.csv)
- [Gerber/drill ZIP 0.1](../../fabrication/PICOTRON-232-W-C128-0.1.zip) and [manufacturing notes](../../fabrication/c128-0.1/README.txt): unreviewed, for a prototype order only
- Generators: [`c128_design.py`](../../scripts/c128_design.py) (schematic, library, placement, BOM, accessories),
  [`c128_layout.py`](../../scripts/c128_layout.py) (board, routing hand-off, ground planes),
  [`c128_render.py`](../../scripts/c128_render.py) (renders),
  [`c128_fabrication.py`](../../scripts/c128_fabrication.py) (Gerbers, drills, zip, drill/outline check)

> [!CAUTION]
> **Check the contact orientation against a real C128 before you power the
> card.** The edge was laid out from the open128 C128 board files: contact 1
> (GND) at the left of the component side, seen from above with the contacts
> pointing toward the computer. The +5 V contacts are 2 and 3. A card that is
> wrong, or inserted upside down, puts +5 V on the data lines. Measure
> continuity from contacts 1/22/A/Z to the C128's ground and from 2/3 to its
> +5 V before plugging in.

## What it does

1. **A SwiftLink/Turbo232-compatible 6551** at **$DE00** (I/O1, default) or
   **$DF00** (I/O2, JP2), interrupting on **/NMI** like a SwiftLink (or
   /IRQ, JP3). Programs that drive a SwiftLink or Turbo232 should work
   unchanged. None has been tried with this card yet. The SwiftLink's crystal
   doubles every rate in the 6551 table, so control value 1111 is 38400 bps.
   Control 0000 selects the Turbo232 enhanced-speed register at +7: 57600,
   115200 or 230400 bps.
2. **A link switch.** The same 6551 talks either to the **DB9** (DCE wiring,
   as on PICOTRON/232/W) or, on a Pico W / Pico 2 W, to a **Wi-Fi Hayes
   modem**: `ATDT host:port` opens a Telnet or raw TCP connection, `+++`
   returns to command mode, and dropping DTR hangs up. BBS terminal programs
   dial it like a modem. The firmware README lists
   [the commands](../../firmware/c128/README.md#hayes-modem). On a Pico or Pico 2
   without Wi-Fi the 6551 always uses the DB9.
3. **The Z80 side.** In CP/M mode the C128's Z80 reaches the same registers
   with `IN`/`OUT` and BC = $DExx. PICOTERM-128, a CP/M terminal for this
   card, uses this.

The card leaves /GAME and /EXROM open, so the C128 starts normally (no C64
mode, no boot ROM). On a C64 it should behave the same way, minus CP/M.

## Register map

The card decodes A0–A4 inside the selected page. The eight registers repeat
every 8 bytes, as on a Turbo232, so $DE00, $DE08, $DE10 and $DE18 are the same.

| Offset | Read | Write |
| --- | --- | --- |
| +0 | received data | transmit data |
| +1 | status: 0 parity error, 1 framing error, 2 overrun, 3 receive full, 4 transmit empty, 5 DCD (1 = no carrier), 6 DSR, 7 interrupt (cleared by this read) | programmed reset |
| +2 | command: 0 DTR, 1 receive interrupt off, 2–3 transmit control, 4 echo, 5–7 parity | same |
| +3 | control: 0–3 rate, 4 internal clock, 5–6 word length, 7 two stop bits | same |
| +4 | PICOTRON link: 0 link (0 DB9, 1 modem), 1 CTS flow on the DB9, 2 Wi-Fi board, 3 Wi-Fi joined, 4 modem online, 5 DB9 CTS asserted | bit 0 link, bit 1 CTS flow, bit 7 also keep both as the power-on setting |
| +5, +6 | `P`, `T` (50h, 54h): card signature | ignored |
| +7 | Turbo232 enhanced speed: bits 0–1 (00 230400, 01 115200, 10 57600), bit 2 = enhanced mode on | speed, only while control selects 0000 |

A real SwiftLink mirrors +0…+3 at +4…+7, and a Turbo232 leaves +5 and +6
unused, so reading `PT` there identifies this card. The link register's power-on
setting is also set from the USB console (`link db9`, `link modem`). For
example, `POKE 56836,129` in BASIC selects the modem and keeps it.

On the DB9 the 6551's DCD and DSR always read "asserted": the port has no
such pins. RTS goes out on DB9 pin 8, and CTS comes in on pin 7. The transmitter
waits for CTS only when link bit 1 is set, because an unconnected CTS line
reads "not ready". In modem mode DCD follows the connection (`AT&C1`, the
default).

## Hardware

Through-hole, like PICOTRON/232/W: 45 parts on a 57.8 × 104.4 mm two-layer
board that plugs straight into the expansion port, contacts toward the
computer and the DB9 at the far end.

| Ref | Part | Job |
| --- | --- | --- |
| A1 | Pico W / WH (Pico, Pico 2, Pico 2 W also fit) | Bus service in PIO; Wi-Fi modem, USB console |
| U1 | SN74LVC245AN | Data D0–D7. Faces the Pico by default (R1). GP21 HIGH turns it toward the C128 during the card's own reads |
| U2 | SN74LVC244AN | A0–A4, PHI2 and the two strobes to 3.3 V |
| U3 | 74HCT138 (5 V) | Enabled by PHI2 and the page chosen with JP2, A = R/W: Y1 is the read strobe, Y0 the write strobe |
| Q1 | 2N3904 | Open-collector /NMI or /IRQ (JP3) from GP22 |
| U4, J2 | MAX3232 (or SP3232EEP), DB9 male | TX, RX, RTS, CTS. The DB9 is wired DCE as on PICOTRON/232/W: 2 out, 3 in, 7 RTS in, 8 CTS out |
| R6, R7 | 4.7k / 10k | /RESET to 3.3 V for GP20 |
| D1, JP1 | 1N5819, jumper | Port +5 V to Pico VSYS. USB feeds VSYS through the Pico's own diode |
| D2–D5 | LEDs | Power; DB9 TX/RX (on the UART lines, as on PICOTRON); **white Wi-Fi** on GP28, blinking with traffic |
| SW1 | push button | Pico RUN (resets the Pico, not the C128) |

### Jumpers

| Jumper | Setting |
| --- | --- |
| JP1 | Fitted: the port powers the Pico. Open: USB only |
| JP2 | 1-2 I/O1 $DE00 (default), 2-3 I/O2 $DF00. Open: the card stays off the bus. $DF00 is also where a 17xx REU sits, so keep 1-2 with an REU |
| JP3 | 1-2 /NMI (SwiftLink default), 2-3 /IRQ |

### Pico pins

| GPIO | Signal | GPIO | Signal |
| --- | --- | --- | --- |
| GP0, GP1 | UART0 TX, RX (DB9) | GP18 | IOWR_n (U3 Y0 via U2) |
| GP2, GP3 | CTS in, RTS out (LOW = asserted) | GP19 | IORD_n (U3 Y1 via U2) |
| GP4–GP11 | D0–D7 (via U1) | GP20 | RESET_n (divider) |
| GP12–GP16 | A0–A4 (via U2) | GP21 | BUS_DIR: HIGH turns U1 toward the C128 |
| GP17 | PHI2 (via U2) | GP22 | INT_EN: HIGH asserts /NMI or /IRQ |
| | | GP28 | Wi-Fi LED |

### Bus timing

The C64/C128 bus gives the CPU the second half of each cycle (PHI2 high). The
VIC uses the first half. A PIO state machine waits for the read strobe,
sends A0–A4 to two chained DMA channels and gets the register's table entry
back. It then turns U1 and drives D0–D7 until PHI2 falls, with no CPU code
involved. The [PIO model](../../firmware/c128/tests/test_pio.py) runs the
assembled programs against the card's gate delays and 6502 timing:

| Pico | Data on the bus after PHI2 rises | Needed by (1 MHz, NTSC / PAL) | Released after PHI2 falls |
| --- | --- | --- | --- |
| RP2040, 125 MHz | 219–347 ns | 389 / 407 ns | 58–59 ns |
| RP2350, 150 MHz | 189–296 ns | 389 / 407 ns | 49–51 ns |

The ranges cover a DMA fetch of 8 to 24 system clocks. A write keeps the
last sample taken while PHI2 was still high, because the 6502 holds write
data only about 10 ns after PHI2 falls, less than U3's delay.

**Assumption to verify: 2 MHz mode.** In FAST mode the C128 is believed to
stretch I/O cycles to 1 MHz (for the CIAs and SID), which would let the card
keep the timing above. If it did not, a 2 MHz cycle would leave about 194 ns,
and only a Pico 2 with a fast DMA fetch would meet that. Measure this on a real
C128 before relying on FAST mode with the card.

### Physical notes

- **Edge contacts:** order ENIG or hard gold with a bevelled edge on a 1.6 mm
  board. Contacts 1–22 are on the component side and A–Z on the back. Pour,
  tracks and vias stay off the contact zone.
- **Antenna:** the Pico W's antenna end overhangs a recess in the left edge,
  with no copper, tracks or vias there.
- **No shell:** the card has no mounting holes. Support the DB9 cable so it
  cannot lever the card in the port.

## Firmware

[`firmware/c128`](../../firmware/c128/README.md) has its own build and tests.
It follows the MSX firmware's structure: copy_to_ram, the settings journal,
the USB console, and the lwIP glue on the Wi-Fi boards.

- `c128_bus.pio` + DMA answer reads from a 32-entry register table. A second
  state machine reports each read after it ends, and a third captures
  writes. Core 1 applies the side effects, runs the 6551 model and moves
  bytes between the DB9 UART and its buffers.
- `acia.c` models the 6551 with SwiftLink rates and the Turbo232 extension.
  Received bytes reach the C128 no faster than one per character time at
  the programmed rate, as from a real 6551, so NMI-driven terminal software
  sees the timing it expects.
- `modem.c` is the Hayes modem: AT commands, dialling through lwIP, the
  `+++` escape, DTR hang-up, Telnet negotiation (`ATNET1`, default) or raw TCP
  (`ATNET0`).

## Software and licences

- Everything here is original and follows the repository's licences:
  GPL-3.0-or-later firmware and BSD-3-Clause for other original work
  ([LICENSE.md](../../LICENSE.md)).
- The 6551 model was written from the data sheet and the cartridges'
  documented behaviour. VICE was read for behaviour only, and none of its code
  is used. The contact order comes from open128's board files, which were read
  for reference only.

## Checks

Run on KiCad 10.0.8 with Freerouting 2.5.0.

| Check | Result | Report |
| --- | --- | --- |
| ERC | 0 errors, 0 warnings | [erc.rpt](review/erc.rpt) |
| Netlist | 45 parts, 102 nets, 238 pin-to-net links | [netlist.xml](review/netlist.xml) |
| Freerouting | complete, 0 unrouted | [routed.ses](review/routed.ses) |
| DRC, before the finish step | one starved thermal on a GND pad | [drc-pre.rpt](review/drc-pre.rpt) |
| DRC, final, with schematic parity | **0 violations, 0 unconnected pads, 0 footprint errors** | [drc.rpt](review/drc.rpt) |
| Gerbers and drills | 241 plated and 0 non-plated holes match the PCB pads and vias; outline closed, same vertices as the PCB | [`c128_fabrication.py`](../../scripts/c128_fabrication.py) |

The routed board has 786 track segments and 54 vias, with ground pours on
both layers. The DB9's mounting holes are plated and tied to ground, so the
drill file has no non-plated holes.

These are tool checks only. Nobody has reviewed this layout or built the card.

## Open decisions

1. **2 MHz mode** (see [Bus timing](#bus-timing)): if I/O is not stretched,
   the card needs either a faster read path or "use SLOW mode" in the docs.
2. **Default interrupt line:** /NMI matches the SwiftLink and its software.
   /IRQ would let the Z80 see interrupts under CP/M, but SwiftLink programs
   expect /NMI.
3. **Pico W or Pico 2 W?** Same footprint, and the firmware builds for both.
   The Pico 2 W has more margin in the bus timing and much more free RAM.

## Reproduce

```sh
python3 scripts/c128_design.py
K="flatpak run --command=kicad-cli org.kicad.kicad"
$K sch export netlist hardware/c128/PICOTRON-232-W-C128.kicad_sch --format kicadxml --output docs/c128/review/netlist.xml
sed -i "s|$PWD/||g" docs/c128/review/netlist.xml   # drop the local path
$K sch erc --severity-all hardware/c128/PICOTRON-232-W-C128.kicad_sch --output docs/c128/review/erc.rpt
P="flatpak run --command=python3 org.kicad.kicad"
$P scripts/c128_layout.py                                   # place, export unrouted.dsn
java -jar freerouting-2.5.0.jar -de docs/c128/review/unrouted.dsn -do docs/c128/review/routed.ses -mp 60
$P scripts/c128_layout.py docs/c128/review/routed.ses       # import route, ground planes
$K pcb drc --severity-all hardware/c128/PICOTRON-232-W-C128.kicad_pcb --output docs/c128/review/drc-pre.rpt
$P scripts/c128_layout.py finish docs/c128/review/drc-pre.rpt
$K pcb drc --severity-all --schematic-parity hardware/c128/PICOTRON-232-W-C128.kicad_pcb --output docs/c128/review/drc.rpt
$K sch export pdf hardware/c128/PICOTRON-232-W-C128.kicad_sch --output docs/c128/schematic.pdf
python3 scripts/c128_render.py
python3 scripts/c128_fabrication.py
```

Freerouting's result can differ from run to run. The checked-in board is the
reviewed one.
