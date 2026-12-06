# PICOTRON/232/W 1.0.0: RS232 selection and PerryNet v1

This firmware adds a **software selector** and a Pico W implementation of the
PerryNet v1 Wi-Fi API. Use [picotron232w_cpc.uf2](dist/picotron232w_cpc.uf2) for automatic CPC
bus arming, or [picotron232w_bench.uf2](dist/picotron232w_bench.uf2) for a disarmed USB bench.
Both default to **RS232 mode**; [sysinst](SETUP.md) can save a different power-on
transport/baud and auto-connect preference. Both retain the three startup flashes and use
the existing PICOTRON/232/W wiring. Nothing in this update changes a PCB or an older
revision. The 0.4.0 images have software tests. A USB-connected session passed Wi-Fi
association/DHCP, PerryNet PING and network-time synchronization. An initial
CPC-only run failed; the owner later reported a connection and IP on NETTEST's
first try there. The earlier failure remains unexplained.
The owner subsequently connected to a remote Telnet server with PICO4EWN on the
new board. Sustained traffic remains to be measured.

## Select the byte stream

| Operation | USB console | CPC BASIC |
| --- | --- | --- |
| RS232 / DB9 | `mode rs232` | `OUT &FBD1,32` |
| Wi-Fi / PerryNet | `mode wifi` | `OUT &FBD1,33` |
| Report current selection | `mode` or `status` | Control 34 returns an ASCII mode reply; see restriction below |

The numbers 32/33/34 are **decimal** (`&20`/`&21`/`&22`). The register addresses
are hexadecimal: **data `&FBD0` = 64464**, **control/status `&FBD1` = 64465**.
Read status before each data read: 1 means empty, 255 means data available.

A selection command, even selecting the same mode again, clears queues and
partial frames and closes existing network channels/listeners. Entering Wi-Fi
produces a framed PerryNet READY event. There is no ASCII selection reply in the
CPC stream. USB prints its own confirmation. Selecting RS232 does not disconnect
Wi-Fi or erase its credentials; `wifi off`/WIFI_DISCONNECT disconnect the radio.
CPC reset or control 0 restores RS232 and 115200 baud.

RS232 mode passes bytes to/from DB9. In Wi-Fi mode, CPC bytes go to the internal
PerryNet parser, DB9 TX is held idle and physical UART RX is discarded. DB9
activity LEDs are not Wi-Fi traffic indicators. The USB console stays a **text
console**, not a raw PerryNet serial port. Never let a CPC client and USB `rx` or
the USB helper consume the same stream concurrently.

Control 34 returns `\r\nMODE:RS232\r\n` or
`\r\nMODE:WIFI;PROTO:PERRYNET:1\r\n`. Like baud/identity/clear controls, it is a
stream-control operation, **not an out-of-band query**. Do not issue ASCII
control queries, baud changes or RX clear during a PerryNet session: they can
interrupt a frame. Use USB `mode`/`status` to inspect a running session.

## First checks on the CPC

For a terminal client using these ports directly, see
[usi4ewenterm](../../software/pico4ewenterm/README.md). It adapts Ewenterm for
PICOTRON/232/W and supplies a BASIC loader/disk image, saved-network retry and
Telnet/ANSI support. It works with 0.4.0 without a firmware update.

1. Flash with the carrier disconnected from the CPC, as described in the
   [bring-up guide](../../docs/hardware/BRINGUP-GUIDE.md). With power off, reconnect through the fitted MX4
   header or back-mounted J1 edge socket. Check USB `status`: version 1.0.0, `fault=0`, `wd_boot=0`,
   and `armed=1` once the CPC is running.
2. Run the existing [DIAG.BAS / DIAG.DSK](../../software/diagnostics/README.md)
   P test, and L if the DB9 loopback is fitted. The updated diagnostic selects
   RS232 before testing. Your earlier hardware passes remain recorded separately.
3. Run [NETTEST.BAS / NETTEST.DSK](../../software/nettest/README.md):
   `RUN"NETTEST"`. No AP or DB9 loopback is required for HELLO/PING. It prints
   PerryNet version/name, maximum payload, channel counts, connection state and
   IPv4 address, loaded network and connection counters. If disconnected, it
   offers a retry using the loaded credentials before returning to RS232.
4. In Minicom, `wifi join "SSID" "PASSWORD"`, then `wifi status`. After DHCP,
   run NETTEST again. For CPC-only debugging, use NETTEST's optional retry
   before changing power or location. A HELLO/PING pass proves the CPC-to-parser path, not an
   Internet or TCP transfer. Use a local TCP echo server for the next test.
5. Check current/rails/temperature and USB fault/drop counters during sustained
   CPC/network traffic, reset and reconnect. The firmware has not established
   physical timing or power margins.

Minicom: `minicom -D /dev/ttyACM0 -b 115200 -8 -o`, hardware/software flow control
**No**. Close it before using the helper below.

## PC helper over the existing USB console

Requires Python 3 and `pyserial`. Run from the repository root. Stop any CPC
program using the adapter: each invocation selects a fresh Wi-Fi session and
therefore closes previous sockets. It does not arm, reboot or flash the board.

```sh
python3 firmware/pico-w/tools/perrynet_usb.py probe
python3 firmware/pico-w/tools/perrynet_usb.py configure --ssid "Your SSID" --save
python3 firmware/pico-w/tools/perrynet_usb.py status
python3 firmware/pico-w/tools/perrynet_usb.py dns example.com
python3 firmware/pico-w/tools/perrynet_usb.py time
python3 firmware/pico-w/tools/perrynet_usb.py tcp-echo 192.168.1.10 7777
python3 firmware/pico-w/tools/perrynet_usb.py rs232
```

