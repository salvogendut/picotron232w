# PICOTRON/232/W firmware and diagnostic guide

For the **RP2040 Pico or Pico W** on the PICOTRON/232/W carrier. The plain Pico
uses the RS232-only image. Wi-Fi instructions apply to the W/WH module.
Use the host connector fitted to your board. **J1, the CPC edge socket, mounts
on the back, opposite the Pico.** J4, the MX4 header, mounts on the front.
The original board had J1 on the front and prevented CPC boot. The owner
confirmed normal boot on the new board with J1 correctly fitted.
[Back assembly drawing](assembly-back.svg).

## Open the USB console

On the Linux PC, close other serial terminals and run:

```sh
minicom -D /dev/ttyACM0 -b 115200 -8 -o
```

`-o` skips modem initialization. Keep only one program connected to the port.
If reconnecting changes its name, check `ls /dev/ttyACM*` and substitute the
appropriate device.

If Minicom reports permission denied, run this in the Linux shell, then retry:

```sh
sudo setfacl -m "u:$(id -un):rw" /dev/ttyACM0
minicom -D /dev/ttyACM0 -b 115200 -8 -o
```

The permission is temporary; flashing or reconnecting can recreate the device.
Minicom itself can then run without `sudo`.

Inside Minicom, press **Ctrl+A**, release, then the indicated letter:

| Keys | Action |
| --- | --- |
| Ctrl+A, O | Open configuration. Under **Serial port setup**, select **115200 8N1**, **Hardware Flow Control: No**, **Software Flow Control: No**. Return with Enter, then Exit. |
| Ctrl+A, E | Toggle local echo. Keep it **OFF for sysinst**, which echoes input and masks passwords. Ordinary commands do not echo. |
| Ctrl+A, Q | Quit without modem reset; confirm the exit. |
| Ctrl+A, Z | Show Minicom help. |

Send these commands, pressing Enter after each:

```text
help
status
```

