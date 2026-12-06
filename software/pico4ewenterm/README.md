# PICO4EWEN 1.0.0

An Ewenterm ANSI terminal for **PICOTRON/232/W**, with Wi-Fi TCP/Telnet via
PerryNet and a raw **onboard DB9 RS232** mode. Both use CPC ports **&FBD0
(data)** and **&FBD1 (control/status)**. It works with the existing **PICOTRON/232/W 1.0.0 CPC
firmware**, retaining compatibility with the predecessor 0.4.0+ firmware.

The CPC uses eight-character filenames, so run **`PICO4EWN`** (without the
second E). Replace both the old loader and binary when migrating. Version
1.0.0 renames the inherited 0.2.0 terminal; its transport behavior is preserved.

The ANSI renderer and CP437 font come from Fergus Leen's M4EWENTERM, based on
Ewen McNeill's Ewenterm. The M4 network layer has been replaced with a new
CPC PerryNet driver and streaming Telnet parser. The original projects remain
unchanged. See [source provenance](review/upstream.json) and [GPLv3 license](LICENSE).
The old `n4cewenterm` checkout now redirects to `n4c-nettools`; this port uses the
M4 original as its base and requires neither network board.

## Run on your CPC

Use the CPC firmware image and the fitted MX4 header or back-mounted J1 edge
socket. Wi-Fi connections need saved credentials. RS232 works offline. The
bench firmware needs USB `arm` first.

Copy these three files together to your Cyboard CF card, disk or other
CPC-readable storage:

- [PICO4EWN.BAS](dist/PICO4EWN.BAS)
- [PICO4EWN.BIN](dist/PICO4EWN.BIN)
- [CHARSET.BIN](dist/CHARSET.BIN)

Alternatively, use the complete [PICO4EWN.DSK](dist/PICO4EWN.DSK).
At the BASIC prompt in the directory containing the files:

```basic
RUN"PICO4EWN"
```

The program selects Wi-Fi, checks PerryNet HELLO and prints Wi-Fi state/IP.
State **3** with an address means connected. If necessary, press **R** to
join again using the loaded credentials. Allow up to 35 seconds; another R
starts another attempt. The observed intermittent connection problem is still
under investigation; this program provides a retry, not a radio firmware fix.

Press **C**, enter a hostname or IPv4 address, optionally followed by `:port`,
and press Return. The default port is 23. For example, `192.168.1.50:2323`
connects to a service you run at that LAN address and port. DNS resolution and
TCP connection run on the Pico; a response wait is limited to 20 seconds.

| Key | Action |
| --- | --- |
| C, at menu | Connect to hostname/IP and optional port |
| R, at menu | Join/retry Wi-Fi with loaded settings |
| S, at menu | Refresh Wi-Fi status and IP |
| F, at menu | Toggle Safe/Fast bus speed; startup always uses Safe |
| T, at menu | Open RS232 setup for the onboard DB9 |
| Q, at menu | Select RS232 and return to BASIC |
| SHIFT+ESC | Cancel a wait or disconnect the terminal |
| Return, in Wi-Fi terminal | Send CR+LF |
| Cursor keys, in terminal | Send ANSI cursor sequences |

A blank address or ESC cancels address entry. Hostnames are limited to 63
characters and ports to 1–65535. Disconnecting returns to the connection menu;
quitting restores RS232. Neither action disconnects the Wi-Fi radio or changes
saved settings. Selecting a route closes previous sockets and clears queues,
so stop other CPC clients and USB `rx`/helper sessions before starting.

The usual Ewenterm display is 80 × 25, with cursor movement, screen/line erasing
and basic ANSI attributes. Telnet negotiation supports ECHO, suppress-go-ahead,
NAWS (80 × 25) and terminal type `ANSI`; unsupported options are refused.
Negotiations and subnegotiations can cross TCP packet boundaries. Other keys
are sent as supplied by CPC firmware; this is a limited ANSI terminal, not a
complete VT100 implementation. It does not implement SSH/TLS or file transfers.

## Onboard RS232 terminal

Use the matching 1.0.0 loader and binary, or the complete DSK. Run `RUN"PICO4EWN"`, then press **T**. The initial local PerryNet
HELLO still checks the adapter, but a disconnected Wi-Fi status does not block
serial use.

The serial setup starts at **9600 baud, 8 data bits, no parity, 1 stop bit
(8N1), local echo off, Return sends CR**. Set the peer to the same baud and 8N1,
with hardware and software flow control both disabled.

| Serial setup key | Action |
| --- | --- |
| 1 / 2 / 3 / 4 | 300 / 2400 / 9600 / 19200 baud |
| 5 / 6 / 7 / 8 | 38400 / 57600 / 115200 / 31250 baud |
| E | Toggle local echo; leave off if the peer already echoes your typing |
| N | Toggle Return between CR and CR+LF |
| F | Toggle Safe/Fast CPC bus timing; independent of UART baud |
| C | Apply the selected baud and open the serial terminal |
| Q | Return to the Wi-Fi menu |
| SHIFT+ESC, during terminal use | Return to serial setup |

