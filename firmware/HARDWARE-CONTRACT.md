# PICOTRON/232/W Pico W firmware contract

**Experimental bus/RS232 firmware and UF2s are now available in
[pico-w](pico-w/README.md).** They have passed compilation and
software logic tests. Earlier 0.1.0/0.2.0 images passed USB-powered DB9 loopback
through 115200 baud; 0.2.0 passed passive Wi-Fi discovery on the assembled board. Physical
bus timing, current/rail measurements and serial interoperability remain
unqualified. **0.4.0 adds the RS232/Wi-Fi selector and PerryNet v1 transport**,
with software validation. Original burst-transfer modes remain unimplemented.
This document defines implementation requirements for the separately routed
[PICOTRON/232/W](../docs/hardware/README.md). Earlier revisions remain in the predecessor repository.
In particular, **GP22 is active-low on this board** and uses the Pico W's
internal radio rather than an ESP8266 UART module.

| GPIO / physical pin | Function |
| --- | --- |
| GP0/GP1, pins 1/2 | UART0 TX/RX; fixed, U3-buffered MAX3232/DB9 path |
| GP2–GP9 | D0–D7 through U1 and isolated 33 Ω array RN1 |
| GP10, pin 14 | U1 DIR: high means Pico-to-CPC; low is idle |
| GP11, pin 15 | U1 OE_n: high disables the data transceiver; R4 pulls high |
| GP12–GP19 | A0, A5, A10, /M1, /IORQ, /RD, /WR, /RESET |
| GP20/GP21, pins 26/27 | Buffered CLK / actual READY sense |
| **GP22, pin 29** | **WAIT_EN_n: low sinks READY through U3; high releases; R3 pulls high** |
| GP26/27/28 | Spare J6 pins 2/3/4 |
| Physical pin 36 | Regulated 3.3 V output powers carrier electronics |
| Physical pin 39 | VSYS from carrier diode-OR feeds and onboard USB diode |
| Physical pin 40 | VBUS: unconnected on carrier |

[Complete physical map](../docs/hardware/pico-pinmap.csv). The radio uses
internal GP23/24/25/29, which are not these header pins. Do not use plain-Pico
examples that repurpose those pins or drive a supposed GP25 LED.

## CPC bus service

1. Before enabling any GPIO output, preload GP11 high, GP22 high, GP10 low
   and UART TX high. Leave GP2–GP9 input until a qualified read. Initialize
   state, queues, reset detection and watchdog before accepting cycles.
2. Decode `(address & 0x0420) == 0`, /IORQ low, /M1 high and /RESET high.
   A0 selects the register. Require the correct /RD or /WR strobe, exclude
   interrupt acknowledge, and keep checking host reset during an active cycle.
3. Assert WAIT by driving **GP22 low**, early enough for the Z80 sampling
   edge. Budget LVC input delay, RP2040 synchronizers, PIO instructions and
   U3 output-enable delay. The initial assertion must not wait on a CPU IRQ,
   network operation, USB callback, FIFO push or blocking DMA transfer.
4. Disable U1 before direction changes. Writes use input data GPIOs/DIR=0;
   reads prepare output data/DIR=1 while U1 is disabled, then enable only for
   the selected read. Release the data bus promptly when the strobe ends.
5. Release own WAIT with **GP22 high** once the transfer is ready. Account
   for other devices holding READY low and retain data for the required hold
   interval. Do not retrigger a selected cycle while its strobe remains active.
6. On CPC reset, loss of service or fault, disable U1 and release WAIT. Test
   watchdog reset, PIO stalls, FIFO starvation, USB activity, and host power
   cycles while USB leaves the carrier powered. Pull resistors establish safe
   states only when GPIOs are undriven; they cannot override stuck firmware.

U3 bank 2 is a low-or-high-impedance driver: its data inputs are hard grounded.
No firmware setting can make that channel drive READY high. It still has no
independent timeout or reset interlock. Actual timing and release behavior
must be measured; static net checks do not implement a bus controller.

## Wi-Fi and serial behavior

The UART now stays connected to DB9. Selecting a Wi-Fi destination must route
bytes/commands inside the Pico firmware; it requires no physical jumper.
Do not mirror data onto DB9 by default in Wi-Fi mode. Preserve binary data,
bounded queues, reported baud settings and original USIFAC register behavior.
Use the original PIC audit as evidence when recovering semantics; do not copy
its confirmed queue/interrupt defects. The backend selection interface is implemented in 0.4.0: control 32 selects
RS232, control 33 selects Wi-Fi, and USB offers `mode rs232` / `mode wifi`.
PerryNet clients need the FBD0/FBD1 CPC transport driver.

Existing `cpc_esp01s` / `cpc_d1mini` PerryNet binaries are **ESP8266 programs**,
not Pico W firmware. A compatible Pico W backend must implement/port the
PerryNet framing, CRC, error and networking behavior, or explicitly specify a
new protocol and corresponding CPC client. These profiles are not AT modems.
Do not claim that installing a generic Wi-Fi terminal establishes compatibility.

The official Pico SDK CYW43 SPI driver allocates **one PIO state machine,
instruction memory, and two DMA channels**. RP2040 has two PIO blocks, each
with four state machines and one shared 32-instruction memory. Reserve the
bus resources explicitly before radio initialization; account for both
instruction memory and DMA ownership. A possible partition is one PIO block
for bus timing and the other for CYW43, but the actual bus program must first
fit and meet its worst-case timing. CPU core separation alone does not isolate
shared memory, DMA, IRQs or flash stalls.

