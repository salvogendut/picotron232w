# PICOTRON/232/W roadmap

## Network services — proposals recorded 2026-12-05

The development firmware implements the TCP–RS232 bridge. The 1.0.0 release
provides PerryNet TCP listeners, incoming-connection events and UART support.
The CPC server application is still planned.

### 1. TCP-to-RS232 bridge

One LAN client can access a serial device connected to the board's DB9. In
`sysinst`, **B** enables or disables the running service, **6** sets the TCP
port, and **V** shows the endpoint. [Build and setup guide](firmware/pico-w/SETUP.md#wi-fi-to-rs232-bridge-development-build).

Example: PC terminal → Wi-Fi → PICOTRON → DB9 at 9600 8N1 → Sun SS20.

- [x] Add an explicit TCP–RS232 bridge mode alongside the existing CPC-facing
  RS232 and Wi-Fi modes. Give the bridge exclusive ownership of the UART while
  active; define how entering/leaving it affects queues and existing sessions.
- [x] Accept one TCP client initially and forward data in both directions.
  Use raw TCP first, preserving every byte value. This is not a Telnet server.
- [x] Add `sysinst` settings for bridge enable/startup mode, listening port
  (default 2323), and supported serial baud rate. Retain the current
  8N1 format and absence of hardware/software flow control for the first version.
- [x] Show mode, connected AP, IP address, listening port, connected peer,
  applied baud rate, traffic counters, and errors/overflows in Status.
- [x] Define bounded buffering, TCP backpressure, UART overflow reporting,
  disconnect/reconnect behavior, and recovery after Wi-Fi loss. Do not promise
  lossless reception from an unrestricted serial sender without flow control.
- [x] Exercise all 256 byte values, traffic in both directions, slow/stalled clients,
  repeated reconnects, and Wi-Fi interruptions in host tests.
- [ ] Run the same traffic and interruption tests on hardware. Test DB9 loopback first, then
  the Sun SS20 at 9600 8N1 and additional supported baud rates.
- [x] Document client setup and use on the local network. Raw TCP is unencrypted.

Optional follow-up: a separate Telnet-aware mode that handles negotiation,
IAC escaping, and newline conventions instead of sending protocol controls
to the attached serial device.

#### Standalone operation without a CPC

Make the bridge usable as a standalone Wi-Fi serial adapter, powered only
through the board's barrel connector. The schematic provides the complete
power path: J5 → D2 → Pico VSYS → regulated 3.3 V for the carrier and MAX3232.
No CPC, CPC clock, or running CPC application should be required.

- [x] Document standalone wiring: regulated **5 V, centre-positive,
  5.5/2.1 mm** supply; D2 fitted with correct polarity; CPC connectors
  disconnected; JP3 open; serial device connected to DB9.
- [x] Save bridge startup mode, Wi-Fi credentials/auto-connect, listening
  port, and UART settings through `sysinst`. After setup, power-on should
  restore those settings, join Wi-Fi, and start listening automatically.
- [x] Keep the CPC bus interface disarmed in standalone bridge mode, with
  its data outputs disabled and WAIT released. Network/UART service must
  not depend on host clock/reset detection or an attached USB console.
- [x] Support unattended reconnection after Wi-Fi loss and clear recovery
  behavior after a reboot. USB remains available for setup and maintenance
  but must not be required for ordinary operation.
- [ ] Validate cold starts and sustained bidirectional serial traffic using
  barrel power alone, with both CPC and USB disconnected. Record supply
  current, rail stability, and the Sun SS20 test results before claiming
  standalone operation is qualified.

### 2. A text service hosted by the CPC

Provide a CPC program that accepts network connections and offers its own
command prompt, menu, small BBS, or application-specific text interface.
The Pico handles Wi-Fi/TCP; the CPC implements the service and must keep
running and servicing incoming data. Having an IP address alone does not
start a server or expose the CPC's BASIC prompt.

- [ ] Build a single-client greeting/echo demonstration using the existing
  PerryNet `TCP_LISTEN`, `TCP_ACCEPT`, data, send, and close operations.
- [ ] Add a reusable Z80 server interface and a small command/menu application;
  investigate a BASIC-facing wrapper for simple services.
- [ ] Handle asynchronous connection/data events, channel ownership, bounded
  input, disconnects, timeouts, and recovery after Wi-Fi loss or CPC reset.
- [ ] Start with a raw TCP text interface; add proper Telnet negotiation if
  support for conventional Telnet clients is desired.
- [ ] Test with real CPC hardware and an external network client. Existing
  software tests of listener support are not end-to-end server validation.

The owner confirmed a remote Telnet client session on the new board. The CPC-hosted
server test above and instrumented bus and power measurements remain open.
[Hardware validation](docs/hardware/VALIDATION.md#new-board-cpc-tests).

## Separate Pico and Pico W firmware builds — decision 2026-12-05

Provide two module-specific firmware builds from a shared codebase:

| Module | Planned functionality |
| --- | --- |
| RP2040 Pico / Pico H | CPC RS232 interface and USB setup/status; no Wi-Fi features |
| RP2040 Pico W / Pico WH | CPC RS232 and Wi-Fi functionality, plus the network services planned above |

Use explicit build targets and clearly named UF2 files. Automatic module
recognition in a universal UF2 is not part of this plan. This module choice
is separate from the existing CPC auto-arm versus disarmed bench profiles;
retain those safety distinctions. Pico 2 / RP2350 support is outside this scope.

This is planned work: the current Pico W image initializes the wireless chip
for its startup LED sequence, and failure prevents automatic CPC bus arming.
It is not currently a supported RS232-only image for a plain Pico.

- [ ] Add a plain-Pico target that omits the wireless driver/network stack
  while sharing the CPC bus, UART, settings, and USB console implementation.
- [ ] Blink the plain Pico's GP25 LED three times at startup; retain the
  wireless-chip LED implementation for Pico W. Preserve bus safety checks
  without requiring radio initialization on the plain Pico.
- [ ] Keep the existing CPC ports (`&FBD0` data, `&FBD1` control/status),
  serial commands, and supported baud rates consistent across both builds.
- [ ] Show the module/build and RS232-only capability in `sysinst` and Status.
  Disable unavailable network choices and return clear unsupported responses
  for network operations; retain local identity/capability discovery.
- [ ] Use RS232 startup mode on a plain Pico and ignore saved Wi-Fi startup
  preferences without erasing credentials needed if a Pico W is fitted later.
- [ ] Check that BASIC diagnostics and PICO4EWEN's RS232 terminal work with
  the plain-Pico build, including terminal startup when Wi-Fi is unavailable.
- [ ] Validate both module builds on real hardware: startup flashes, USB
  setup/save/reload, CPC detection, DB9 loopback, and an external serial peer.
  No carrier changes are expected, but plain-Pico operation remains unqualified
  until tested.
- [ ] Document module selection, matching downloads, flashing, and supported
  features so users can choose the correct firmware before installation.
