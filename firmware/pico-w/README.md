# PICOTRON/232/W Pico W bring-up firmware — 1.0.0 experimental

PICOTRON/232/W 1.0 firmware for the **RP2040 Pico W / Pico WH** and the
[RS232-only Pico / Pico H](#plain-pico-rs232).
Implements the ordinary USIfAC byte registers, DB9 RS232 and a USB diagnostic
console. **1.0.0 is the first PICOTRON release**, carrying forward the predecessor
0.5.0 `sysinst` setup, live Status view, saved startup preferences and
RS232/Wi-Fi selector with PerryNet.
See the [USB setup and status guide](SETUP.md) for Wi-Fi configuration in Minicom.
See the [selector, compatibility matrix, CPC test and USB helper](PERRYNET.md).
The development build adds a single-client raw TCP–RS232 bridge. Use
`sysinst` to switch it on or off, select its TCP port, and see the address
to connect to. [Bridge setup and local build instructions](SETUP.md#wi-fi-to-rs232-bridge-development-build).
The CPC image automatically requests bus access after the three startup flashes.
Previous 0.1.0/0.2.0 images passed USB-powered RS232 tests; 0.2.0 passed passive
Wi-Fi scans. The owner reported a stable MX4 boot with the disarmed 0.2.0 image.
On 2026-11-29 the owner confirmed both CPC diagnostic P and the 256-byte DB9 loopback L passed on real hardware;
[the exact installed image was not captured in that report](VALIDATION.md#owner-reported-cpc-diagnostic-pass--2026-11-29).
A later USB-connected 0.4.0 check passed Wi-Fi association/DHCP, binary PerryNet PING and network time.
An initial CPC-only run failed to connect; the owner later reported a connection
and IP on NETTEST's first try there. The earlier failure remains unexplained.
[Observed results and limits](VALIDATION.md#040-wi-fi-observation-and-cpc-only-failure--2026-11-29).
On the new board the CPC booted with J1 mounted on the back. NETTEST, DIAG and
PICO4EWN sessions over Wi-Fi and RS232 worked. Sustained concurrent traffic,
bus timing and power measurements remain open. [New board tests](../../docs/hardware/VALIDATION.md#new-board-cpc-tests).
The PerryNet socket backend has software tests; original burst/file-loader modes remain unimplemented. The carrier pin mapping and WAIT polarity are specific to this design. All images target RP2040.

## Which file to flash

For flashing, Minicom access, CPC diagnostics and Wi-Fi on a **Pico W / WH**, use the [PICOTRON/232/W guide](../../docs/hardware/BRINGUP-GUIDE.md).

| Image | Startup behavior |
| --- | --- |
| [picotron232w_bench.uf2](dist/picotron232w_bench.uf2) — isolated bench testing | CPC data bus disconnected, WAIT released. USB console and RS232 work. `arm` explicitly enables experimental CPC service when clock/reset permit. |
| **[picotron232w_cpc.uf2](dist/picotron232w_cpc.uf2)** — requested automatic arming | Same firmware, requests CPC service automatically after initialization and LED flashes. Intended for instrumented CPC qualification after bench tests. |

**The Pico W's onboard green LED flashes three times**, 200 ms on / 200 ms off,
then stays off. CPC bus access remains disabled during this sequence. The
flashes mean the firmware initialized, not that a CPC was detected or that the
hardware passed a self-test. `status` distinguishes initialized, armed and fault
states. A watchdog reboot stays disarmed even with the `cpc` image; it requires
an explicit USB `arm` or a subsequent clean power cycle. An LED initialization
failure also prevents automatic arming.

Carrier LEDs are unchanged: **D5 power stays on**, D6 TX and D7 RX indicate UART
line activity and are normally off at idle. The firmware cannot blink D5/D7
independently: D5 is supply-wired and D7 shares U3's RX output. Do not configure
GP1 as an output to imitate an LED test.

1. Disconnect the carrier from the CPC, external supply and USB. USB alone
   powers this entire carrier; opening JP3 does not isolate USB power.
2. Hold the Pico W **BOOTSEL** button while connecting its USB cable to a PC.
   Release the button when **RPI-RP2** appears.
3. Copy **`picotron232w_cpc.uf2`** for automatic CPC arming, or **`picotron232w_bench.uf2`**
   for isolated bench testing, to RPI-RP2. It reboots automatically; expect three
   onboard flashes. This is a UF2 for the Pico W, not a PIC HEX or ESP8266 image.
4. Open the new USB serial port (typically `/dev/ttyACM0` or a Windows COM port).
   Use local echo OFF for `sysinst`; it echoes input and masks passwords.
   Ordinary commands do not echo. 115200 is a convenient USB-terminal setting
   but does **not** select the DB9 baud. Send `help`, then `status`.
5. With the carrier off the CPC, expect `ready=1 armed=0 fault=0 led=1`,
   `/OE=1`, `/WAIT_EN=1`. The CPC image has `requested=1`, the bench image 0. With no CPC,
   clock/reset/status input values are not a host test. Check rails/current,
   UART idle levels and absence of overheating before further testing.

## Plain Pico RS232

For an **RP2040 Raspberry Pi Pico or Pico H** in the PICOTRON carrier, use the
[CPC image](dist/pico-rs232/picotron232_pico_cpc.uf2) for normal operation or the
[bench image](dist/pico-rs232/picotron232_pico_bench.uf2) for a disarmed startup.

1. Disconnect the carrier from the CPC and external power. Hold BOOTSEL while
   connecting the Pico to USB, then copy the chosen UF2 to **RPI-RP2**.
2. The green GP25 LED flashes three times. In Minicom, `status` identifies
   `1.0.0-rs232.1 cpc` or `1.0.0-rs232.1 bench`. The CPC image requests bus
   access when the CPC clock and reset permit. The bench image requires USB `arm`.
3. DB9 starts at **115200 baud, 8N1** on a fresh module. In `sysinst`, press
   **5** to choose a power-on baud rate, **S** to save, and **V** for live
   status. **D** restores the serial default after confirmation. The plain Pico
   always starts in RS232 mode and preserves any stored Pico W network profile.
4. With power off, connect the carrier to the CPC. Run **DIAG**, then **P** to
   check identity and baud control at `&FBD0` / `&FBD1`. For a terminal,
   run **PICO4EWN**, press **T**, and select the baud for the serial peer.
   [DIAG and optional DB9 loopback](../../software/diagnostics/README.md).

The firmware answers local PerryNet HELLO, PING and offline status so existing
CPC terminals can discover the board. HELLO reports zero network capabilities,
channels and listeners. Network requests return `PN_UNSUPPORTED`. Select
control 32 for the raw DB9 stream. USB console commands and CPC baud controls
use the same serial path as the Pico W.

## USB console and DB9 bench test

Commands are case-sensitive, line-oriented, CR or LF terminated. USB join is
RAM-only; `sysinst` Save or PerryNet SETTINGS_SAVE explicitly writes flash. No serial payload is automatically echoed on USB.

| Command | Meaning |
| --- | --- |
| `sysinst` / `sysinst status` | [Saved setup / live Status view](SETUP.md); ANSI 80x24, local echo OFF |
| `status` | Mode, arm/fault state, GPIOs, nominal/actual/pending baud, queue depths and counters |
| `mode` / `mode rs232` / `mode wifi` | Inspect/select DB9 or PerryNet; selection clears queues and closes sessions |
| `arm` / `disarm` | Explicitly enable CPC service / immediately override OE and WAIT to disabled/released |
| `baud 9600` | Set supported UART baud; clears queued traffic; inspect `status` until pending=0 |
| `tx 00 55 AA FF` | Send hexadecimal bytes through the selected stream; up to 64 bytes; maximum command line 255 characters |
| `rx` | Consume and print up to 128 received bytes in hex; also consumes them from the CPC RX queue |
| `clear` | Clear the received-data queue |
| `reset` | Select RS232, clear queues and request default 115200 baud; counters remain diagnostic history |
| `wifi scan` | Passive 2.4 GHz AP scan, only with CPC bus disarmed; lists channel/RSSI/SSID |
| `wifi status` | Last scan and current connection, IP/netmask/gateway/DNS/MAC when connected |
| `wifi join "SSID" "PASSWORD"` | Join a 2.4 GHz WPA2-Personal AP and obtain an IPv4 lease; works with bus armed |
| `wifi join-open "SSID"` | Explicitly join an unsecured AP using DHCP |
| `wifi off` | Cancel/disconnect, deinitialize driver and power the radio off; bus arm state unchanged |
| `bootsel` | Disconnect the CPC data bus, release WAIT and reboot into the USB UF2 loader |

For an isolated bench loopback, power off and connect **DB9 pins 2 and 3**
together (verify stamped pin numbers). Power through USB with no CPC connected.
Send `mode rs232`, then `baud 9600`, check `status` for pending=0, then `clear` and `tx 00 55 AA FF`.
After a short pause, `rx` must return **`00 55 AA FF`**. This exercises the UART,
U3 and the MAX3232 transmit/receive paths. Use a real RS232 adapter for external
serial testing, not a bare TTL USB-UART cable on DB9. D is wired with DB9 pin 2
TX output, pin 3 RX input and pin 5 ground.

The [automated hardware loopback script](tests/hardware_loopback.py) checks all
byte values at every supported rate, full-buffer handling and repeated transfers.
It requires Linux, Python/pyserial, an exclusive serial port and the DB9 link;
**keep the CPC and other serial devices disconnected**. It refuses an armed or
faulted board, never sends arm/reset/flash commands, and restores 9600 baud.
Find the Pico's serial number with `python3 -m serial.tools.list_ports -v`, then:

```sh
python3 firmware/pico-w/tests/hardware_loopback.py \
  --port /dev/ttyACM0 --serial-number YOUR_PICO_SERIAL \
  --version 1.0.0 \
  --output /tmp/rev-d-loopback.json
```

Close Minicom first. If necessary, grant temporary port access with
`sudo setfacl -m "u:$(id -un):rw" /dev/ttyACM0`; reconnecting recreates the device
and may require repeating it. [Actual test results and limitations](VALIDATION.md#powered-usbrs232-test).

## Wi-Fi scan diagnostic

On the bench image, with the board disconnected from the CPC, enter:

```text
wifi scan
wifi status
```

Allow up to 15 seconds for the scan. Each `AP` line gives the channel, RSSI in
dBm (less negative means stronger), and SSID. Results are sorted strongest
first, deduplicated by BSSID and limited to 64 entries. Non-printable SSID bytes,
quotes and backslashes are shown as `\xHH`, so network names cannot inject
terminal controls. An empty SSID indicates a hidden/unspecified name in the
scan result. Omitted-result counts may include repeated observations above
the capacity limit.

This is a **passive 2.4 GHz scan**, using the SDK's default worldwide country
settings: no password, association, DHCP or Internet traffic. It does not
discover 5 GHz-only networks or exercise the PerryNet network backend. The driver is
deinitialized and the radio powered off when the scan ends. Scan/interface
failures are reported; scanning stops after about 12 seconds, with a 15-second
watchdog-feed deadline covering a driver stall. `wifi scan` refuses to run while
`armed=1`, `requested=1`, or a firmware fault is present. On the CPC image an
explicit `disarm` is required first. Also use `wifi off` if connected/joining. Do not use scanning as a CPC timing test.

Three consecutive scans on the owner's assembled board found 14, 14 and 15 APs
in about 2.2 seconds each. No faults, watchdog resets or serial regressions were
reported. [Results and limits](VALIDATION.md#powered-wi-fi-scan-test).
The Linux/pyserial harness repeats the scan and verifies the status after each
one; its report omits network names:

```sh
python3 firmware/pico-w/tests/hardware_wifi.py \
  --port /dev/ttyACM0 --serial-number YOUR_PICO_SERIAL \
  --output /tmp/rev-d-wifi.json
```

## Connect to Wi-Fi

On the USB console (not the CPC BASIC prompt), send:

```text
wifi join "Your SSID" "Your password"
wifi status
```

The command starts association asynchronously; the console stays responsive.
On success it prints `state=connected`, `link=3`, the DHCP IPv4 address,
netmask, gateway, DNS and MAC. Use the displayed IP for a ping from a PC on the
same LAN (AP client isolation may block it). `wifi off` cancels or disconnects.
`status` still reports CPC bus/fault counters independently of `wifi status`.

SSID is 1–32 printable ASCII bytes, password 8–63 bytes. Quote both strings;
inside quotes, escape a quote as `\"` and a backslash as `\\`. For an open AP,
use `wifi join-open "Your SSID"` explicitly. WPA3-only, enterprise authentication,
5 GHz-only APs and 64-digit raw PSKs are not supported by this command.
Malformed input leaves an existing connection intact; use `wifi off` before
joining a different AP. Passwords are not echoed or included in status/errors.
Disable your terminal's local echo/logging while entering credentials if needed.
USB join credentials are RAM-only. PerryNet WIFI_SET plus SETTINGS_SAVE explicitly
stores credentials; startup connection follows the saved auto-connect preference
(default ON). [sysinst](SETUP.md) offers the same persistent setup in Minicom.

Association/DHCP has a 30-second deadline. Negative driver status, loss of link
or expiry is reported and the radio shut down; retry explicitly. A connected
link returning to an intermediate state gets up to 30 seconds to recover.
No CPC bus arm/fault state is changed by join/off. The core-0 poll loop services
lwIP while core 1 continues serial/bus work; a stalled network operation stops
watchdog feeds after its bounded deadline. All PIO0 resources remain reserved
for the CPC. This architecture supports concurrent operation, but its timing,
RF power draw and real association/DHCP still need testing on this board.

Wi-Fi association does not itself select the CPC transport. Use USB `mode wifi`
or CPC `OUT &FBD1,33` for PerryNet v1; `mode rs232` / `OUT &FBD1,32` restores DB9.
The [PerryNet guide](PERRYNET.md) describes socket commands and compatibility.
No listener is opened until a client requests TCP_LISTEN.

## CPC registers and compatibility limits

Canonical ports are **`&FBD0` data** and **`&FBD1` control/status**. Partial address
decode is `(address & &0420)=0`; A0 selects the register. Interrupt acknowledge,
memory cycles, reset and simultaneous /RD+/WR are excluded. Data is raw binary,
8 data bits, no parity, 1 stop bit, no RTS/CTS. Factory cold default is **115200 baud**; [sysinst](SETUP.md) can save a
different power-on baud and transport. CPC reset/control 0 still restores RS232/115200.

| Operation | Result |
| --- | --- |
| `OUT &FBD0,byte` | Queue a byte to the selected stream |
| `INP(&FBD0)` | Consume one RX byte; 0 if empty (check status first) |
| `INP(&FBD1)` | 1 when RX empty, 255 when data is available |
| Control 0 | Select RS232, clear queues and restore 115200; no reply |
| Control 1 | Clear RX queue |
| Control 3 | Normal byte mode; already the active mode |
| Control 10/11/12/13/14/15/16 | 300/2400/9600/19200/38400/57600/115200 baud |
| Control 20 | 31250 baud (MIDI rate; DB9 is still RS232 electrically) |
| Control 30 | Report current nominal baud |
| Control 31 (0.3.0+) | Read-only identity: revision, firmware version, image and canonical ports |
| Controls 32 / 33 (0.4.0+) | Select RS232 / Wi-Fi PerryNet; clear queues and close sessions |
| Control 34 (0.4.0+) | ASCII mode query; avoid during a PerryNet session |
| Control 2 | `ERROR:BURST` reply; burst mode remains disabled |
| Controls 17–19 | `ERROR:BAUD`; current rate retained |
| Other controls | `ERROR:COMMAND` |

Identity is exactly `\r\nREV:D;FW:1.0.0;IMAGE:cpc;DATA:FBD0;CTRL:FBD1\r\n`
(or `IMAGE:bench`). This is a PICOTRON/232/W extension; 0.2.0 responds
`ERROR:COMMAND`. It does not clear queues, change baud or arm/disarm the bus.

Baud/report replies are exactly `\r\nSPEED:9600\r\n` (substitute the selected
rate); errors also have leading/trailing CRLF. A baud-change acknowledgement
appears only after the UART was reconfigured. Nominal baud is reported to the
CPC; `status` additionally reports the realized divider rate. Change baud only
when transmission/reception is idle: queued traffic and UART FIFO contents may
be discarded. Command 30 during a pending change reports the still-current rate.

The fitted [Maxim MAX3232 guarantees 120 kbit/s](https://www.analog.com/media/en/technical-documentation/data-sheets/max3222-max3241.pdf),
so 230400/460800/576000 settings are deliberately unsupported. There are 4096-byte
RX and TX queues. Full queues **drop new bytes** and increment visible USB
counters; status 1/255 is retained for compatibility and does not report TX
capacity. Pace output to the selected baud. There is no promise of lossless
unpaced block transfer or hardware flow control. PerryNet clients should keep
one request outstanding and use pull TCP for slow readers.
Control replies are inserted atomically into RX, or dropped whole with a counter.

A separate [CPC BASIC diagnostic and disk](../../software/diagnostics/README.md)
prints the port map and identity, verifies baud changes/readback, and optionally
checks all 256 byte values through DB9 loopback. It restores the initial baud.
The original Revision A diagnostic and PIC firmware remain unchanged.

## Bus implementation and protection

PIO0 uses **29 instructions and SM0/SM1** for read/write qualification, plus
**three instructions on SM2** to latch clock edges (32 instructions total).
All four PIO0 SMs are reserved so the startup CYW43 LED driver allocates from PIO1.
The LED uses the official driver in polling mode. The startup driver is torn
down before bus arming. Disarmed-only passive scans likewise release resources
at completion. An explicit `wifi join` initializes the CYW43 driver on PIO1
and retains its DMA/IRQ resources while connected. lwIP runs in NO_SYS poll
mode exclusively on core 0; core 1 never enters the non-thread-safe network
stack. Bluetooth is disabled; PerryNet clients can explicitly open TCP listeners. See the
[SDK polling architecture documentation](https://www.raspberrypi.com/documentation/pico-sdk/networking.html#pico_cyw43_arch).

Core 1 alone owns UART, protocol queues and bus transactions; core 0 owns USB
and a dedicated 100 µs safety timer. Inter-core commands use a bounded mailbox.
PIO asserts WAIT **without CPU/IRQ assistance**, checks controls/reset while
awaiting replies, and disables U1/releases WAIT when qualification ends. FIFO
operations do not block. An end-of-cycle IRQ stalls that SM until the CPU clears
stale FIFO words, preventing an aborted reply from entering the next cycle.
Read consumption/write side effects occur once the PIO release marker is seen.

U1 is disabled before CPU direction/data changes. PIO enables it only after
those changes and inserts a settling interval before the write-data snapshot.
Read data stays stable while the host holds its strobe, including when another
device holds READY low. Arming requires observed CPC clock transitions, reset
released and /IORQ idle; the PIO itself waits for inactive /IORQ before scanning.
CPC reset selects RS232, clears protocol queues and restores the default baud. Loss of observed
clock transitions for 10 ms disarms the bus; recovery can rearm when still requested.

The timer disconnects U1 before releasing WAIT on a fault. It detects a sampled
continuous own-WAIT stretch of 1 ms, bus enable of 10 ms or core-1 heartbeat loss
of 2 ms. Sampling adds up to about 200 µs to these thresholds under normal timer
service. A hardware watchdog resets after 100 ms without healthy timer/worker
service (8 s during LED startup). A stalled arm/stop critical section can prevent
the timer acquiring its lock; the watchdog is then the fallback. These are
software protections, **not an independent hardware interlock**. A 10 ms external
READY hold deliberately faults rather than keeping the bus driven indefinitely.

Fault numbers: 0 none; 1 own WAIT timeout; 2 bus-enable timeout; 3 worker service
timeout; 4 unexpected FIFO/transaction state; 5 onboard LED initialization failed.
Faults latch, force the outputs safe and cancel automatic arming. Inspect
`status` and investigate before an explicit `arm`. Watchdog-reboot status is
reported separately by `wd_boot=1`.

All executable bus/protocol/USB code and normal constants are copied to SRAM;
only startup trampolines and CYW43 resource blobs remain in flash and may be read by core 0 during
network initialization while the bus is armed. PerryNet saves program one pre-erased flash page while core 1 continues
SRAM-only bus service and its local safety monitor. Sector erase occurs only
before core-1 startup; see [storage limits](PERRYNET.md). Baud changes use a nonblocking 15-bit-time
settling state, avoiding the SDK's synchronous delay inside bus service.

## Timing evidence and remaining qualification

The opcode model includes the RP2040 two-clock input synchronizers. At the
default **125 MHz** it observes at most **9 clocks (72 ns)** from stable selected
controls to own WAIT assertion, **11 clocks (88 ns)** through normal cycle end
and its finish IRQ, and **24 clocks (192 ns)** to settle after injected aborts.
These are modeled bounds for the tested state space, excluding LVC propagation,
board/cable effects and signal skew. Aborts during the enable/settle sequence
can briefly enable U1 from a previously qualified snapshot before the next check.
This must be included in bus-turnaround measurements.

The [RP2040 PIO specification](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf)
defines input synchronization, optional side-set, pin mapping and FIFO behavior.
Zilog's *Z80 CPU User Manual*, UM008011-0816, pp. 10–11, describes the automatic
I/O wait state and WAIT sampling. The model does not prove compliance at the
CPC connector. Before ordinary CPC use, scope CLK, /IORQ, /RD, /WR, READY, OE,
DIR and D0–D7 on the actual 4 MHz CPC: establish initial WAIT setup, read-data
setup/hold, write sampling, release and back-to-back turnaround margins. Turbo
CPCs are unsupported. Test reset at every transaction phase, power cycling while
USB remains powered, disconnect/reconnect of USB, saturated serial/USB traffic,
FIFO starvation and stalled cores. Check current and both supply rails.

The bench UF2 is the first image to use. The `cpc` UF2 and USB `arm` are provided
for that instrumented qualification; a passing BASIC test alone does not prove
timing margin, power integrity or immunity to the earlier Revision A heat fault.

## Rebuild and checks

Dependencies are external, not vendored: Pico SDK **2.2.0** at
`a1438dff1d38bd9c65dbd693f0e5db4b9ae91779`, TinyUSB
`86ad6e56c1700e85f1c5678607a762cfe3aa2f47`, CYW43 driver
`dd7568229f3bf7a37737b9e1ef250c26efe75b23`, lwIP
`77dcd25a72509eb83f72b033d219b1d40cd8eb95`; Arm GNU **14.3.Rel1 / GCC 14.3.1**.
Also install CMake, make, a native C/C++ compiler, Python 3.9+ and picotool
2.1.1 or compatible. The SDK builds pioasm 2.2.0 if not already installed.

```sh
git clone --branch 2.2.0 https://github.com/raspberrypi/pico-sdk.git /path/to/pico-sdk
git -C /path/to/pico-sdk submodule update --init lib/tinyusb lib/cyw43-driver lib/lwip
export PICO_SDK_PATH=/path/to/pico-sdk
export PICO_TOOLCHAIN_PATH=/path/to/arm-gnu-toolchain-14.3.rel1-x86_64-arm-none-eabi
python3 firmware/pico-w/build.py --publish
```

Optional environment variables: `CMAKE` (executable path), `PICOTOOL_DIR` and
`PIOASM_DIR` (CMake package directories), `CC_HOST` (native C compiler).
`--build-dir /tmp/rev-d-build` keeps intermediates outside the repository.
The build verifies pinned dependencies, compiles both images, exercises queue
and protocol behavior, checks PerryNet against its reference codec and controlled
lwIP callbacks, stresses cross-core queues, runs the assembled-PIO model, checks GPIOs against the
D schematic export and checks UF2 family/blocks and SRAM placement. `--publish`
copies successful images to `dist` and refreshes [SHA256SUMS](SHA256SUMS).

[Validation record](VALIDATION.md). No hardware test results are implied by
these software checks. The [third-party notices](licenses/README.md) accompany
the UF2s; retain them when redistributing binaries. This implementation does not
copy or modify the original PIC HEX or its archived project files.