Keep timing-critical bus handlers/data in SRAM where necessary. Association,
DHCP, DNS, reconnects, TCP blocking, USB servicing and flash writes must not
stretch a CPC I/O cycle indefinitely. Buffer network work outside the bus
transaction. Qualification must exercise these paths simultaneously with
back-to-back reads/writes, reset and loss of service.

TX/RX LEDs observe the DB9 UART bits through U3, not Wi-Fi or protocol success.
The onboard Pico W LED can indicate radio/backend state through the CYW43 API;
its operation must not be part of the time-critical bus path.

## Sources and required qualification

- [RP2040 datasheet, PIO chapter](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf)
- [Pico W datasheet, pinout/power/wireless](https://datasheets.raspberrypi.com/picow/pico-w-datasheet.pdf)
- [Official CYW43 PIO SPI driver](https://github.com/raspberrypi/pico-sdk/blob/master/src/rp2_common/pico_cyw43_driver/cyw43_bus_pio_spi.c)
- [Official Pico W board pin definitions](https://github.com/raspberrypi/pico-sdk/blob/master/src/boards/include/boards/pico_w.h)

Required before CPC operation: reviewed PIO code, quantitative worst-case cycle
budget, measured WAIT/data/turnaround traces, reset/fault injection, source
isolation and rail measurements, sustained RS232 and network tests. If PIO
cannot meet the initial WAIT deadline, hardware assistance must be added.

## PerryNet compatibility path

Implemented in **0.4.0**: SLIP, CRC-16/CCITT-FALSE, v1 header/ACK/errors,
512-byte payloads, Wi-Fi settings/status, DNS, eight TCP/UDP channels, two TCP
listeners, pull/push receive, UTC time and asynchronous events. Protocol traffic
uses the existing FBD0/FBD1 byte stream. The USB console remains text-based.
See the [compatibility matrix and usage](pico-w/PERRYNET.md).

The owner's sibling PerryNet source/specification was captured read-only at
base `34621682887c3cc08b527f756176d5fbb5d18346`, including pre-existing local UART
recovery changes. [Hashes and reference codec](pico-w/compat/perrynet/README.md)
identify the target. The Pico backend uses raw lwIP callbacks exclusively on
core 0. Core 1 services the CPC/UART and exchanges bytes through bounded SPSC
queues with a generation handshake for mode/reset changes.

UART settings describe the virtual PerryNet link; DB9 baud is independent.
RESET_DEVICE resets the network service, preserving the CPC controller.
Explicit persistence uses a two-sector journal and at most 16 page-program
attempts per boot; erase happens before bus startup. These platform adaptations
and unavailable ESP diagnostic fields are documented, rather than claiming
identical hardware. Existing clients must supply a CPC port transport; an
ESP8266 firmware binary or PCW application cannot run directly on this hardware.

## Bring-up implementation status — 2026-11-29

Version **0.4.0** implements ordinary FBD0/FBD1 serial semantics, 4096-byte
queues, baud changes through 115200, USB diagnostics and three startup flashes
of the Pico W onboard LED. D5/D6/D7 carrier wiring is unchanged. The separate
`cpc` image requests bus arming automatically; clock/reset/idle gates remain,
and watchdog boots/faults inhibit automatic arming. A bench image starts disarmed.
Control 31 returns revision, firmware version, image and canonical addresses;
control 30 still queries baud. The BASIC diagnostic verifies these replies and
baud restoration, with optional all-byte DB9 loopback.

USB `wifi scan` remains a disarmed-only passive diagnostic. `wifi join` now
supports 2.4 GHz WPA2-Personal association and DHCP while bus service runs on
core 1. `wifi status` displays IP/netmask/gateway/DNS/MAC, and `wifi off`
cancels/disconnects. USB join is RAM-only; PerryNet can explicitly save settings.
The default stream is DB9, with software selection of the PerryNet backend.

PIO0 reserves 32 instructions and all four state machines. CYW43 uses PIO1;
lwIP and the driver run only in the core-0 poll loop. Bus/protocol code remains
in SRAM, baud transitions nonblocking, and the core-0 timeout monitor/watchdog
remain active. Association failures/timeouts tear down radio resources.

0.1.0/0.2.0 passed USB serial loopback and 0.2.0 passed three passive scans.
On 2026-11-28 the owner reports a stable MX4 boot with **0.2.0 bench**, but an
edge-connector boot failure. That fault remains unresolved; the edge connection
should remain unused pending inspection. Those boot observations alone did not
prove active bus traffic. On 2026-11-29 the owner explicitly confirmed real CPC
P and L passes, exercising register/baud control and 256-byte DB9 loopback;
the exact installed image was not supplied. A later 0.4.0 USB inspection
confirmed association/DHCP, PerryNet PING and synchronized network time. The
subsequent CPC-only run failed in a different location. The owner later reported
a connection and IP on NETTEST's first try there; the earlier failure's cause is unknown.
Concurrent CPC/radio traffic and power/timing margins remain unqualified.
See the [validation record](pico-w/VALIDATION.md). The general contract
above remains the target for a complete networking-capable adapter.