The same ANSI/CP437 display and arrow-key sequences are used in both modes.
RS232 bytes bypass Telnet and SLIP: `FF`, `C0` and `DB` are ordinary serial
data. Local echo affects only your display; with CR-only transmission, local
echo adds LF on screen without sending it to the peer. The terminal does not
implement XON/XOFF, RTS/CTS, DTR/DSR, parity selection or BREAK signalling.

Entering T selects the RS232 route and clears the previous session's queues.
C clears the queues again, changes baud and waits up to two seconds for the
exact firmware acknowledgement before displaying any peer data. Keep the peer
idle while changing settings. SHIFT+ESC stays on the RS232 route at the setup
menu, allowing queued output to drain. Q selects Wi-Fi again; changing routes
discards queued bytes and closes old network sockets. It does not erase Wi-Fi
credentials or disconnect the radio. The applied UART baud remains selected
after leaving the terminal; these UI preferences are not saved to flash.

Use the board's **RS232-level DB9**, with these signal connections:

| Board DB9 pin | Signal | Connect to peer |
| --- | --- | --- |
| 2 | TX output | RX input |
| 3 | RX input | TX output |
| 5 | Ground | Signal ground |

Choose the cable by signal direction; peer connector pin numbering may differ.
Remove any diagnostic 2–3 loopback link with power off before attaching a peer.
A bare TTL UART adapter is not an RS232-level peer for this DB9.

Start with Safe timing and 9600 baud. The available baud choices do not promise
that the CPC can draw sustained traffic at that wire rate. There is no flow
control, and the firmware's 4096-byte RX/TX queues can overflow if traffic
outpaces servicing. Raw serial has no frame CRC or automatic corruption
detection; the Wi-Fi transport's automatic Safe fallback does not apply to it.
The owner confirmed on 2026-12-05 that **0.2.0 works well through the DB9 with
a Sun SS20 at 9600 8N1**. This is the first reported external serial-peer test
for this terminal. The selected bus profile and session duration were not
reported. Fast timing, sustained traffic, other baud rates and line-error
behavior still need hardware testing.

## Speed and animation

0.1.1 connected successfully to `aardwolf.org` on the owner's CPC, but the owner
reported that the ASCII Star Wars stream at `towel.blinkenlights.nl` was very
sluggish. The conservative delay that resolved the initial HELLO failure is a
significant limit: two delays per received byte consume over 440 microseconds
before framing, CRC, firmware calls or screen drawing.

**To try Fast Wi-Fi mode:** replace `PICO4EWN.BIN`, run the existing BASIC loader, press
**F** at the menu until it says **Bus speed: Fast**, then **C** and enter
`towel.blinkenlights.nl`. No Pico firmware change is required. Use SHIFT+ESC to
return to the menu; F switches back to Safe before another connection.

Both profiles use 256-byte TCP reads instead of 64, table-based CRC checking,
and fewer keyboard/time firmware calls during a busy receive. CRC checking
remains mandatory for every frame. Cancellation/deadline checks run every 16
busy polls and on each idle poll; SHIFT+ESC is also checked every 32 drawn bytes.

Safe retains the 64-iteration delay used in 0.1.1. Fast uses 16 iterations:
roughly 225 versus 70 microseconds at 4 MHz, excluding CPC wait states. Startup
and route-control writes always use Safe timing. Fast is experimental; it has
not yet been tested on the owner's board. A local Wi-Fi transport error (128–130)
restores Safe automatically and ends the failed operation; reconnect from the
menu. The client does not replay a failed TCP read or send. Cancellation and
remote errors such as Wi-Fi down do not change the selected speed.

The [software benchmark](review/performance.json) compares 4096 ASCII bytes
against the shipped 0.1.1 binary:

| Profile | Receive speedup | Receive + drawing speedup |
| --- | --- | --- |
| 0.1.1 | 1.00× | 1.00× |
| 0.2.0 Safe | 1.39× | 1.23× |
| 0.2.0 Fast | 2.98× | 1.82× |

These are relative Z80 instruction costs, not measured CPC throughput or
animation frame rates. The model excludes firmware call bodies, interrupts,
memory contention, PIO WAIT and network delay. Screen drawing remains a
substantial cost. Real-CPC speed, Fast-mode stability and reconnect behavior
still need testing.

## Errors and recovery

### HELLO length error after a successful NETTEST

On 2026-12-05, the owner reported that 0.1.0 stopped at HELLO with error 130,
although BASIC NETTEST had shown an IP address. This is a local frame-length
failure, not evidence of failed Wi-Fi credentials or an outdated firmware image.

**0.1.1 passed the owner's CPC retest on 2026-12-05:** startup worked and the
terminal connected successfully to `aardwolf.org`. The inherited 0.2.0 release
adds speed options and an RS232 terminal. Replace `PICO4EWN.BIN` with the version linked
above, or use the updated DSK. The BASIC loader and font are
unchanged. The new terminal remains compatible with that predecessor firmware. The
startup banner now identifies the version even when HELLO fails.

