# Revision D validation record

Current release: **PICOTRON/232/W 1.0 / firmware 1.0.0**. See the
[new release checks](../RELEASE-1.0.md). Dated records below retain
the board and firmware details available for each observation.

## Plain RP2040 Pico

On 2026-12-07 the owner confirmed that the RS232-only firmware worked on a
physical Raspberry Pi Pico (non-W). The report did not specify the UF2
profile, baud rate or individual tests.

## New board CPC tests

On 2026-12-06 the owner identified why the original board prevented CPC boot
through the edge connection. J1 had been soldered on the front of the PCB. On
the newly assembled board, J1 was fitted on the back, opposite the Pico, and
the CPC booted normally with the board connected. [Back assembly drawing](assembly-back.svg).

| Test | Owner-reported result on the new board |
| --- | --- |
| NETTEST and DIAG | Both passed on the CPC. |
| PICO4EWN, Wi-Fi | Connected to a remote Telnet server. |
| PICO4EWN, DB9 RS232 | Connected to a local Sun SPARCstation 20. |

The report did not include the firmware build, DIAG subtests or serial baud.
The standalone TCP-to-RS232 bridge and instrumented power and bus timing tests
remain separate validation items.

## Earlier design and bench checks

Date: 2026-11-04. KiCad **10.0.6**, Freerouting **2.5.0**, Gerbonara **1.6.3**.
This record describes checks of a routed prototype, not a manufactured or
functioning CPC adapter. No Pico W firmware, flashing or powered test was done
as part of those hardware-design checks.

