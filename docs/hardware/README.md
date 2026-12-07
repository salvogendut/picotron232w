# PICOTRON/232/W 1.0 hardware

PICOTRON/232/W inherits the former Revision D design. It keeps the CPC edge/MX4 and DB9 RS232 interfaces and replaces the
separate Wi-Fi modules with an **RP2040 Pico W / Pico WH**. It has **41 PCB
footprints**, including four bare test pads and both alternative host connectors,
versus 72 in C. The carrier is **110 × 100 mm**, with a recess under the antenna;
C is 140 × 115 mm. Carrier assembly remains entirely through-hole.

**This is a checked, routed engineering prototype.**
[Experimental Pico W bus/RS232 firmware and UF2s](../../firmware/pico-w/README.md)
are now supplied, with USB diagnostics and three onboard LED startup flashes.
Version 0.2.0 also provides passive Wi-Fi scanning with the CPC bus disarmed;
repeated scans and DB9 loopback through 115200 baud passed on the owner's board.
Version 0.4.0 adds an RS232/Wi-Fi selector and a [PerryNet v1 backend](../../firmware/pico-w/PERRYNET.md),
following 0.3.0 association/DHCP and identity. A 0.4.0 USB session connected
successfully. An initial CPC-only run failed; the owner later reported a connection
and IP on NETTEST's first try there. The earlier failure remains unexplained. On 2026-11-29 the owner confirmed
both CPC diagnostic P and the 256-byte DB9 loopback L passed on real hardware.
The original board booted through MX4. Its front-mounted J1 prevented boot
through the edge connection. On the new board the owner fitted J1 on the back,
confirmed normal CPC boot and ran both Wi-Fi Telnet and DB9 serial sessions.
Power and bus timing measurements remain open. [New board test results](VALIDATION.md#new-board-cpc-tests).
The ESP8266 PerryNet images cannot run on Pico W.
Earlier revisions remain in the predecessor repository. The hardware
comparison below documents the design simplification that produced this board.
The current firmware and terminal are PICOTRON/232/W 1.0.0 and PICO4EWEN 1.0.0;
the earlier dated tests used the predecessor hardware and firmware.

- [KiCad project](../../hardware/board/PICOTRON-232-W.kicad_pro), [schematic PDF](schematic.pdf)
- [Numbered assembly drawing](assembly-top.svg), [BOM](BOM.csv), [socket/shunt accessories](assembly-accessories.csv)
- [Pico physical pins](pico-pinmap.csv), [CPC/MX4 contacts](connector-pinmap.csv)
- [Prototype fabrication archive](../../fabrication/PICOTRON-232-W-1.0.zip)
- [Validation](VALIDATION.md), [sources](SOURCES.md), [Firmware contract](../../firmware/HARDWARE-CONTRACT.md)
- [Firmware and diagnostic guide](BRINGUP-GUIDE.md): flashing, Minicom, CPC tests, port map and Wi-Fi commands
- [Roadmap after the diodes arrive](VALIDATION.md#roadmap-after-d1d2-arrive): power checks, disarmed CPC power-on, measured bus qualification, then BASIC/terminal tests

| CPC edge socket | MX4 header |
| --- | --- |
| [![PICOTRON/232/W edge assembly](edge-3d.png)](edge-3d.png) | [![PICOTRON/232/W MX4 assembly](mx4-3d.png)](mx4-3d.png) |

Renders of the actual PCB, with one host connector populated. Socketed Pico WH
model; optional IC sockets and the JP3 shunt are not shown. RN1 uses a generic
DIP16 body model. [Model/library provenance](../../hardware/board/lib/PROVENANCE.md).

## What was removed

| Function | Revision C | Revision D |
| --- | --- | --- |
| Wi-Fi | ESP-01S or D1 mini, separate sockets and support parts | On the Pico W |
| Serial destination | Two three-position jumper headers | Fixed DB9 UART; Wi-Fi destination becomes firmware logic |
| 3.3 V supply | External MCP1826S regulator | Pico W physical pin 36, its regulated 3.3 V output |
| Supply isolation | Four carrier Schottky diodes | Two, plus the Pico W's existing USB diode |
| WAIT pull-down | Q1, base resistor and base discharge resistor | One otherwise-unused U3 channel, permanently low data input and controlled output enable |
| Eight data damping resistors | Eight axial resistors | One DIP16 isolated resistor array, still eight separate 33 Ω elements |
| Carrier ICs, excluding module | Five | Four |
| PCB footprints, including alternatives/test pads | 72 | 41 |

The deleted references are A2/A3, J3, JP1/JP2/JP4, SW1/SW2, U5, Q1,
R1/R2/R8–R11/R14–R16, D3/D4 and C3/C12/C13. RN1 replaces R19–R26.
References otherwise follow C to ease comparison; numbering intentionally has gaps.
With one host connector fitted and no parts on the four test pads, D has
36 populated BOM entries, counting the Pico module/socket location as one entry.
Socket strips and optional IC sockets are listed separately.

## Why four ICs remain

U1 **SN74LVC245AN** translates and disconnects the eight-bit CPC data bus.
U2 **SN74LVC244AN** translates eight address/control inputs. U3, another
**SN74LVC244AN**, translates CLK and READY, buffers the UART/LED paths and sinks
READY when requested. There are ten host input signals in addition to the data
bus; removing U3 would require changing that interface or adding other translators.
RP2040 GPIOs are not 5 V tolerant.

U4 **MAX3232EPE+** generates/receives the bipolar RS232 signals for the DB9.
The Pico's UART produces 3.3 V logic, so it cannot replace this line transceiver
or its four charge-pump capacitors. Use the specified parts; ordinary HC/HCT
logic and 5 V MAX232 substitutions are not supported.

## WAIT and reset — different from C

**GP22 LOW asserts WAIT; HIGH releases it.** R3 pulls this signal high while
the Pico is undriven. It drives U3 pin 19 (bank-2 output enable). U3 pin 11 is
hard grounded, and its output, pin 9, connects to READY. Thus the carrier can
only drive READY low or disconnect; it never actively drives READY high.
The other bank-2 inputs are grounded and unused outputs are unconnected.
The specified LVC244 permits up to 5.5 V on a disabled output and provides Ioff
protection at zero supply. This is a three-state implementation of a low-only
driver; it is not an arbitrary push-pull output tied onto READY.

Bank 1 stays enabled for CLK, READY sensing and UART. R4 defaults the data
transceiver to disabled; R5 defaults its direction to CPC-to-Pico. R17 holds
the **Pico-side TX buffer input** high during reset. The external 10 kΩ pullups
override the RP2040's reset pulldowns. Firmware must set safe output latches
before changing GPIO direction.

There is no independent WAIT timeout, bus-strobe guard or CPC-reset interlock.
The PIO firmware must qualify every cycle, release READY and disable U1 on
reset/fault. Neither firmware for another revision nor a generic Pico W demo
should be used while attached to a CPC. See the [firmware contract](../../firmware/HARDWARE-CONTRACT.md).

## Power

JP3 enables CPC power through D1. J5 is now the **PJ-002A**, accepting regulated
**5 V, centre positive, 5.5/2.1 mm** through D2. Both diodes feed Pico VSYS,
physical pin 39. The Pico W's onboard Schottky diode isolates USB VBUS from
VSYS, so a second carrier diode is unnecessary. VBUS pin 40 is not connected
on the carrier. The Pico's 3.3 V output, physical pin 36, powers all four ICs,
the LEDs and pull resistors. Do not connect a second regulator to this output.

**Unlike C, USB alone now powers the complete carrier.** Removing JP3 only
disconnects the CPC supply path; unplug USB and external 5 V as well before
moving modules or plugging/unplugging the CPC connection. The isolation diodes
prevent direct supply-rail backfeed; they do not provide galvanic isolation or
guarantee safe arbitrary firmware on a powered carrier with an unpowered host.

The Pico W datasheet recommends keeping external 3.3 V loads below 300 mA,
with actual capacity depending on VSYS and module load. Use a **100 mA carrier
load allowance as a design budget**, not a measured current or guaranteed
worst-case result. Check the loaded RS232 driver, bus loading, Wi-Fi bursts,
rail ripple, cold startup and USB inrush with C1/C2 fitted. C1/C2 retain the
100 µF low-ESR bulk capacitors; C8–C11 provide local 100 nF bypassing.
Start from a current-limited external 5 V source with JP3 open; establish
the CPC/backplane current budget before enabling host power.

## Assembly

**Fit J1 on the back of the PCB**, opposite the Pico and all other components.
J4 stays on the front. See the [front drawing](assembly-top.svg),
[back drawing](assembly-back.svg) and [back render](edge-back-3d.png).
With the J1 edge at the top, the back view reads 1, 3, …, 49 left-to-right
in the outer row and 2, 4, …, 50 in the inner row. The front view reads both
rows right-to-left. The square pad is contact 1 (front coordinates
X = 135.48 mm, Y = 55.00 mm). Contact numbers and electrical functions are
unchanged; their physical positions are mirrored with the footprint.

This 2026-11-04 correction includes new copper routing and fabrication files.
Use the complete updated package; it is not an instruction to reverse a socket
on an older fabricated board. Confirm actual CPC +5 V/ground contact continuity
and case clearance before powering a prototype. All other component positions
and the revision's circuit/firmware contract are retained.


- Fit **J1 or J4**, not both as a pass-through. J1 is EDAC 395-050-520-201.
  J4 is the keyed right-angle 2×25 header. **MX4 pad = 51 − CPC edge contact**;
  check the numbered drawing and actual cable/key orientation.
- A1 is **Pico WH**, or an RP2040 Pico W with male headers, in two 1×20 female
  sockets, 17.78 mm apart. USB faces left/inward; the antenna faces the right
  edge. An RP2040 Pico / Pico H uses the same socket with the
  [RS232-only firmware](../../firmware/pico-w/README.md#plain-pico-rs232).
  The owner confirmed operation on a [physical plain Pico](VALIDATION.md#plain-rp2040-pico).
  The Pico W antenna
  has a 14 mm-wide board-edge recess extending at least 9 mm under its end,
  with a no-copper/no-via rule area on both layers. Keep supports and metal
  clear too. Check USB plug access with real parts.
- RN1 is **Bourns 4116R-1-330LF**, eight **isolated** 33 Ω resistors in DIP16,
  ±1 Ω. The pairs are 1–16, 2–15, 3–14, 4–13, 5–12, 6–11, 7–10 and 8–9.
  A bussed array would short data lines together. Match its pin-1 mark to the
  square pad; do not substitute an unrelated resistor-pack pinout.
- U1/U2/U3 are DIP20; U4 and RN1 are DIP16, all 7.62 mm row spacing. Optional
  sockets ease servicing. D1/D2 cathode bands go to square pad 1. Electrolytic
  capacitor positive leads go to square pad 1.
- J5 uses the **PJ-002A plated-slot footprint**, updated 2026-11-26: pin 1
  needs a 3.5 × 1.0 mm slot and pins 2/3 need 3.0 × 1.0 mm slots. The copper
  pads have 0.5 mm margins. Its position and centre/sleeve/switch wiring are
  unchanged. Earlier D boards with three Ø1.6 mm holes were made for PJ-102AH
  and do **not** accept PJ-002A's wide tabs. This update requires new PCB
  fabrication; use a matching PJ-102AH or a secured wired adapter on an older
  board. Revision C retains its separate PJ-102AH footprint.
- D5 PWR, D6 TX and D7 RX: cathode pad 1, **anode pad 2 marked +**. Use efficient
  3 mm red/green LEDs with 2.2 kΩ resistors. TX/RX indicate low UART bits on the
  DB9 path, without pulse stretching; they do not indicate Wi-Fi traffic.
- J2: male DB9 with DCE signals, **2 TX OUT, 3 RX IN, 5 GND**, grounded shield.
  No RTS/CTS. Confirm the cable by signal direction, not connector gender.
- SW3 resets the Pico. J6 is **1 GND, 2 GP26, 3 GP27, 4 GP28**, 3.3 V only.
  TP1 GND, TP2 BUS_DISABLE, TP3 WAIT_EN_n, TP4 READY are bare test pads.

Two-layer, 1.6 mm FR-4, nominal 1 oz copper. No mounting holes or CPC enclosure
model are supplied; real connector fit, board support, RF behavior and cable
strain relief remain to be checked. The owner's assembled board has now passed
[USB-powered DB9 loopback through 115200 baud](../../firmware/pico-w/VALIDATION.md#powered-usbrs232-test);
CPC bus and electrical qualification remain outstanding. No fabrication order
was placed by the agent.
