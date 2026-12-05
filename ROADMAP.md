# PICOTRON/232/W roadmap

## Network services — proposals recorded 2026-12-05

These are planned features, not services available in the current release.
The firmware already has PerryNet TCP listeners, incoming-connection events,
and UART support. The forwarding service and CPC server application still
need implementation and hardware testing. No hardware changes are expected.

### 1. TCP-to-RS232 bridge

First proposed step: let a computer on the network access a serial device
connected to the board's DB9. The Pico handles the bridge without requiring
a running CPC application.

Example: PC terminal → Wi-Fi → PICOTRON → DB9 at 9600 8N1 → Sun SS20.

- [ ] Add an explicit TCP–RS232 bridge mode alongside the existing CPC-facing
  RS232 and Wi-Fi modes. Give the bridge exclusive ownership of the UART while
  active; define how entering/leaving it affects queues and existing sessions.
- [ ] Accept one TCP client initially and forward data in both directions.
  Use raw TCP first, preserving every byte value. This is not a Telnet server.
- [ ] Add `sysinst` settings for bridge enable/startup mode, listening port
  (proposed default: 2323), and supported serial baud rate. Retain the current
  8N1 format and absence of hardware/software flow control for the first version.
- [ ] Show mode, connected AP, IP address, listening port, connected peer,
  applied baud rate, traffic counters, and errors/overflows in Status.
- [ ] Define bounded buffering, TCP backpressure, UART overflow reporting,
  disconnect/reconnect behavior, and recovery after Wi-Fi loss. Do not promise
  lossless reception from an unrestricted serial sender without flow control.
- [ ] Validate all 256 byte values, simultaneous traffic, slow/stalled clients,
  repeated reconnects, and Wi-Fi interruptions. Test DB9 loopback first, then
  the Sun SS20 at 9600 8N1 and additional supported baud rates.
- [ ] Document client setup and use on the local network. Raw TCP is unencrypted.

Optional follow-up: a separate Telnet-aware mode that handles negotiation,
IAC escaping, and newline conventions instead of sending protocol controls
to the attached serial device.

#### Standalone operation without a CPC

Make the bridge usable as a standalone Wi-Fi serial adapter, powered only
through the board's barrel connector. The schematic provides the complete
power path: J5 → D2 → Pico VSYS → regulated 3.3 V for the carrier and MAX3232.
No CPC, CPC clock, or running CPC application should be required.

- [ ] Document standalone wiring: regulated **5 V, centre-positive,
  5.5/2.1 mm** supply; D2 fitted with correct polarity; CPC connectors
  disconnected; JP3 open; serial device connected to DB9.
- [ ] Save bridge startup mode, Wi-Fi credentials/auto-connect, listening
  port, and UART settings through `sysinst`. After setup, power-on should
  restore those settings, join Wi-Fi, and start listening automatically.
- [ ] Keep the CPC bus interface disarmed in standalone bridge mode, with
  its data outputs disabled and WAIT released. Network/UART service must
  not depend on host clock/reset detection or an attached USB console.
- [ ] Support unattended reconnection after Wi-Fi loss and clear recovery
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
- [ ] Test with real CPC hardware through MX4 and a network client. Existing
  software tests of listener support are not end-to-end server validation.

The unresolved edge-connector boot fault and existing electrical/timing
qualification work remain tracked in the hardware validation documentation.