**2026-11-26 firmware update:** [experimental RS232/bus UF2s and source](../../firmware/pico-w/README.md)
now compile and pass the [documented software checks](../../firmware/pico-w/VALIDATION.md).
Initial implementation checks did not include flashing or powered measurements.
Subsequently, the owner's assembled board passed
[USB-powered serial loopback at every supported baud through 115200](../../firmware/pico-w/VALIDATION.md#powered-usbrs232-test),
including full-buffer and repeated binary transfers. D1/D2 were absent, the CPC
was disconnected and the bus stayed disarmed. No bus timing/current/rail
measurements or CPC operation were tested.
Version 0.2.0 subsequently passed three passive 2.4 GHz Wi-Fi scans (14, 14 and
15 APs, about 2.2 seconds each) and the repeated serial suite. The radio was
deinitialized after each scan, with no reported faults or watchdog resets.
That 0.2.0 image did not implement association, DHCP or network data transport.
Hardware files and fabrication packages were not changed by the firmware addition.

**2026-11-28 CPC observation / 0.3.0 firmware:** the owner confirms the installed
image is still **0.2.0 bench**. The CPC boots stably through MX4, with three Pico
flashes and the carrier power LED lit; through the edge connector it refuses to
boot. The owner later identified the [front-mounted J1 socket](#new-board-cpc-tests).
No active
CPC register test, rail/current measurement or diode-fitment confirmation was
reported. Bench firmware starts disarmed, so a stable boot is not bus validation.

The new [0.3.0 CPC UF2](../../firmware/pico-w/README.md) requests automatic
arming and adds USB Wi-Fi association/DHCP plus CPC-readable identity. Its
[enhanced BASIC diagnostic](../../software/diagnostics/README.md) prints ports,
identity and baud, checks protocol/readback and optional 256-byte loopback.
Builds/software tests are separate from the earlier powered 0.2.0 tests;
0.3.0 association and simultaneous Wi-Fi/CPC operation still need hardware testing.

**2026-11-29 real CPC diagnostics:** the owner explicitly confirms both **P**
(protocol/baud checks) and **L** (all 256 DB9 loopback byte values at 9600)
passed on real hardware. This supports functional CPC register access and the
UART/RS232 transmit/receive path in that run. The exact firmware identity and
measurements were not supplied; [test scope and provenance](../../firmware/pico-w/VALIDATION.md#owner-reported-cpc-diagnostic-pass--2026-11-29)
are recorded separately.

**2026-11-26 J5 mechanical update:** the owner identified the available jack
as **PJ-002A**. D's schematic, local libraries, BOM and PCB now use that part:
pin 1 has a 3.5 × 1 mm plated slot, pins 2/3 have 3 × 1 mm plated slots,
and all three copper pads have 0.5 mm margins. Slot centres, J5 placement
and electrical pin assignments are unchanged. A three-segment detour replaces
one CPC +5 V track segment to clear the larger pin-1 pad. KiCad **10.0.8**
ERC, refilled DRC and schematic parity pass with zero violations/unconnected
items. The 364 round plated holes and three plated slots are independently
checked against the actual Excellon output, including slot endpoint/orientation
and tool diameter. The schematic PDF, assembly/CAM views, renders and fabrication
archive were refreshed. Revision A/B/C native designs and fabrication are
unchanged. These are design checks; the new slot geometry has not been fabricated
or physically fitted. Earlier D boards with Ø1.6 mm holes still need PJ-102AH
or a separately secured adapter for PJ-002A.

| Check | Result |
| --- | --- |
| [Schematic ERC](review/erc.json) | 0 violations |
| [PCB DRC, zone refill and schematic parity](review/drc.json) | 0 violations, 0 unrouted connections, 0 schematic mismatches |
| [Independent connectivity checks](review/connectivity.txt) | 100 host contacts, 521 pin/net assertions, 308 native through-hole pads; four carrier ICs and 41 footprints |
| WAIT topology | U3 pin 11 hard grounded; pin 9 on READY; GP22 on bank-2 OE pin 19 with external pullup. Grounded unused inputs and disconnected unused outputs checked; no path to actively drive READY high |
| Boot pullup margin | At 3.0 V, 10 kΩ +5% against a 50 kΩ reset pulldown, with 6 µA combined input leakage, approximately 2.43 V remains above LVC VIH=2.0 V; this is a static calculation, not a power-ramp test |
| Resistor array | Eight isolated opposite-pin 33 Ω pairs verified; Bourns 4116R maximum 21.97 × 6.81 mm body represented in a separate footprint, with extended courtyard |
| [Fabrication registration](review/fabrication.txt) | 364 round plated holes match native coordinates/diameters within 1 µm; three plated slots match tool diameter, endpoints and orientation; 0 non-plated holes |
| Board geometry | Closed 110 × 100 mm envelope; right-edge 10.37 × 14 mm recess, at least 9 mm deep under the Pico W antenna; both-layer RF rule area |
| Native PCB | 41 footprints, 1,302 segments, 59 vias; two copper layers |
| Earlier revision history | [79 Revision C file hashes at 770fddb](review/revision-c-before-rear-edge.json) record C before this change. The owner subsequently requested the same back-side connector correction for C and A; their circuits remain separate |
| Back-side J1 geometry | All 50 physical contact positions, square pin 1, supply/ground and MX4 identities independently checked; all other placements retained |

Independent checks read exported KiCad XML and the native PCB, without importing
the design generator. They validate the complete connector maps, physical Pico
pins, LVC pin pairs and enables, fixed UART path, single 3.3 V source, diode
polarity, jack contacts, LED polarities, resistor array and antenna clearance.
They also compare intended manifest nets to the actual XML and every native
pad's net. These checks do not simulate analogue startup, power-off behavior,
radio load or PIO timing.

## Routing and visual review

The accepted back-side connector route used nine autorouting passes (the ninth made no
changes); the optimizer was disabled. The [DSN](review/unrouted.dsn) and
[SES](review/routed.ses) retain the routing exchange. Routing was performed
without ordinary ground pours so that ground conductors were routed explicitly;
both ground planes were then added and filled.

Minimum trace/clearance is **0.20/0.20 mm**; ordinary traces target 0.30 mm,
power 0.65 mm; vias are 0.70/0.35 mm. Four imported neck-down segments were
raised to 0.20 mm. The 17.7173 mm vertical PICO_RUN segment at X=86.2936 mm
uses 0.20 mm width to clear the corridor between BD2 and PICO_VSYS. Fourteen
power segments are 0.4874 mm; all other power segments are 0.65 mm. Width checks establish
geometry, not current/thermal suitability.

Five already-routed ground pads use direct local zone bonding because their
thermal spokes led into isolated copper slivers: J6.1, C1.2, U3.17, U2.10
and J1.49. Other pads retain thermals. These
are actual connection changes, not suppressed DRC errors. No exclusions,
ignored violations or relaxed clearances were added.

Schematic PDF, front/back numbered assembly, edge front/back and MX4 renders and exported
[top](review/cam-top.svg)/[bottom](review/cam-bottom.svg) copper/drill views were
reviewed. Both CAM views use component-side coordinates; bottom is not a
mirrored assembly view. J1 is a real back-side footprint flip with new copper routing; all other
component placements, the schematic and D firmware contract remain unchanged.
The [back assembly](assembly-back.svg) is mirrored for viewing from the socket
side. [Independent geometry checks](review/rear-edge.txt) verify all contacts. The assembly export suppresses duplicate
Fab reference text only in a temporary plotting copy; electrical files remain
unchanged. Native design and fabrication files are identified in
[SHA256SUMS](review/SHA256SUMS).

The `placement.json` table records `[X mm, Y mm, rotation degrees, layer]`
in front-view board coordinates, including the final back-side J1 transform.
All entries are checked against the native PCB by `verify_rear_edge.py`.

## Reproduce checks and outputs

From the repository root with KiCad 10, Python 3 and its required modules:

```sh
kicad-cli sch export netlist hardware/board/PICOTRON-232-W.kicad_sch --format kicadxml --output docs/hardware/review/netlist.xml
kicad-cli sch erc hardware/board/PICOTRON-232-W.kicad_sch --format json --output docs/hardware/review/erc.json --exit-code-violations
kicad-cli pcb drc hardware/board/PICOTRON-232-W.kicad_pcb --format json --output docs/hardware/review/drc.json --schematic-parity --refill-zones --save-board --exit-code-violations
python3 scripts/verify_hardware.py
python3 scripts/verify_rear_edge.py
python3 scripts/hardware_tables.py
python3 scripts/export_hardware.py
python3 scripts/review_hardware.py
python3 scripts/verify_fabrication.py
python3 scripts/render_hardware.py --models /path/to/kicad/3dmodels
```

The review script needs Gerbonara; the render/export scripts accept
`--kicad-cli /path/to/kicad-cli`. The local environment used the existing
Flatpak KiCad binaries/libraries with temporary configuration paths, without
changing the user's installation or preferences.

The generator sequence below **replaces the D schematic/PCB**, so run it in a
clean copy when reproducing the scripted design. It reads shared helper/library
sources and writes only Revision D; it never calls the C generator.

```sh
python3 scripts/board_design.py
kicad-cli sch export netlist hardware/board/PICOTRON-232-W.kicad_sch --format kicadxml --output docs/hardware/review/netlist.xml
# The following two scripts need KiCad's pcbnew Python module:
python3 scripts/board_layout.py
python3 scripts/board_layout.py docs/hardware/review/routed.ses
python3 scripts/board_finish.py
# Repeat checks and exports above before using resulting artifacts.
```

## Roadmap: after D1/D2 arrive

Agreed 2026-11-26; updated with the 2026-11-28 boot observation and
2026-11-29 P/L passes above. The initial
checkpoint followed successful USB-powered serial and
passive Wi-Fi scan tests. D1/D2 were absent during those tests. The installed
firmware at that checkpoint was **0.2.0 `picotron232w_bench.uf2`**; the recorded state was disarmed,
fault-free, with empty queues and UART at 9600 baud. Cold startup defaults to
115200. Those USB tests did not exercise CPC bus service. The subsequent MX4
boot observation alone did not establish active register operation. P/L have
since passed on the real CPC; supply current and bus timing remain unmeasured.

The next steps are sequential. Fitting the diodes completes the power paths;
it does not establish readiness for normal CPC operation. Keep the bench
image for initial power checks. The owner has since requested an automatically
arming image; 0.3.0 `picotron232w_cpc.uf2` is provided for the active tests in stage 5,
with clock/reset/fault gates retained.

The owner's already manufactured board has the older PJ-102AH round holes.
Before testing through J5, fit that matching jack or use a secured, correctly
wired adapter. The new PJ-002A slots in this repository apply to newly fabricated
boards; changing the CAD files does not change the assembled board.

### 1. Unpowered assembly and connector checks

- [ ] Disconnect CPC, USB and external power before fitting or moving parts.
- [ ] Fit **D1/D2 1N5819**, with each cathode band toward **square pad 1**.
  Inspect the joints and check for supply-to-ground shorts, allowing bulk
  capacitors to charge during resistance measurements.
- [ ] Confirm +5 V and ground continuity through the actual host connector or
  MX4 cable against the [contact map](connector-pinmap.csv). Confirm connector
  orientation and the fitted LVC parts; do not infer correctness from cable keys.

### 2. Power-path tests with the CPC disconnected

- [ ] Use a current-limited, regulated **5 V** supply. Test J5 through D2 with
  **JP3 open**; J5 is centre-positive, 5.5/2.1 mm. Leave USB disconnected so it
  cannot mask a failed diode path or bypass the current measurement.
- [ ] Separately test the CPC-feed path through D1 using the bench supply,
  with the CPC still disconnected. Identify the host-side input before wiring:
  JP3 pin 1 is CPC +5 V; fitting the shunt connects it through D1 to VSYS.
  Supply return is TP1/GND. Disconnect power before changing the test wiring.
- [ ] For each path, record input voltage/current, **VSYS at Pico physical
  pin 39** (input voltage minus the diode drop), and **3V3 at physical pin 36**
  (approximately 3.3 V), referenced to **TP1/GND**. Use the
  [physical pin map](pico-pinmap.csv), not GPIO numbers.
- [ ] Check repeated cold starts, rail stability and absence of rapid heating
  or unexpected resets. Record the supply's current limit and measured draw;
  the 100 mA carrier allowance is a design budget, not a measured total or a
  prescribed supply limit. Establish CPC/backplane power headroom before
  relying on host power.

### 3. Verify the bus remains disabled

- [ ] With the bench firmware running and the board disconnected from the
  CPC, measure **TP2/BUS_DISABLE**
  and **TP3/WAIT_EN_n**: both should be approximately **3.3 V**, disabling U1
  and releasing own WAIT. TP4/READY is a different signal.
- [ ] Confirm USB `status` reports `ready=1 armed=0 requested=0 fault=0`,
  `/OE=1` and `/WAIT_EN=1`. Reconnecting USB powers the carrier too; do this
  separately from the single-source measurements above.

### 4. First CPC connection, still disarmed

- [ ] Proceed only after the preceding checks pass. Disconnect every supply
  before fitting the board to the CPC. Keep **`picotron232w_bench.uf2`**, fit **JP3**
  for CPC power, and initially leave USB and external power disconnected.
- [x] Owner reports normal CPC boot through **MX4**, three Pico flashes and
  carrier power LED on (2026-11-28, 0.2.0 bench).
- [x] Owner confirmed normal CPC boot with back-mounted J1 on the new board
  (2026-12-06). The original board had J1 on the front.
- [ ] Measure rail stability and check that no component heats rapidly. A blank screen, unstable
  operation or rapid heating means switch off and investigate before retrying.
- [x] Record the MX4 observation as a **disarmed boot observation only**. It does not establish
  register operation or timing margins. Removing JP3 alone is not sufficient
  to make an attached board unpowered if USB or external power is present.

### 5. CPC functional tests and instrumented qualification

- [ ] Plan the controlled arming test with an oscilloscope on the standard
  4 MHz CPC. Check initial WAIT setup, read-data setup/hold, write sampling,
  bus release and direction changes, then the fault/reset cases below.
  Active bus timing can only be measured while servicing controlled cycles;
  a normal disarmed boot is not evidence for it.
- [x] **P passed on real CPC hardware**, owner-confirmed 2026-11-29:
  protocol/baud-change/readback checks and initial baud restoration.
- [x] **L passed on real CPC hardware**, owner-confirmed 2026-11-29:
  all 256 DB9 loopback byte values at 9600 and initial baud restoration.
  See the [diagnostic](../../software/diagnostics/README.md) and detailed report
  above. These passes do not mark the pending timing/power measurements complete.
  Fit or remove the DB9 2–3 link only with all supplies off. A BASIC timeout
  cannot recover a CPU held indefinitely in WAIT.
- [x] **External RS232 peer works**, owner-confirmed 2026-12-05:
  usi4ewenterm 0.2.0 through DB9 to a Sun SS20 at 9600 8N1; reported as
  working well. Detailed settings and measurements were not supplied.
- [ ] Follow with sustained serial traffic, error counters and thermal/power behavior.
  Test 0.4.0 USB `wifi join`, DHCP, LAN ping and `wifi off`, including failure
  and reconnect behavior, followed by concurrent CPC/radio tests with counters
  and rail/current measurements. Run the new NETTEST BASIC probe, then DNS,
  TCP client/listener, UDP, NTP and mode-switch/reset tests on 0.4.0. Record
  exact firmware identity and counters for those tests.

Record dates, setup, measurements, captures and failures here and in the
[firmware validation record](../../firmware/pico-w/VALIDATION.md) as each
stage is completed. Physical results now include MX4 and edge-connector boot,
P/L, and the [new board’s Wi-Fi and RS232 sessions](#new-board-cpc-tests).
Measurements and extended traffic tests remain open.

## 0.4.0 network firmware milestone — 2026-11-29

- [x] Separate `feature/rev-d-perrynet-selector` branch; RS232 default and CPC/USB selector.
- [x] PerryNet v1 backend, settings persistence, USB helper and CPC NETTEST.
- [x] Reference/callback, sanitizer, concurrent queue, PIO and BASIC-ROM tests.
- [x] Owner flashed 0.4.0. USB inspection found saved configuration loaded,
  association/DHCP successful, one attempt (~12.2 s), no disconnects, binary
  PerryNet PING passing and NTP time valid. Bus was disarmed during that check.
- [x] After the diagnostic update, the owner reported a connection and IP on
  NETTEST's first try in the CPC-only setup. No firmware change was supplied.
  Connection counters, boot trace and a network payload transfer were not reported.
- [ ] Investigate the earlier CPC-only failure: after >60 s, NETTEST reported state 4,
  connected 0 and IP 0.0.0.0. D1 and JP3 are confirmed fitted. The CPC is far from
  the USB-test PC, so both supply and radio conditions differ. Repeat cold starts
  with NETTEST, recording the initial state/counters before any optional retry;
  do not attribute the failure to supply or credentials without further evidence.
- [ ] Complete real TCP client/listener, UDP transfer and concurrent CPC tests.
- [ ] Qualify simultaneous CPC/network traffic, mode/reset recovery and settings saves
  with rails/current and WAIT/data timing observed.

[Usage and adaptations](../../firmware/pico-w/PERRYNET.md). Earlier real P/L
results do not count as hardware qualification of these new images.

## usi4ewenterm client — 2026-12-04

- [x] [Ewenterm port](../../software/pico4ewenterm/README.md) with a native
  FBD0/FBD1 PerryNet driver, Wi-Fi retry and hostname/IP TCP connection menu.
  The Pico firmware remains 0.4.0.
- [x] Shipped Z80 binary tested against the reference codec; DSK loader/menu
  tested on CPC 464/664/6128 ROMs. Further ROM cases cover a complete simulated
  Telnet session, remote close, retry, failed connect and missing adapter.
- [x] Run on the owner's CPC and connect to a real TCP peer: the owner
  confirmed a successful connection to `aardwolf.org` with 0.1.1 on 2026-12-05.
- [ ] Check sustained ANSI traffic, keyboard/negotiation, disconnect and reconnect.
- [ ] Continue investigating intermittent Wi-Fi startup: after the earlier
  successful report, the owner needed a second retry before receiving an IP.
  GeoBench's CPC NETTEST.APP paused then returned DNS FAIL; its inspected CPC
  build uses W5100/M4, not the Pico PerryNet driver, so it did not test this path.

## usi4ewenterm HELLO failure — 2026-12-05

- [x] Owner tested 0.1.0 on the CPC: startup reported no valid HELLO, local
  length error **130**, then restored RS232. BASIC NETTEST had previously
  shown an IP address. This is a failed terminal startup, not a TCP pass.
- [x] Built [0.1.1](../../software/pico4ewenterm/README.md) with conservative
  pacing before all FBD0/FBD1 I/O, plus a bounded startup frame dump and an
  error message that does not misdiagnose the firmware version. No Pico
  firmware or hardware change was made.
- [x] The shipped binary passes 12 protocol/UI test groups, including a
  simulated delayed bus rearm, and seven ROM cases across CPC 464/664/6128.
  Bypassing the delay reproduces error 130 in that controlled model; the
  paced driver passes. The model's 32 us rearm interval is an injected stress
  condition, not a measured latency. The existing firmware PIO waits on a
  worker-acknowledged finish IRQ, so rearm timing is a candidate explanation.
- [x] Owner retested 0.1.1 on 2026-12-05: startup worked and the terminal
  connected to `aardwolf.org`. This supports the bus-timing explanation for
  the earlier HELLO failure; it does not establish the exact failure mechanism
  or quantify the timing margin. No bus trace was supplied.
- [ ] Check sustained traffic, negotiation, disconnect/reconnect and throughput
  with a real TCP peer. Conservative client pacing does not
  replace the pending bus timing measurements below.

## usi4ewenterm speed update — 2026-12-05

- [x] Owner reported 0.1.1 seems stable, but `towel.blinkenlights.nl` ASCII
  Star Wars is very sluggish. This is a qualitative observation; no transfer
  rate or bus trace was supplied.
- [x] Built 0.1.2 with 256-byte TCP pulls, table-based CRC and less frequent
  firmware polling during reception. All frames still receive CRC checks.
  Safe retains the 64-iteration delay; optional **F** selects 16-iteration
  Fast timing. Startup and mode writes remain conservative. Transport errors
  restore Safe and end the operation without replaying TCP reads or writes.
- [x] Fifteen shipped-binary test groups and eight CPC ROM scenarios pass,
  including full-size receives with Telnet negotiation, Safe/Fast menu control,
  Fast-to-Safe fallback, timeout/cancellation and terminal sessions at both speeds.
- [x] [Instruction-cost benchmark](../../software/pico4ewenterm/review/performance.json)
  against 0.1.1: Safe 1.39× receive / 1.23× receive-plus-drawing speedup; Fast
  2.98× / 1.82×. This is a CPU model excluding firmware-call bodies, contention,
  interrupts, PIO WAIT and network delays, not a CPC throughput measurement.
- [ ] Owner retest 0.1.2 Safe, then F/Fast on the same ASCII stream; record
  stability, any automatic Safe fallback, responsiveness and reconnect behavior.
  No new Pico image is needed; firmware remains 0.4.0.

## usi4ewenterm RS232 option — 2026-12-05

- [x] Built terminal version 0.2.0 with **T** for onboard DB9 setup and a raw
  RS232 session using the existing 0.4.0 firmware. Defaults: 9600, 8N1, no flow
  control, echo off, CR. Exposes all eight firmware-supported rates, local
  echo, CR/CRLF and Safe/Fast bus timing. Wi-Fi association is not required.
- [x] Baud changes use Safe timing and require the complete firmware SPEED
  acknowledgement with a two-second timeout/cancellation. The reply is consumed
  before displaying peer data. RS232 bypasses Telnet and SLIP; mode transitions
  clear queues and old sockets without changing saved Wi-Fi settings.
- [x] 21 shipped-binary test groups pass, including raw bytes 0–255, all baud
  rates, echo/newlines/arrows, timeout/bad baud replies, and Wi-Fi keyboard
  regression checks. 13 ROM cases pass, including serial sessions on CPC
  464/664/6128, offline Wi-Fi, baud setup failure, UART peer echo and an injected
  SHIFT+ESC key-matrix press. The backend uses production protocol/framing C
  code with controlled network/UART peers; it does not simulate physical UART
  clocks, RS232 levels or electrical timing.
- [x] Owner confirmed on 2026-12-05 that **0.2.0 works well with a Sun SS20**
  connected through the onboard DB9 at **9600 8N1**. This records functional
  use with an external serial peer. The cable pin mapping, bus speed profile,
  echo/line-ending options, session duration and error counters were not supplied.
- [ ] Test other required rates and record detailed checks of both directions,
  echo/line endings, SHIFT+ESC, repeat opens and return to Wi-Fi. A selectable
  wire baud does not guarantee sustained display throughput; UART queue
  overflows and hardware line errors are not exposed in this client.

## sysinst setup and status — 2026-12-05

- [x] Firmware **0.5.0** implements a native USB `sysinst` menu for Wi-Fi
  credentials, auto-connect, power-on transport and DB9 baud. Edits are staged
  until Save; passwords are masked. The fixed `&FBD0`/`&FBD1` ports are read-only.
- [x] **V / `sysinst status`** shows the current transport/baud, bus state,
  connected AP, signal, IP/gateway/DNS and saved configuration, refreshing every
  second. The active AP is tracked separately from saved credentials.
- [x] Existing Wi-Fi records migrate without erasing credentials. Software
  checks cover the UI, persistence/interrupted writes, startup routing and
  existing bus/serial/PerryNet behavior. Both UF2 variants are built and checked.
  [Setup guide](../../firmware/pico-w/SETUP.md) and
  [validation evidence](../../firmware/pico-w/VALIDATION.md#050-sysinst-setup-and-live-status).
- [ ] Flash and test 0.5.0 on the real Pico: verify migrated SSID/password-present,
  connected AP/IP, masked input, Save and persistence over a cold restart.
- [ ] Verify custom power-on baud/transport, auto-connect OFF plus explicit join,
  and CPC reset returning to RS232/115200. Test Status with a temporary AP that
  differs from the saved one; confirm the two are labelled separately.
- [ ] Repeat P/L, NETTEST and PICO4EWEN Wi-Fi/RS232 sessions on MX4 with Status
  refreshing and settings saves. Record firmware identity, fault/drop counters
  and measured power/bus behavior; prior hardware passes do not qualify 0.5.0.

## Outstanding qualification

- Qualify the [experimental D bus/RS232 implementation](../../firmware/pico-w/README.md)
  against the [D firmware contract](../../firmware/HARDWARE-CONTRACT.md). Implement
  the remaining USIfAC modes. The 0.4.0 RS232/Wi-Fi selector and PerryNet v1
  backend are implemented and software-tested; qualify them on the real board.
  Prove PIO/DMA allocation
  and bus timing with CYW43 networking active; startup LED use is not that test.
- Measure initial WAIT setup, data settling/hold, bus release, read/write
  turnaround, interrupt-acknowledge exclusion and back-to-back transactions.
  Exercise host reset, watchdog, stalled FIFOs/DMA, USB, flash activity and
  Wi-Fi association/reconnects. There is no independent hardware timeout.
- Measure rails and total/source current with RF transmission and a loaded
  DB9; verify host/external/USB isolation, inrush, sequencing and host-off with
  USB still supplying the carrier. The 100 mA carrier allowance is a planning
  budget, not a measured or guaranteed worst-case load.
- Check connector/cable mating, array pinout, socket heights, module support,
  USB access, case clearance and antenna performance with actual parts.

No fabrication order, certification or physical compatibility claim is made.