Safe mode inserts a conservative delay of over 220 microseconds at 4 MHz
before every adapter I/O, including the status-to-data read pair. Unlike BASIC,
the original machine-code pair leaves little time between reads. The Pico PIO
waits for its worker to acknowledge the finish IRQ before it can accept another
cycle; a missed cycle could corrupt the received frame. The successful retest
supports this timing explanation, **without establishing the exact hardware
cause**. Pacing trades some throughput for margin and does not qualify the
firmware's bus timing.

Run `RUN"PICO4EWN"` again. If it still fails, record the error and both new lines:

```text
HELLO frame (hex): stage=03 bytes=0023 declared=001C
RX first 16 bytes: ...
```

These are illustrative values. Every value on those lines is hexadecimal.
`bytes` is the number of decoded bytes stored in the last or partial frame;
`declared` is its payload length from the header, or `----` if fewer than six
bytes arrived. A valid frame has `bytes = declared + 8`. At most the first 16
decoded bytes are printed. Dumps are restricted to startup HELLO failures.

| Stage | Length failure location |
| --- | --- |
| 00 | No length check failed; use the error code (e.g. timeout or CRC) |
| 01 | Outgoing payload exceeded 512 bytes |
| 02 | Incoming frame exceeded the 520-byte buffer |
| 03 | Received frame size disagreed with its header |
| 04 | Valid ACK carried an unexpected command data size |

### Other errors

| Reported error | Meaning |
| --- | --- |
| 4 | TCP channel no longer exists, for example after peer closure |
| 6 | Wi-Fi is down |
| 7 | DNS/TCP connection failed or timed out in the firmware |
| 8 | TCP I/O error; accepted bytes are counted before retrying an unsent tail |
| 11 | Invalid argument; during join, check that an SSID was configured |
| 128 | No matching response within 20 seconds |
| 129 | Malformed frame, SLIP escape or CRC |
| 130 | Invalid response/request length |
| 131 | Cancelled with SHIFT+ESC |

A failed or cancelled connection clears the protocol session so a late TCP
reply cannot create a stale connection in the next attempt. Remote closure,
Wi-Fi-down events, partial writes and zero-progress sends are handled without
unbounded client loops. Software timeouts cannot recover a physical stuck WAIT
line. Do not equate an emulator pass with CPC electrical qualification.

## Build and verification

Python 3 and RASM are required:

```sh
python3 software/pico4ewenterm/build.py
```

Set `RASM=/path/to/rasm` if needed. The build validates AMSDOS checksums/load
addresses and packages all three files. The BASIC loader is ASCII with CRLF
and CP/M EOF, suitable for CPC BASIC 1.0/1.1. Charset RAM is &6800–&6FFF;
code starts at &7000 and the assembler enforces an upper bound of &A600.

The tests use the sibling `1984` emulator checkout without modifying it:

```sh
python3 software/pico4ewenterm/tests/test_client.py ../1984
python3 software/pico4ewenterm/tests/test_rom.py ../1984
python3 software/pico4ewenterm/tests/bench_client.py ../1984
```

The [Z80 tests](review/client-tests.json) execute the shipped binary against
the captured PerryNet reference codec, with controlled firmware time/keyboard.
They cover all byte values, CRC/SLIP, maximum replies, events and sequence
matching, timeout/cancellation, address parsing, partial sends, Telnet and ANSI
bounds. A controlled delayed-rearm model rejects I/O less than 32 microseconds
apart: bypassing the delay reproduces error 130, while the paced driver passes
with the maximum reply size. The test also checks spacing of all I/O and the
HELLO failure dump. Tests also cover Fast pacing/fallback, profile selection,
256-byte TCP reads and receive-buffer isolation during Telnet negotiation.
Serial tests cover all eight baud commands, complete/incorrect/truncated
acknowledgements, timeouts/cancellation, all 256 byte values, bounded reception,
local echo, CR/CRLF, raw FF versus Telnet quoting, and route switching.
This injected latency is not a measurement of the board.
The [ROM tests](review/rom-tests.json) load the DSK on CPC 464/664/6128
ROMs; additional 6128 cases cover Wi-Fi retry, connection failure, missing board,
and a complete terminal negotiation/remote-close/menu/quit cycle at both speeds.
Additional serial sessions cover all three ROM families, an offline radio,
failed baud setup, raw byte input, typed output and real ROM handling of an
injected SHIFT+ESC matrix press. These use production Revision D register and
framing modules with simulated network/UART peers, not physical RS232 clocks.
There are 21 shipped-binary test groups and 13 ROM cases.
The owner previously confirmed that **0.1.1 starts and connects to
aardwolf.org on the real CPC**, with subsequent use reported as stable but slow
on the Star Wars stream. On 2026-12-05 the owner also confirmed **0.2.0 RS232
operation with a Sun SS20 at 9600 8N1**. On 2026-12-06 the owner used PICO4EWN
on the new board to connect to a remote Telnet server over Wi-Fi and to a local
Sun SPARCstation 20 over DB9 RS232. Detailed ANSI/Telnet behavior,
disconnect/reconnect, other rates and throughput still need checking.
These hardware results are owner-reported; the automated tests do not access
or flash the board.
