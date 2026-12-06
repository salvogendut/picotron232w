# PICOTRON/232/W PerryNet BASIC test

Current PICOTRON/232/W 1.0 release: rebuilt BASIC and DSK, tested against
firmware 1.0.0 on CPC ROMs. Earlier dated hardware observations below are retained.

For **PICOTRON/232/W Pico W firmware 0.4.0+**. The CPC image arms automatically;
the bench image needs USB `arm`. Use the fitted MX4 header or back-mounted J1 edge socket.

Copy [NETTEST.BAS](NETTEST.BAS) to a CPC disk, or mount/write
[NETTEST.DSK](NETTEST.DSK), and run:

```basic
RUN"NETTEST"
```

It selects Wi-Fi with `OUT &FBD1,33`, sends PerryNet HELLO and binary PING
(including zero, C0, DB and FF), verifies SLIP/CRC/ACKs and prints:

- Firmware details and the data/control port addresses.
- Wi-Fi state, connection flag and IPv4 address.
- The **loaded SSID** and a password-present flag; it never reads the password.
- Radio-active flag, connection attempts, successful IP assignments,
  disconnects and time since the last connection attempt.

Expected protocol result: **PASS: PerryNet HELLO + binary PING + CRC.** This
works without an AP, and does not prove a network data transfer.
`Connected: 1` means association/DHCP completed. `0` means no connection at the
time of the check, not necessarily missing credentials. The loaded configuration
is normally restored from saved settings at boot; WIFI_GET itself is a RAM
configuration query, not a fresh flash read.

| Wi-Fi state | Meaning in firmware 0.4.0 |
| --- | --- |
| 0 | Idle/joining/awaiting an IP address |
| 1 | No matching access point found |
| 3 | Connected with an IP address |
| 4 | Connection failed: authentication, driver failure or association/DHCP timeout |
| 6 | Disconnected |

State 4 does **not** prove that the password is wrong. The exact CYW43/timeout
error is available through USB `wifi status`, but the 0.4.0 PerryNet diagnostic
has no detailed driver-error field. Radio 0 plus state 4 means the attempt has
ended; this firmware does not automatically retry after failure. Waiting past
its 30-second deadline will not restart association.

If disconnected and an SSID is loaded, the test offers **Retry with loaded
credentials? Y/N**. First record the displayed state/counters. Choose **Y** to
issue PerryNet WIFI_CONNECT from the CPC and poll for up to 35 seconds. This
reuses the loaded credentials without saving or replacing anything. It reports
success, failure or timeout, followed by fresh counters. **N** just exits.
No USB connection or firmware reflash is needed for this test.

Keep the same power source and physical position during a comparison. In
particular, moving the board between a distant CPC and a USB-equipped PC changes
radio conditions as well as power, so that comparison alone cannot identify a
supply fault. Saved credentials are used automatically at startup even in RS232
mode. The test restores RS232 with `OUT &FBD1,32` on exit.

The original NETTEST printed a USB-join suggestion unconditionally. That text
was not a connection-failure result; use the actual state, connection flag and
IP. Configuration options are in the [PerryNet guide](../../firmware/pico-w/PERRYNET.md).

The listing uses headerless ASCII, CRLF, CP/M EOF and Locomotive BASIC 1.0/1.1
syntax. `build_disk.py` rebuilds the CPC DATA disk. The ROM emulator test loads
ASCII, saves native tokens, reloads and runs it on CPC 464, 664 and 6128 ROMs.
ROM cases also cover a loaded network, declining retry, successful retry, a
rejected request, the 35-second timeout and an already connected board. These
use controlled network callbacks, not an RF or physical CPC power simulation.

Stop other CPC/USB users of the adapter first: selecting a mode closes network
sessions and clears queues. Avoid ESC during the test; after an interruption,
`OUT &FBD1,32` manually restores RS232. A timeout cannot release a hardware-stuck
WAIT line. For DB9 testing use the separate [serial diagnostic](../diagnostics/README.md).
