# PICOTRON/232/W CPC diagnostic

Current PICOTRON/232/W 1.0 release: rebuilt BASIC and DSK, tested against
firmware 1.0.0 on CPC ROMs. Earlier dated hardware observations below are retained.

The [PICOTRON/232/W guide](../../docs/hardware/BRINGUP-GUIDE.md) combines firmware
flashing, the Minicom command, these tests, the port map and Wi-Fi setup.

Use [DIAG.DSK](DIAG.DSK) in a CPC disk emulator or transfer it to a real disk.
Run on the CPC:

```basic
RUN"DIAG.BAS"
```

The [standalone DIAG.BAS](DIAG.BAS) is headerless ASCII Locomotive BASIC,
CRLF-terminated with a final CP/M EOF byte. Import as ASCII/headerless; the CPC
loads and tokenizes it normally. Uses BASIC 1.0/1.1, no machine code or banked RAM.
Mode 2 gives 80-column details. Timer snapshots use real variables (`T!`, `Q!`);
baud rates are strings so 57600/115200 cannot overflow `DEFINT`.

## Firmware and connector

The owner reports a stable MX4 boot with **0.2.0 bench**, but a CPC boot failure
through the edge connector. Use MX4 for further work; investigate the edge
connector separately with power off. A stable boot and three Pico flashes do
not prove bus communication, particularly with bench firmware disarmed.

- **0.3.0 [picotron232w_cpc.uf2](../../firmware/pico-w/dist/picotron232w_cpc.uf2):**
  automatically requests bus access after startup. It arms when CPC clock,
  reset and idle I/O conditions permit; watchdog reboot/fault inhibits arming.
- **Bench image (0.2.0 or 0.3.0):** needs USB `arm` each power cycle. Check
  `status` for `armed=1 requested=1 fault=0`. BASIC cannot arm a disabled interface.

Flash with the carrier disconnected from the CPC. Follow the
[power/arming and qualification notes](../../firmware/pico-w/README.md).
Changing host wiring or the DB9 loopback requires **all power off**, including
USB. BASIC cannot time out a Z80 held indefinitely in WAIT.

## What it checks

**P — probe/details** prints the initial baud, queries identity, sets 9600 and
19200 in turn and requires exact acknowledgements plus independent baud
readback. Finally restores and verifies the original rate. Reports recognition
only after all checks pass. Idle status must be 01 after clearing RX; FF on an
undriven bus is never accepted as detection. All replies are bounded, CRLF-framed
and checked; malformed, missing, extra or incorrect replies fail.

0.3.0 identity includes actual firmware version, image (`cpc`/`bench`), revision
and ports. Older 0.2.0 firmware returns `ERROR:COMMAND` for identity; the test
still works, but labels the hardware profile as configured rather than claiming
a unique identification. No firmware version or Wi-Fi state is inferred from LEDs.

**L — serial usability** asks whether a DB9 pins **2–3** link was fitted with
power off, runs P, then transmits/receives all **256 byte values** at 9600, one
at a time with receive timeouts. Checks byte order/content and no extra data;
restores the initial baud on completion or failure. This exercises the CPC
register path, UART and U3/MAX3232/DB9 loop, not an independently clocked peer.
DB9 is pin 2 TX output, 3 RX input, 5 ground; no RTS/CTS.

**D** reprints port/command details. **S** reads one raw status byte (not a
presence test). **Q** quits. P/L clear queues and temporarily change speed;
disconnect unrelated serial traffic. Avoid ESC during a test: manual interruption
can skip baud restoration. A failed restoration is clearly reported; check USB
`status` before resuming serial use.

| Canonical CPC port | Decimal | Read | Write |
| --- | --- | --- | --- |
| `&FBD0` | 64464 | Consume RX byte (check status first) | Queue DB9 TX byte |
| `&FBD1` | 64465 | `&01` empty / `&FF` data available | Control command |

Partial decode is `(address AND &0420)=0`; A0 selects the register. Aliases are
not independent devices and are not scanned. No expansion ROM or RSX is needed.
Control 30 queries baud; 31 reads identity in 0.3.0+. Cold default is 115200,
8N1; the complete baud command map appears on screen. USB `status` and
`wifi status` provide counters, faults and network details not exposed on CPC.
Wi-Fi association/DHCP in 0.3.0 does not turn these ports into network sockets.

## Validation and rebuilding

Rebuild with `python3 software/diagnostics/build_disk.py`; the builder preserves
ASCII/CRLF/EOF, validates ordered lines and checks the DSK payload byte-for-byte.
Revision A's diagnostic remains unchanged.

Emulator validation uses the real CPC BASIC ROM and the firmware's actual
host-compiled `protocol.c` through a test-only 1984 port backend. It checks
loading ASCII, saving native tokens, reloading/running, protocol detection,
identity, restoration, loopback and failure paths. It does not execute the
RP2040 image or model bus/PIO timing. See [the recorded cases](review/emulator.json).

With an already-built Linux [1984](https://github.com/salvogendut/1984) checkout
and its ROMs/objects, reproduce without modifying that checkout:

```sh
python3 software/diagnostics/tests/test_emulator.py /path/to/1984 \
  --output /tmp/rev-d-basic-results.json
```

On **2026-11-29**, the owner explicitly confirmed **both P and L passed on
real CPC hardware**, including all 256 DB9 loopback byte values. This supports
byte-mode functional operation in the tested run. The exact installed image
was not supplied with that report; see the [hardware test record](../../firmware/pico-w/VALIDATION.md#owner-reported-cpc-diagnostic-pass--2026-11-29).
Current/thermal behavior, worst-case timing, long cables, independent RS232
clocks and simultaneous Wi-Fi traffic need separate qualification.

With firmware 0.4.0+, P/L explicitly select RS232 before probing, closing any
PerryNet session. Older firmware rejects that selector command; the diagnostic
clears its error before proceeding. Use [NETTEST](../nettest/README.md)
for the separate Wi-Fi/PerryNet protocol path.