A blank screen on opening is normal if the startup message was sent before the
terminal connected. `status` should still respond. The USB terminal's 115200
setting does **not** choose the DB9 UART baud.
[Minicom command reference](https://sources.debian.org/src/minicom/2.10-1/man/minicom.1).

## Configure and inspect the Pico

Send `sysinst` to open the setup menu, or **`sysinst status`** to open the live
Status view directly. It shows the current transport/baud, bus state, connected
Wi-Fi AP, signal, IP/gateway/DNS and saved startup preferences. The view refreshes
every second. V opens Status from setup; B returns; Q exits.

Setup saves Wi-Fi credentials, automatic connection, power-on transport and
power-on DB9 baud. I/O ports are fixed and displayed read-only. Use an 80x24
ANSI terminal with **local echo OFF** before entering a password. See the
[complete setup guide](../../firmware/pico-w/SETUP.md).

## Flash the firmware

Choose the CPC firmware for the module fitted to the carrier.

| RP2040 module | CPC firmware |
| --- | --- |
| Pico / Pico H | [picotron232_pico_cpc.uf2](../../firmware/pico-w/dist/pico-rs232/picotron232_pico_cpc.uf2) |
| Pico W / Pico WH | [picotron232w_cpc.uf2](../../firmware/pico-w/dist/picotron232w_cpc.uf2) |

1. Turn off the CPC and disconnect the carrier from the CPC, external power
   and USB. Flash with the carrier off the CPC bus.
2. Hold **BOOTSEL** while connecting the Pico's USB cable to the PC. Release
   it when the **RPI-RP2** drive appears.
3. Copy the matching UF2 onto that drive. The Pico reboots and its onboard LED
   flashes **three times**, then goes off.
4. Reopen Minicom and send `status`. Expect **`1.0.0-rs232.1 cpc`** on a plain Pico and **`1.0.0 cpc`** on a Pico W with the release image.

The CPC image requests bus access automatically after the flashes. It arms
when the CPC clock is present, reset released and I/O idle. The
bench image for either module starts disarmed
and requires USB `arm` after each power cycle.

| Setup | Expected status |
| --- | --- |
| CPC image, carrier disconnected from CPC | `ready=1 armed=0 requested=1 fault=0` |
| CPC image, running CPC and bus successfully enabled | `ready=1 armed=1 requested=1 fault=0` |
| Bench image before `arm` | `ready=1 armed=0 requested=0 fault=0` |

A watchdog reboot (`wd_boot=1`) or fault inhibits automatic arming. Inspect the
cause before explicitly sending `arm`. `disarm` disables the data bus and
releases the board's WAIT output immediately.

The flashes confirm initialization, not a passed bus test. Carrier power LED
D5 stays on; TX/RX LEDs D6/D7 show UART activity and are normally off at idle.
USB powers the carrier even with JP3 removed. Disconnect every supply before
moving the board, changing jumpers or fitting the DB9 loopback. Do not leave
USB keeping the carrier powered when switching off the CPC. Follow the
[power and bus qualification roadmap](VALIDATION.md#roadmap-after-d1d2-arrive)
before active bus testing; a stable disarmed boot does not establish margins.

## Run the CPC diagnostic

Load **[DIAG.DSK](../../software/diagnostics/DIAG.DSK)** using the CPC's disk
emulator, or transfer it to a real disk. At the **CPC BASIC prompt**, enter:

```basic
RUN"DIAG.BAS"
```

The standalone **[DIAG.BAS](../../software/diagnostics/DIAG.BAS)** is headerless
ASCII with CRLF lines and a CP/M EOF byte. Import it as ASCII/headerless.
It loads under Locomotive BASIC 1.0 and 1.1.

| Selection | Check |
| --- | --- |
| **P** | Print identity and initial baud; set and read back 9600 and 19200; restore and verify the initial baud. |
| **L** | Run P, then transmit and receive every byte value 0–255 through DB9 loopback at 9600; restore the initial baud. |
| **D** | Print the port and command map again. |
| **S** | Read raw status; this alone cannot establish presence. |
| **Q** | Quit. |

Start with **P**. The plain Pico CPC image identifies itself as

```text
REV:D;FW:1.0.0-rs232.1;IMAGE:cpc;DATA:FBD0;CTRL:FBD1
```

A successful probe ends with:

```text
PASS: compatible serial interface RECOGNIZED at &FBD0 / &FBD1.
```

For **L**, link **DB9 pins 2 and 3 with all power off** and disconnect any
external serial device. Confirm the connector's numbered pins; front and
solder-side views are mirrored. D's DB9 pin 2 is TX output, 3 RX input and
5 ground. Success prints:

```text
PASS: 256-BYTE DB9 LOOPBACK; CPC bus + UART + RS232 path responded.
```

P/L select RS232, clear queues and temporarily change baud. Stop unrelated serial traffic;
avoid USB `rx`, `clear`, `baud` or `reset` during them. Avoid ESC, which can skip
restoration. Any restoration failure is reported.

If detection fails, check USB `status` for `armed=1 requested=1 fault=0`.
The older 0.2.0 bench image needs `arm` and has no identity command; its baud
replies are supported, but it cannot report its version over the CPC bus.
BASIC timeouts cannot recover a CPU held indefinitely in WAIT.

## CPC port reference

| Port | Decimal | Read | Write |
| --- | --- | --- | --- |
| **`&FBD0`** | **64464** | Consume one RX byte; check status first | Queue one byte to the selected stream |
| **`&FBD1`** | **64465** | `&01`: RX empty; `&FF`: RX available | Send a control command |

An undriven bus can also read `&FF`; exact command replies establish detection.
These are the canonical ports. Partial decoding creates aliases; the diagnostic
does not scan them. No expansion ROM or RSX is needed.

| Control byte written to `&FBD1` | Function |
| --- | --- |
| 1 / 3 | Clear RX / select normal byte mode |
| 10 / 11 / 12 / 13 | Set 300 / 2400 / 9600 / 19200 baud |
| 14 / 15 / 16 / 20 | Set 38400 / 57600 / 115200 / 31250 baud |
| 30 | Query current nominal baud |
| 31 | Read identity in firmware 0.3.0+ |
| 32 / 33 | Select RS232 / Wi-Fi PerryNet in 0.4.0+; clear queues and close sessions |
| 34 | ASCII mode query; avoid during a PerryNet session |

Factory cold startup uses **115200 baud, 8 data bits, no parity, 1 stop bit**,
without RTS/CTS. `sysinst` can save another power-on baud/transport; CPC reset
or control 0 still selects RS232/115200. P/L restore the speed found initially.

## Connect to Wi-Fi

Enter these in **Minicom on the PC**, not at the CPC BASIC prompt:

```text
wifi join "Your SSID" "Your password"
wifi status
```

Replace the placeholders with your **2.4 GHz WPA2-Personal** network details.
Keep both sets of quotes. SSIDs accept 1–32 printable ASCII bytes and passwords
8–63 bytes. Within quotes, escape a quote as `\"` and a backslash as `\\`.
WPA3-only, enterprise and 5 GHz-only networks are unsupported.

Joining is asynchronous; allow up to **30 seconds** for association and DHCP.
Success reports `state=connected link=3 join_error=0 radio=on`, followed by IP,
netmask, gateway, DNS and MAC. From another PC on the same LAN, run `ping` with
that reported IP. AP client isolation can prevent replies.

`wifi off` disconnects or cancels; use it before joining a different network.
For an unsecured AP, use `wifi join-open "Your SSID"` explicitly. Credentials
entered by USB join are RAM-only. PerryNet SETTINGS_SAVE explicitly persists
its own configured credentials; auto-connect at reboot defaults to ON and can
be changed in `sysinst`, which also provides a masked Wi-Fi setup screen. The firmware does not
print passwords; turn local echo and terminal capture off while typing them
if you do not want them visible or recorded on the PC.

To list nearby access points, first stop CPC serial activity, then send:

```text
disarm
wifi off
wifi scan
wifi status
```

Scanning needs the bus disarmed and the radio disconnected; it lists channel,
signal strength and SSID. Afterwards, use `arm` and verify `status` before
running CPC diagnostics again. A join can run while bus service is armed.

Wi-Fi association/DHCP and LAN ping are implemented. `wifi status` reports network
state; `status` reports mode, bus state, UART counters and faults.

## Select RS232 or Wi-Fi

Firmware **1.0.0 defaults to RS232 at power-on**, unless changed in `sysinst`.
CPC reset still selects RS232. Select the live destination from Minicom:

```text
mode wifi
mode
mode rs232
```

Or from CPC BASIC: `OUT &FBD1,33` selects PerryNet Wi-Fi;
`OUT &FBD1,32` selects DB9 RS232 (32/33 are decimal). Selection clears queues and
closes network sessions. Association and transport selection are separate.
Wi-Fi mode carries PerryNet binary frames through FBD0/FBD1; it is not an AT modem.

Run the new [NETTEST.BAS / NETTEST.DSK](../../software/nettest/README.md)
with `RUN"NETTEST"` to check HELLO, binary PING and CRC, print details/IP and
connection diagnostics, then return to RS232. If disconnected with an SSID
loaded, it offers a retry using those credentials. No AP is needed for its
protocol test. State 4 means a recorded failure; 0.4.0 does not retry it
automatically, and waiting beyond its 30-second timeout will not restart it.
The [PerryNet guide](../../firmware/pico-w/PERRYNET.md) includes the full
compatibility matrix, persistent configuration, PC USB helper and TCP echo check.
Existing clients need a CPC port driver; PCW binaries do not run unchanged.

## Test status

Firmware build/protocol/safety/PIO checks and Wi-Fi memory-safety tests passed.
The PerryNet reference/callback tests, USB-helper tests, concurrent queue test
and the **NETTEST ROM cases, including saved-network retry paths,** passed. All **12 serial diagnostic emulator cases** passed, including CPC 464/664/6128 BASIC,
loopback and failure paths. These use host-compiled protocol code, not the Pico
image or electrical timing simulation.

Earlier 0.1.0/0.2.0 USB serial tests and 0.2.0 passive Wi-Fi scans passed on the
assembled board. On **2026-11-29**, the owner confirmed **both P and L passed
on the real CPC**, including the 256-byte DB9 loopback. The exact installed
firmware identity was not included in that report.
A later 0.4.0 USB inspection confirmed Wi-Fi association/DHCP, PerryNet PING
and synchronized network time. An initial CPC-only run failed; the owner then
reported a connection and IP on NETTEST's first try there. The cause of that
intermittent failure remains open. On the new board NETTEST and DIAG passed,
and PICO4EWN connected to a remote Telnet server over Wi-Fi and a local
SPARCstation 20 over RS232. Electrical measurements remain open.
See the [validation log](../../firmware/pico-w/VALIDATION.md).

Further details: [firmware reference](../../firmware/pico-w/README.md)
and [diagnostic reference](../../software/diagnostics/README.md).