`configure` prompts for the password without echo; omit `--save` for RAM-only
settings, or add `--open` for an open AP. It starts connection and waits for DHCP.
Use `--port /dev/ttyACM1` **before** the subcommand if Linux chose another port.
`probe` checks all 256 byte values through PING. `tcp-echo` requires an actual
TCP echo server at the specified LAN address/port; it opens a pull-mode channel,
sends data, compares the echo and closes the channel. The helper leaves Wi-Fi
selected unless asked for `rs232`. It validates every frame CRC and ACK.
The helper's wire/USB adapter is tested with the production host harness.
Its status/configuration-query and PING path also ran on the actual USB
console; TCP echo and concurrent CPC transfers remain hardware checks.

## Compatibility and bounded resources

The target is the owner's `../PerryNet` working tree, base commit
`34621682887c3cc08b527f756176d5fbb5d18346`, including its local UART recovery
changes. [Provenance/hashes](compat/perrynet/provenance.json), the captured
[protocol specification](compat/perrynet/protocol-v1.md) and unchanged
[reference codec](compat/perrynet/reference.py) are included. The sibling
checkout was read only. Earlier ESP8266 profiles remain unchanged.

Wire format: SLIP (`C0`, `DB DC`, `DB DD`), version/opcode/sequence/channel,
little-endian payload length, payload, CRC-16/CCITT-FALSE (initial FFFF).
Maximum payload 512 bytes; ACK's status leaves 511 data bytes. Sequence 0 is
reserved for events. HELLO advertises eight TCP/UDP channels, two listeners
(80/81 hex), features 7F hex, version 0.4, name `PerryNet Pico W` with terminal NUL.

| API | Implementation / relevant limits |
| --- | --- |
| HELLO, PING, ACK/errors | v1 framing, sequence/channel echo, binary-safe escaping and CRC |
| WIFI_GET/SET/CONNECT/DISCONNECT/STATUS | 2.4 GHz station, WPA2-Personal/open, DHCP; no password readback; SET changes RAM, CONNECT starts asynchronously |
| SETTINGS_SAVE | Explicit flash persistence; saved credentials reconnect when auto-connect is enabled; saved startup preferences are preserved |
| WIFI_DIAG | 77-byte layout; ESP-specific PHY/sleep/channel/reason and DHCP-timeout fields are zero/unavailable. Counters track observed Pico joins, IP-up and disconnects, not raw ESP radio events |
| DNS_RESOLVE | Asynchronous IPv4; timeout/failure ACK; stale callbacks rejected after reset |
| TCP_OPEN/SEND/CLOSE | Nagle flag, partial-send count and error status; one DNS/connect command in flight (others get BUSY), 15-second deadline |
| TCP_RECV / TCP_DATA | Pull mode supported; up to 511 bytes per pull, default 32. Push mode sends up to 32 bytes every 120 ms per channel |
| TCP_LISTEN/LISTEN_CLOSE | Two listeners; accepted peers consume the shared eight-channel pool and generate TCP_ACCEPT; no TLS |
| UDP_OPEN/SEND/CLOSE / UDP_DATA | IPv4, ephemeral or chosen local port; received datagrams truncated to 256 bytes as in the target; one queued datagram per channel, overflow produces UDP_ERROR |
| TIME_GET | Valid flag, UTC seconds and uptime. NTP uses pool.ntp.org; invalid until a matching server reply. Source/port, originate cookie, mode and stratum checked. Retry each minute, hourly after success |
| UART_GET/SET | **Virtual PerryNet link settings**, independent of DB9 baud. Supported target rates; 100 ms apply window, 5-second unsaved-rate confirmation/fallback; RTS/CTS gets UNSUPPORTED. Boot starts logical 9600 as in target |
| RESET_DEVICE | ACK, reset the PerryNet service/radio, reload saved settings, READY; does not reboot the CPC bus controller |

This is a protocol-compatible backend with the listed platform adaptations,
not an ESP8266 binary or AT-command modem. Existing PerryNet clients must use a
**CPC FBD0/FBD1 transport driver** instead of their PCW UART driver. An unchanged
PCW program/ROM will not become CPC-compatible by flashing this image.

Host software should keep one request outstanding, use bounded payloads and
continuously drain events/data. TCP buffers apply receive-window backpressure;
no frame is published partially to the cross-core queue. CPC queues are 4096
bytes in each direction, plus 4096-byte cross-core queues. Legacy CPC status
has no TX-space field: unpaced traffic can still overflow the CPC transmit
queue. Consult USB `status` drop counters; use pull TCP when the CPC is slow.

Settings are plaintext in the last 8 KiB of the Pico's 2 MiB flash. The old valid
sector is retained while the spare is erased **before bus/core-1 startup**.
Each runtime save programs one pre-erased 256-byte page and verifies its CRC;
no runtime sector erase or multicore lockout occurs. There are **16 save attempts
per boot**, then SETTINGS_SAVE returns BUSY until restart. Both-core executable
code/normal constants live in SRAM; core 1 also monitors WAIT/OE while core 0
masks interrupts for page programming. Interrupted writes recover the last valid
record. The supplied UF2 excludes this journal, so reflashing normally retains
settings. To clear credentials, use `sysinst` F then S, or send WIFI_SET with two zero
lengths and SETTINGS_SAVE (no automatic erase is implied by an upgrade).
The [setup guide](SETUP.md) describes the backward-compatible 1.0.0 settings extension.

The test suite covers framing/resynchronization, bad lengths/CRCs, rapid route
changes, full queues, settings power-loss recovery, UART recovery, delayed and
stale DNS, TCP pull/push/FIN/error/accept, UDP capacity/overflow, NTP validation
and concurrent cross-core ring transfer. Callback tests substitute the radio
and lwIP I/O: they do not prove real RF, TCP interoperability or CPC timing.
