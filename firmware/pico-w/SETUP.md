# PICOTRON/232/W USB setup and status — firmware 1.0.0

`sysinst` runs on the Pico W itself. Use it to save Wi-Fi credentials,
automatic connection, the power-on RS232/Wi-Fi selection and the power-on
DB9 baud. **V opens a live Status view**, showing the connected AP and IP
alongside the current and saved configuration. No PC helper is required.

## Open setup

Flash [picotron232w_cpc.uf2](dist/picotron232w_cpc.uf2) for the CPC, or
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
| **4** | Toggle power-on CPC transport: RS232/DB9 or Wi-Fi/PerryNet |
| **5** | Choose power-on DB9 baud: 300, 2400, 9600, 19200, 31250, 38400, 57600 or 115200 |
| **O** | Explicitly clear the password for an open network; confirm Y |
| **F** | Clear SSID and password in the draft; confirm Y, then Save to persist |
| **S** | Save the draft to Pico flash and verify it |
| **J** | Join the saved Wi-Fi network now; closes existing network sessions |
| **V** | Open the live Status view |
| **R** | Reload saved settings and discard draft edits |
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
