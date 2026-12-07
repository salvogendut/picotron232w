# Revision D firmware validation — 2026-12-05

Current release: **PICOTRON/232/W 1.0 / firmware 1.0.0**. See the
[new release checks](../../docs/RELEASE-1.0.md). Dated records below retain
the predecessor revision/version under which they were observed.

Current version **0.5.0 experimental** adds the USB `sysinst` setup and Status
views. It has software validation; **no board was flashed for this change**.
Earlier physical results below apply to their recorded firmware and scope.

## Plain RP2040 Pico RS232 firmware · 2026-12-07

Both `1.0.0-rs232.1` profiles passed the host protocol, bus safety, settings
and UF2 checks. The linked images exclude the wireless driver and network
stack. In CPC ROM emulation, all 12 DIAG cases and all 5 PICO4EWN serial
cases passed, including bidirectional terminal traffic on the 464, 664 and
6128. Physical plain-Pico startup, CPC bus timing and DB9 operation still
need a bench test. [Images and board test](README.md#plain-pico-rs232).

## New board CPC tests — 2026-12-06

The owner confirmed NETTEST and DIAG passed. PICO4EWN connected to a remote
Telnet server over Wi-Fi and to a local Sun SPARCstation 20 over DB9 RS232.
The CPC booted with J1 on the back of the new board. The exact firmware build
was not reported. [Assembly and test record](../../docs/hardware/VALIDATION.md#new-board-cpc-tests).

## 0.5.0 sysinst setup and live status

Implementation branch: `feature/rev-d-sysinst`. Both checked UF2s are published
in [dist](dist); usage is in [SETUP.md](SETUP.md). The setup edits Wi-Fi
credentials, auto-connect, power-on transport and power-on DB9 baud. Fixed
ports remain read-only. Status distinguishes the active AP/IP from saved
configuration and refreshes once per second without consuming CPC data.

- Production UI/journal tests pass staged edits, password masking, cancel and
  disconnect buffer cleanup, CR/LF/backspace, overflow rejection, ANSI input,
  hostile SSID rendering, live/saved status distinction, failed/full saves,
  0.4.0 migration and all **256 interrupted page-write byte boundaries**.
- **186 PerryNet command assertions** plus the existing USB-helper tests pass.
  Added coverage verifies saved startup preferences survive PerryNet saves,
  disabled auto-connect still permits explicit join, and a Wi-Fi selection
  already present at initialization receives READY and can exchange PINGs.
- Existing protocol/baud/reset, safety, Wi-Fi driver-stub, two-million-byte
  concurrent bridge, exhaustive PIO decode/abort and GPIO provenance checks
  pass. Quiet Wi-Fi polling and active-SSID lifetime have explicit tests.
- **33 CPC ROM regression cases** pass with the new production protocol:
  [12 serial BASIC cases](review/diag-rom-0.5.0.json),
  [8 NETTEST cases](review/nettest-rom-0.5.0.json) and
  [13 PICO4EWEN cases](review/terminal-rom-0.5.0.txt), including RS232 sessions
  and Wi-Fi retry/error paths. These use controlled serial/network callbacks
  with actual CPC BASIC/firmware ROMs, not physical PIO or radio hardware.
- AddressSanitizer and UndefinedBehaviorSanitizer pass the production UI,
  journal and PerryNet suites: [log](review/sysinst-sanitizers-0.5.0.txt).
  Leak detection is disabled because process tracing prevents it in this
  environment; this does not disable address/undefined-behavior checks.
- Both RP2040 UF2s exclude the settings journal and keep the bus/protocol/safety
  code in SRAM. Each core retains its 4 KiB guarded stack. See the
  [build/test log](review/build.txt), [binary metadata](review/binaries.txt),
  [compiler stack frames](review/stack-usage-0.5.0.txt) and
  [pinned build tools](review/build-tools-0.5.0.txt).

The 0.4.0 build/binary records are archived alongside the new reports.
The extension retains old credentials and defaults; CPC reset/control 0
still restores RS232/115200. Power-on preferences are loaded before core 1
starts. Setup uses bounded input handling and unbuffered prompt output on
core 0; bus service, watchdog and network polling continue. Flash saves use
the existing pre-erased-page path, with no runtime erase.

Follow-up on a real Pico: upgrade with existing credentials, verify the live
SSID/IP and saved settings, save/restart both transports and a chosen baud,
check CPC reset compatibility, and repeat CPC traffic while Status refreshes
and while saving. The software tests do not establish RF, electrical, flash
timing or physical bus margins. See the
[roadmap](../../docs/hardware/VALIDATION.md#sysinst-setup-and-status--2026-12-05).

## Earlier hardware context

Version **0.4.0 experimental** passed the software checks recorded below.
On 2026-11-29 the owner confirmed both CPC diagnostic **P** and **L** passed
on real hardware; see the functional test record below.
The earlier 0.1.0/0.2.0 hardware serial tests and 0.2.0 passive scans remain
historical results; they are **not hardware validation of 0.4.0**.
A later USB-connected 0.4.0 inspection confirms association/DHCP and a
synchronized network clock. After an initial CPC-only connection failure,
the owner reports that NETTEST showed a connection and IP on the first try.
Electrical timing/current and simultaneous Wi-Fi/CPC data transfers remain unmeasured.

## 0.4.0 selector / PerryNet software evidence

Work is isolated on `feature/rev-d-perrynet-selector`; no hardware was flashed
for this implementation. RS232 remains the startup/reset default. Control
32/33 and USB mode commands select DB9 or PerryNet; a generation handshake
flushes old sessions before new network data can reach the CPC.

- **183 command assertions** against the captured upstream reference codec and
  production C parser/network/store modules. Covers all-byte/maximum-size PING,
  fragmented/malformed SLIP, CRC/length errors, queue pressure, route resets,
  persistent settings and torn writes, virtual UART recovery, delayed/stale DNS,
  TCP pull/push/FIN/errors/listeners, UDP limits/overflow and NTP reply validation/uptime wrap.
  The harness controls lwIP callbacks and emulates NOR flash. It does not emulate
  an AP, DHCP server or real TCP stack/peer.
- USB helper tested against the same production parser through a mock text
  console, including unsolicited Wi-Fi output and split binary frames.
- AddressSanitizer and UndefinedBehaviorSanitizer pass in Freedesktop SDK 26.08,
  with Python leak detection disabled: [log](review/perrynet-sanitizers-0.4.0.txt).
- Concurrent SPSC test transfers **2,000,000 ordered bytes** across counter/ring
  wraps with atomic batch publication; mode/reset logic has separate tests.
- Both UF2 variants pass protocol, safety, Wi-Fi driver-stub, assembled-PIO,
  GPIO provenance, RP2040 container and SRAM-placement checks. The last 8 KiB
  of flash is reserved and excluded from the firmware image. Each core has a
  4 KiB stack with SDK stack guards; the encoder's large buffers are static.
  Compiler stack-usage records are retained in the build directory for review.
- NETTEST loads as ASCII, saves/reloads native tokens and passes on actual
  **CPC 464, 664 and 6128 BASIC ROMs** with the production PerryNet host backend:
  [ROM cases, including connection/retry states](../../software/nettest/review/emulator.json).
  Existing serial diagnostics pass **12 ROM cases**, including loopback and
  rejection/failure paths: [report](../../software/diagnostics/review/emulator.json).

[PerryNet usage and compatibility limits](PERRYNET.md). Hardware follow-up:
repeat cold starts with the expanded NETTEST on MX4 to investigate the intermittent
connection failure described below; no reflash is required. Record status/identity alongside P/L, then test
DNS, TCP client/listener, UDP, UTC, persistence/reboot and concurrent CPC traffic
with the connection established. Measure supply/current and bus timing during RF activity
and flash saves. Neither the old P/L report nor these host tests proves those
new operating conditions.

## 0.4.0 Wi-Fi observation and CPC-only failure — 2026-11-29

The owner flashed 0.4.0 and used the USB helper with `configure --save`.
An actual USB console inspection then reported `rev-D 0.4.0 cpc`, `fault=0`,
`wd_boot=0`, no drops/UART errors, bus disarmed, and RS232 selected. **Wi-Fi was
already connected before any inspection command**: DHCP provided an address,
RSSI was -38 dBm, and PerryNet reported a configured SSID and password-present
flag. There was one connection attempt, one IP-up event and no disconnects.
The recorded attempt began about 1.8 seconds into boot and reached IP-up about
12.2 seconds later, consistent with automatic use of saved settings. A matched
binary PING passed and TIME_GET reported synchronized UTC. The inspector changed
no credentials, issued no join/reset/save, and restored RS232 after querying the
PerryNet backend. This is a USB-session result, not a CPC bus/network test.

On the subsequent **CPC-only** run, the owner waited over 60 seconds but NETTEST
reported `connected=0`, `0.0.0.0`, and `PRINT R(7)` returned **4**. The owner
confirmed D1 and the JP3 shunt are fitted. The CPC is physically far from the PC
used for the USB test, so both radio conditions and the power source changed.
The exact CYW43 error and supply measurements from the failed run are unavailable;
this does not establish a supply fault or incorrect credentials. State 4 includes
authentication/driver failures and the 30-second association/DHCP timeout.
Firmware 0.4.0 stops after failure rather than automatically retrying.

The expanded [NETTEST](../../software/nettest/README.md) reads the loaded
SSID/password-present flag, Wi-Fi/radio state and attempt/IP-up counters, then
offers one explicit retry using the same credentials. It works from the CPC
without USB or a firmware reflash, preserving the test location and power source.
Record its initial and post-retry results before changing supply or location.
[Redacted observation record](review/hardware-wifi-0.4.0.json); no SSID/password,
MAC, USB serial or LAN addresses are published there.

The owner's next report was: **"now it correctly showed connection and IP at
first try"**, in the ongoing CPC-only setup. This establishes a successful
connection/IP observation there, following the earlier failure. The diagnostic
update changed only the BASIC program, tests and documentation; no firmware
change was supplied. No retry, raw counters, exact IP, boot trace or network
payload transfer was reported for this successful run. Do not infer a specific
fix or a reproducible startup success rate. Repeat cold starts and real network
transfers remain follow-up work; the earlier failure's cause remains unknown.

## Owner-reported external RS232 peer — 2026-12-05

Using [usi4ewenterm 0.2.0](../../software/pico4ewenterm/README.md), the owner
reported that the onboard DB9 connected to a **Sun SS20 at 9600 8N1** is
working well. This records functional use with a real external serial peer,
beyond the earlier DB9 loopback. The terminal update required no firmware
change; 0.4.0 is the last reported firmware, not a freshly read identity.
Bus speed profile, cable mapping, flow-control settings, session duration and
error counters were not supplied. Sustained throughput, other rates, reset/
reconnect behavior and measured timing/current/thermal margins remain open.

## Owner-reported CPC diagnostic pass — 2026-11-29

The owner reported “Diagnostics on real HW passed” and explicitly confirmed
**both P and L (256-byte DB9 loopback)**. This is a reported physical CPC run,
separate from the emulator cases and earlier USB-only tests.

| Test | Owner-reported result | What the diagnostic exercises |
| --- | --- | --- |
| P | PASS | CPC control/status access at FBD0/FBD1, exact baud acknowledgements, 9600/19200 changes and readback, restoration of the initial baud |
| L | PASS | All 256 byte values transmitted and received through the CPC register interface, UART, U3/MAX3232 and linked DB9 at 9600; no extra received data; baud restoration |

This supports functional operation of the CPC-to-RS232 path in that run.
The last reported connector setup at the time was MX4. The exact installed firmware/image
and identity text were not supplied with this report, so it is not a verified per-binary hardware result.
Initial baud, counter readings, supply configuration and measurements are not
inferred from the pass. P also supports the older firmware without identity.

Wi-Fi operation on CPC power, simultaneous CPC/radio traffic, sustained
operation with an independently clocked peer, and measured timing/current/thermal
margins remain separate qualification work.

## Owner-reported CPC connection — 2026-11-28

With **0.2.0 bench** still installed, the owner reports a stable CPC boot through
the MX4 connector, three Pico LED flashes and the carrier power light on.
On this board the CPC failed to boot through the edge socket. On 2026-12-06
the owner identified that J1 had been fitted on the front and confirmed normal
CPC boot with J1 on the back of the new board.
Bench firmware starts disarmed, so these observations do not establish an
active CPC register transaction or implicate normal bus-service firmware.
Diode installation, supply configuration, rails and
current were not reported in this observation and are not marked as verified.

## 0.3.0 changes and software-only evidence

- Existing `cpc` automatic-arm behavior retained: request after startup flashes,
  service only with observed clock/reset/idle I/O, inhibit after watchdog/fault.
- Control 31 adds an atomic read-only identity (revision/version/image/ports).
  Both bench and CPC protocol variants pass host tests; UART/PIO logic unchanged.
- lwIP NO_SYS polling on core 0 adds explicit WPA2/open association, DHCP,
  IP/mask/gateway/DNS/MAC output and ICMP echo. Core 1 still owns bus/UART; all
  PIO0 resources stay reserved. No CPC network transport, TCP service or flash
  credential storage. Concurrent operation is implemented but unmeasured.
- Driver-stub tests cover malformed/escaped credentials without echo, WPA2/open,
  DHCP completion, cancellation/rejoin, initialization/connect failures,
  authentication failure, link loss, timeout and 32-bit timer wrap. Wi-Fi tests
  also pass AddressSanitizer/UndefinedBehaviorSanitizer in Freedesktop SDK 26.08
  with leak detection disabled. These are not RF/DHCP server tests.
- Both Release UF2 builds pass `-Wall -Wextra -Werror`, protocol/safety/PIO,
  GPIO provenance, UF2 integrity and SRAM placement checks. Linked BSS ends at
  `0x200224a0` (bench), `0x200224b0` (CPC); both fit RP2040 RAM.
- [CPC BASIC diagnostic](../../software/diagnostics/README.md) prints the actual
  new identity and port map, tests baud change/readback/restoration, and checks
  all 256 loopback bytes. [0.3.0 emulation record](../../software/diagnostics/review/emulator-0.3.0.json)
  uses real BASIC 1.0/1.1 ROMs plus host-compiled `protocol.c`; it does not execute
  the Pico UF2 or model electrical timing. The subsequent physical P/L pass
  is recorded separately above.

## Powered USB/RS232 test

On 2026-11-26, the owner fitted a DB9 pins 2–3 link and left the CPC disconnected.
The board was powered only through Pico USB; carrier diodes **D1/D2 were absent**.
The owner corrected an initially reversed Pico orientation before testing and
reported the carrier power LED lit and USB enumerated. During the automated
run, the owner confirmed visible TX/RX activity in three slow traffic bursts.
This does not establish that every component survived the earlier reversed
insertion; those USB-only runs did not exercise U1/U2 or the CPC bus.

The assistant accessed the identified Pico through `/dev/ttyACM0` and ran
[hardware_loopback.py](tests/hardware_loopback.py). [Full command/response record](review/hardware-loopback-0.1.0.json).

| Powered test | Result |
| --- | --- |
| All values 00–FF, at each of 300, 2400, 9600, 19200, 31250, 38400, 57600, 115200 baud | All eight passes |
| Three 24-byte zero bursts at 300 baud | Exact loopback; TX/RX activity observed by owner |
| Receive buffer filled to 4096 bytes, then drained | Exact data, no overflow/drop |
| Sixteen patterned 2048-byte transfers at 115200 | 32768 bytes matched, repeated ring wrap |
| Malformed `tx` and unsupported `baud 230400` | Rejected without partial transmission or baud change |
| Total successful payload | 38984 bytes in the extended run; 29 checks, 1642 USB commands, about 19.4 s |
| Final state | 9600 baud, queues empty, all error/drop counters zero, fault=0, armed=0, requested=0, /WAIT_EN=1, /OE=1 |

The tested image identified itself as `rev-D 0.1.0 bench`; the published image
at commit `6b45e61` has SHA256
`99decadab14d11d6e0620dbf9e69aa2c0a2a678182fb806dbebe8965f392dcc6`.
Flash contents were not read back. USB-reported `actual` baud is an integer-floor
divider calculation (e.g. 299 for approximately 299.99994), not a scope measurement.
The harness accounts for this truncation; an initial harness check stopped before
transmission when it incorrectly treated `299` as excessive 300-baud error.

Loopback shares the same UART clock for TX/RX and uses a short local link. It
does not establish interoperability with an independently clocked device, long
cables, worst-case RS232 loads, current/thermal margins or CPC bus operation.

After the owner flashed 0.2.0 and the Wi-Fi tests below completed, the same
serial suite passed again: **38984 bytes, 29 checks, 1642 USB commands, about
19.4 seconds**, zero errors/drops, UART restored to 9600, queues empty and bus
disarmed. [0.2.0 command/response record](review/hardware-loopback-0.2.0.json).
The three slow LED-test bursts were sent again; no new visual observation was
requested or recorded for this run.

## Powered Wi-Fi scan test

The owner manually flashed the supplied **0.2.0 bench** UF2 using BOOTSEL. Its
SHA256 is `255d91b77718c7b25b3a0937c5bbfa9e2626ccf1bd8eff49c0004cb2a3b8fe98`.
USB status confirmed the version/image; flash was not read back. The earlier
0.1.0 console `bootsel` attempt did not produce an observable bootloader device;
its cause remains undetermined, and software-triggered BOOTSEL is not qualified.

With the same USB-only setup, D1/D2 absent and CPC disconnected,
[hardware_wifi.py](tests/hardware_wifi.py) ran three consecutive passive scans:

| Scan | Access points | Channels observed | Duration |
| --- | --- | --- | --- |
| 1 | 14 | 3, 7, 11 | 2234 ms |
| 2 | 14 | 3, 7, 11 | 2233 ms |
| 3 | 15 | 3, 6, 7, 11 | 2237 ms |

Each scan completed with `error=0`, no omitted results, and `radio=off` after
driver deinitialization. Stored scan status matched the output, numbering and
signal-strength ordering passed, and normal status remained `armed=0`,
`requested=0`, `fault=0`, `wd_boot=0`, `/OE=1`, `/WAIT_EN=1`, with no CPC activity
or UART errors/drops. The repeated runs exercise driver initialization and
cleanup, including reuse after the startup LED sequence.

[Sanitized hardware record](review/hardware-wifi-0.2.0.json) retains channels,
RSSI and counts; SSIDs are omitted and BSSIDs are not exposed by the console.
This demonstrates nearby 2.4 GHz discovery only. It does not establish antenna
performance, RF/current margins, long-term stability, association, DHCP,
Internet connectivity or simultaneous CPC/radio operation. The serial suite
above ran after scanning, not concurrently.

## Software checks

| Check | Result |
| --- | --- |
| RP2040 Pico W `bench` and `cpc` cross-builds | Pass, Release, application `-Wall -Wextra -Werror` |
| Protocol tests | Pass: all binary values, full/empty distinction, queue/counter wrap, drop-new policy, atomic replies, command mapping, unsupported modes, staged baud acknowledgements and reset |
| Safety-state tests | Pass: WAIT/enable/heartbeat deadlines, disarming, independent cycles and 1,000 timer-wrap offsets |
| Host AddressSanitizer/UndefinedBehaviorSanitizer | Protocol and safety tests pass; leak detection disabled because tracing prevents LeakSanitizer from running; tests do not allocate heap memory |
| Assembled PIO opcode model | Pass: all 128 control fields, 1,024 completed read/write/register/byte cases, 660 reset/strobe abort cases, stale replies, IRQ acknowledgement, delayed CPU replies and strobe retention with READY low |
| Clock monitor model | Pass: all 32 sample phases, CPU level-sampling alias case and stopped clock |
| PIO resource fit | 29 bus + 3 clock instructions = 32 PIO0 slots; SM0/1 bus, SM2 clock; entire PIO0 block reserved before CYW43 |
| UF2 integrity | Both images have RP2040 family `0xe48bff56`, valid 512-byte containers, 256-byte payloads and unique sequentially numbered blocks targeting flash |
| ELF placement | Worker, safety callback and protocol functions in `0x2000....` SRAM; CYW43 resources in `0x1000....` flash, read by core 0 during network initialization; RAM image fits |
| Pin mapping | Firmware GPIO constants match D's physical pin CSV and exported schematic XML, including active-low WAIT and fixed UART |
| Wi-Fi scan diagnostic with driver stubs | Pass: passive scan selection, bounded/deduplicated results, hostile SSID escaping, initialization/interface/scan failure, timeout, cleanup and timer wrap |
| CPC disk/listing | 97 numbered ASCII BASIC lines; CRLF + CP/M EOF; DSK payload matches; BASIC 1.0/1.1 emulator cases recorded separately; physical P/L pass reported separately on 2026-11-29 |
| Preservation | Hardware, fabrication archives, original files, PIC firmware and Revision A diagnostic are not edited |

The model measures initial WAIT assertion at up to 9 system clocks, normal
finish including its IRQ at up to 11, and abort settlement at up to 24. At
125 MHz these are 72, 88 and 192 ns **before external propagation/skew**. This
is an instruction-logic bound over tested paths, not a connector timing result.
The model intentionally does not claim analog simulation, complete RP2040
silicon emulation, CPU/PIO integration proof, metastability analysis or a Z80
machine-cycle simulation. In particular, it cannot prove the timer ISR's wall
time under all IRQ/bus/lock conditions. These require the bench checks in README.

## Build provenance

- Pico SDK 2.2.0: `a1438dff1d38bd9c65dbd693f0e5db4b9ae91779`
- TinyUSB: `86ad6e56c1700e85f1c5678607a762cfe3aa2f47`
- lwIP: `77dcd25a72509eb83f72b033d219b1d40cd8eb95`
- CYW43 driver: `dd7568229f3bf7a37737b9e1ef250c26efe75b23`
- Arm GNU 14.3.Rel1, GCC 14.3.1 20250623; CMake 4.3.2; pioasm 2.2.0
- UF2 generation: installed picotool `v2.2.0-a4` (compatible SDK package)
- Native tests: GCC 16.2.1; sanitizer tests: installed Freedesktop SDK 26.08,
  GCC 16.2.0. No system package installation or project dependency upgrade.

lwIP is now pinned and linked in NO_SYS poll mode for DHCP/DNS/UDP/ICMP;
TCP, sockets, netconn, IPv6 and Bluetooth are disabled. The uninitialized
Bluetooth submodule still produces an expected configure warning. CYW43
network resources remain live until `wifi off` or connection failure.
This is not an ESP8266 PerryNet port. Actual 0.2.0 scan results are recorded above.
[Build/check output](review/build.txt),
[binary metadata](review/binaries.txt), [checksums](SHA256SUMS).

The supplied build script rechecks pinned source revisions and runs ordinary
native tests plus PIO/ELF/UF2 checks. For sanitizers, compile `test_protocol.c`
with `src/protocol.c`, and `test_safety.c` separately, using `-Isrc`
`-fsanitize=address,undefined -g`; run both with `ASAN_OPTIONS=detect_leaks=0`
where the host tracing environment requires it.

## Required physical qualification

Follow the agreed [roadmap after D1/D2 arrive](../../docs/hardware/VALIDATION.md#roadmap-after-d1d2-arrive)
for the next session. It separates off-CPC power checks and the first disarmed
CPC power-on from controlled arming/timing measurements and subsequent BASIC
tests. The owner-reported P/L passes now establish functional CPC register and
DB9 loopback operation in the tested run. Instrumented timing/power qualification
remains pending.

1. Disconnected carrier: measure current/rails and UART/RS232 idle levels;
   check startup and sustained operation with independently clocked equipment.
   USB status and short-link DB9 loopback at supported baud rates have passed.
2. Instrumented standard 4 MHz CPC: initial WAIT setup, read setup/hold,
   write sampling and bidirectional turnarounds, including back-to-back I/O.
3. Reset, host clock loss, power transitions while USB keeps the Pico powered,
   prolonged external READY, both-core/service stalls and watchdog recovery.
4. Investigate intermittent CPC-only Wi-Fi startup; repeat association/DHCP at the CPC
   location with controlled power conditions. Test LAN ping, reconnect/cancel/failure behavior,
   power/RF load, and simultaneous Wi-Fi plus CPC/RS232 traffic.
5. Sustained binary traffic with simultaneous USB commands and counters checked
   for dropped bytes; extend the passed BASIC P/L checks to terminal use with an
   independent peer and repeated runs after timing/current checks.

Passing the software and local-loopback tests does not replace those steps.
