# PICOTRON/232/W USB setup and status — firmware 1.0.0

`sysinst` runs on the Pico W itself. Use it to save Wi-Fi credentials,
automatic connection, the power-on RS232/Wi-Fi selection and the power-on
DB9 baud. **V opens a live Status view**, showing the connected AP and IP
alongside the current and saved configuration. No PC helper is required.

On a **plain RP2040 Pico / Pico H**, `sysinst` configures the DB9 startup baud.
**5** selects the rate, **S** saves, **V** shows live serial and CPC bus status,
and **D** resets the serial settings with confirmation. Wi-Fi and bridge
controls are available on the W/WH firmware. [Plain Pico downloads and flashing](README.md#plain-pico-rs232).

## Open setup

For a Pico W, flash [picotron232w_cpc.uf2](dist/picotron232w_cpc.uf2) for the CPC, or
[picotron232w_bench.uf2](dist/picotron232w_bench.uf2) for a disarmed bench setup, following
the [flashing guide](../../docs/hardware/BRINGUP-GUIDE.md#flash-the-firmware).
Both images contain the same setup UI. Existing 0.4.0 Wi-Fi settings survive
an ordinary UF2 upgrade; do not erase the entire flash.

Connect the Pico's **native USB socket** to the PC, then run:

```sh
minicom -D /dev/ttyACM0 -b 115200 -8 -o
```

The native Pico USB console normally appears as `/dev/ttyACM0`, rather than
`/dev/ttyUSB0`. Substitute its actual device name if different. This console
is separate from DB9 and the GP0/GP1 serial pins; a USB-to-RS232 adapter on
DB9 carries the CPC's serial data, not setup commands.

In Minicom, **Ctrl+A, O → Serial port setup**: hardware and software flow
control **No**. Use an ANSI/VT100 terminal of at least **80 columns × 24 rows**.
Turn **local echo OFF** with Ctrl+A, E before entering setup. The UI echoes
input itself and masks passwords; terminal-side local echo would display
the actual keys. Keep terminal capture off when entering credentials.

Type this and press Enter (the command itself may be invisible):

```text
sysinst
```

For an immediate view of the current configuration instead:

```text
sysinst status
```

If access is denied, close Minicom, run
`sudo setfacl -m "u:$(id -un):rw" /dev/ttyACM0` and reopen it.
This temporary permission must be repeated if flashing/reconnecting recreates
the device. Only one terminal/helper should have the port open.

## Configure and save

Menu choices are single keys, case-insensitive, **without Enter**. Text fields
end with Enter. Backspace edits, Ctrl+U clears the input, Ctrl+C cancels the
field, and an empty entry retains its previous value. Ctrl+L redraws the menu.

| Key | Setting or action |
| --- | --- |
| **1** | Wi-Fi SSID: 1–32 printable ASCII characters; spaces, quotes and backslashes are literal |
| **2** | WPA2-Personal password: 8–63 printable characters, shown as `*`; an empty entry keeps the current password |
| **3** | Toggle automatic Wi-Fi connection at Pico startup and PerryNet service reset |
| **4** | Cycle the power-on mode through RS232/DB9, Wi-Fi/PerryNet and, on bridge firmware, TCP/RS232 bridge |
| **5** | Choose power-on DB9 baud: 300, 2400, 9600, 19200, 31250, 38400, 57600 or 115200 |
| **6** (bridge development build) | Set the TCP listening port (1–65535, default 2323) |
| **7** (bridge development build) | Toggle **Start bridge at boot**. ON selects the bridge. OFF selects RS232. Press **S** to save. |
| **O** | Explicitly clear the password for an open network; confirm Y |
| **F** | Clear SSID and password in the draft; confirm Y, then Save to persist |
| **S** | Save the draft to Pico flash and verify it |
| **J** | Join the saved Wi-Fi network now; closes existing network sessions |
| **V** | Open the live Status view |
| **R** | Reload saved settings and discard draft edits |
| **D** (bridge development build) | Restore factory defaults and restart the Pico. Confirm with **Y**, or cancel with **N**, Enter or Ctrl+C. |
| **Q** | Exit to the USB console; asks before discarding unsaved changes |

For a new Wi-Fi configuration: **1**, enter SSID; **2**, enter password;
**S** to save; **J** to join; **V** to inspect the connection. For an open AP,
use **O** instead of entering a password. Association/DHCP can take up to
30 seconds. A failed attempt requires an explicit retry with J; automatic
connection means one attempt per startup, not continuous retries.

Edits remain a draft until S succeeds. Saving does not interrupt the active
connection, change the live serial baud or select a different CPC stream.
Power-on settings apply at the next Pico restart. To use newly saved Wi-Fi
credentials immediately, select J. Leaving setup or disconnecting USB wipes
unsaved input; saved settings remain on the Pico.

### Restore factory defaults

In the bridge development build, press **D** in the main setup menu, then **Y**.
The Pico restarts, drops active sessions and clears the saved Wi-Fi credentials
and draft edits. The DB9 returns to **RS232 at 115200 baud, 8N1**, the bridge
is off, its port returns to **2323**, and PerryNet's virtual UART returns to
**9600 baud**. Wi-Fi auto-connect returns to ON with an empty SSID.

Reconnect Minicom after USB reappears and open `sysinst` to see the reset
result. The CPC bus starts disarmed after this software reboot. The reset
works even when the save area is full. At startup the firmware writes and
verifies a defaults record before erasing the sector holding the old settings.

## Status view

**V** from setup, or `sysinst status` from the USB prompt, displays:

- Firmware version/image; current CPC transport and DB9 nominal, actual and
  pending baud; bus arming/request/fault state and fixed I/O addresses.
- Wi-Fi state, radio/link status, **connected AP SSID**, signal strength and
  AP BSSID; IPv4 address, netmask, gateway, DNS and Pico Wi-Fi MAC.
- Saved power-on transport and baud, saved SSID, auto-connect preference and
  password-present indicator. The password itself is never displayed.

The view refreshes every second. **B** returns to setup, **R** refreshes now,
and **Q** exits. It is read-only and preserves any pending setup edits.
The connected AP name comes from the active join, not from saved credentials:
for example, a temporary `wifi join` can connect to a different AP from the
one configured for the next startup. While joining, the name is labelled
**Join target**. With the radio off, the AP and IP are absent.

The ordinary USB `status` and `wifi status` commands remain available after
quitting, with their existing script-compatible text output. The console does
not echo ordinary command input; setup handles its own echo.

## Wi-Fi to RS232 bridge (development build)

For a first bench test, flash the [bridge bench UF2](dist/bridge-dev/picotron232w_bench.uf2).
The [bridge CPC UF2](dist/bridge-dev/picotron232w_cpc.uf2) also supports CPC
auto-arming outside bridge mode. Both report `1.0.0-bridge-dev.4` and keep the
CPC bus disarmed while the bridge owns the DB9.

The setup and Status screens use ASCII borders and ANSI cursor positioning.
Press the character in brackets to select an action. Prompts and password
entry appear below the actions. Live readings refresh in place.

To rebuild these images, set the SDK and toolchain paths from the
[development guide](../../DEVELOPMENT.md) and run `python3 firmware/pico-w/build.py`
from the repository root. The resulting UF2 files are in `firmware/pico-w/build/`.

1. In `sysinst`, set the Wi-Fi credentials with **1** and **2**. Choose the
   DB9 baud with **5** (for example **3** for 9600). The format is 8N1 with
   hardware and software flow control off.
2. Press **6**, enter a TCP port from **1 to 65535**, and press Enter. The
   default is **2323**. Press **S** to save. **J** joins the saved network.
3. Press **B** in the setup menu to enable the bridge immediately. **V** shows
   the active listener address and port, peer, applied baud and traffic/error
   counts. The TCP listener becomes available after DHCP supplies an address.
4. From a computer on the same LAN, open a **raw TCP** connection. For example,
   if Status shows `192.168.1.42:5000`, run `nc 192.168.1.42 5000`. In PuTTY,
   choose **Raw**, enter the IP under **Host Name** and **5000** under **Port**.
   The bridge forwards all byte values, including NUL and FF. Use a trusted
   LAN because anyone who can reach the port can access the serial device and
   the traffic is unencrypted.
5. To stop the service, press **B** from Status to return to setup, then **B**
   in setup to disable the bridge. This closes the listener and current client.
   Disabling returns DB9 to RS232 at the bridge baud and leaves the CPC bus
   disarmed. Use the USB `arm` command to request CPC service again.

**B controls the running service.** To start the bridge after every power cycle,
set **[7] Start bridge at boot** to **ON**. Enter your Wi-Fi credentials, make
sure **[3] Auto-connect Wi-Fi** is **ON**, and press **S**. **V** then shows **Saved power-on:
TCP / RS232 bridge**. To disable bridge startup, set **7** to **OFF** and save
for RS232 startup, or choose PerryNet with **4** and save.
Earlier bridge builds offer the same boot setting by cycling **4**.
A live toggle survives closing setup and unplugging the USB console while the
board remains powered. Saved baud and port changes take effect the next time
the bridge is enabled. To move a running listener, disable it, save the new
port, and enable it again.

### Connection and queue behavior

The first TCP client gets exclusive use of DB9. Further connections are
rejected while that client is active. Enabling the bridge ends any CPC
PerryNet sessions, clears queued data, disables the CPC data outputs and
releases WAIT. The bridge services the UART independently of CPC clock and
reset. With no client, incoming serial bytes are discarded.

Each direction has a 4096-byte queue. The TCP receive window advances as the
Pico hands bytes to the UART. If the network client stops reading, serial input
can fill its queue. Further input increments **RX dropped**. **UART errors**
counts hardware receive errors, including overruns. The byte counters track
TCP receive credit and bytes copied to the TCP send buffer.

When a client sends FIN, the Pico drains its queued writes through the UART
and forwards queued serial output, allowing a stalled reader five seconds
after the UART drains. A reset connection, Wi-Fi loss or manual disable
discards pending bytes. Each new client starts with empty queues. With
auto-connect enabled, the bridge retries saved credentials after link failure
and reopens its port after DHCP. USB `wifi off` suspends retries until **J**
or a fresh bridge enable. Recheck the address in **V** if DHCP assigns a new IP.

### Standalone bench wiring

With power disconnected, leave the CPC connectors disconnected and JP3 open.
Check D2 is fitted with its cathode toward Pico VSYS. Connect the serial device
to DB9 (board pin 2 TX, pin 3 RX, pin 5 ground). For the first loopback test,
link DB9 pins 2 and 3 in place of the device. Configure and save startup over
USB first. For the barrel-only test, disconnect USB and power J5 from a
regulated **5 V, centre-positive, 5.5/2.1 mm** supply.

The host tests exercise Wi-Fi loss and recovery with a radio model. A separate
test connects through the pinned lwIP IPv4 stack, stalls a simulated UART
and checks three 16 KiB transfers in each direction on a custom port.
Physical DB9 loopback through TCP, the Sun SS20, and
barrel-only cold starts, current and rail stability still need bench validation.

## Fixed settings and compatibility

**I/O ports are read-only:** `&FBD0` (64464) data and `&FBD1` (64465)
control/status. The board decodes A5=0, A10=0, with A0 selecting the register;
other address bits are ignored. Thus `&FBD8` aliases data and `&FBDD` aliases
control. Arbitrary port relocation needs a different address-decoding design.
The UI does not offer a port setting that the board cannot implement.

DB9 uses **8N1 with no hardware/software flow control**. Wi-Fi uses 2.4 GHz
WPA2-Personal or an explicitly selected open network, with IPv4 DHCP. Static
IP, WPA3-only/enterprise authentication and parity/flow-control changes are
not offered. The USB terminal baud does not change the DB9 baud. PerryNet's
virtual UART setting is also separate from the DB9 UART.

Factory defaults and migrated 0.4.0 settings use **RS232 at 115200**, with
Wi-Fi auto-connect enabled if an SSID is saved. Auto-connect is independent
of the selected CPC stream: Wi-Fi may connect while RS232 is selected.
An explicit J, PerryNet WIFI_JOIN or NETTEST retry still works when automatic
connection is disabled.

The CPC's `/RESET`, control 0 and USB `reset` continue to select **RS232 at
115200** for USIfAC compatibility. They do not reapply the new power-on
preferences. PICO4EWEN and the BASIC tests also select their own transport/baud.
The CPC image still requests bus arming automatically; the bench image still
needs `arm`. Setup does not change that policy or alter the bus pins.

## Persistence and validation

Settings use the existing two-sector flash journal, outside the UF2 image.
The settings extension inherited from 0.5.0 shares its CRC and retains the
0.4.0 credential format.
Older firmware can read the credentials; saving from 0.4.0 drops the new
startup preferences. PerryNet SETTINGS_SAVE on 1.0.0 preserves them.
Credentials are plaintext in device flash and are not an encrypted vault.

There are **16 save attempts per boot**. If the area fills, restart the Pico,
re-enter the unsaved edits and save again. A failed/full save is reported and
keeps the draft in the UI. A power interruption recovers a complete valid
record; it may be the previous record or the new one if its CRC was written.
There are no runtime sector erases. Repeated S with no edits does not write.

Software tests cover the menu, masking, status/SSID distinction, input limits,
cancel/disconnect cleanup, migration, failed saves, every torn-write byte
boundary, startup Wi-Fi routing and the existing serial/PerryNet/bus models.
**This UI and firmware 1.0.0 still need a real-Pico check.** See
[validation](VALIDATION.md) and the
[hardware roadmap](../../docs/hardware/VALIDATION.md#sysinst-setup-and-status--2026-12-05).
