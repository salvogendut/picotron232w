# PICOTERM MSX 1.0

An 80-column terminal for MSX2 and later, written for the
[PICOTRON/232/W MSX cartridge](../../docs/msx/README.md). It connects to
Telnet or raw TCP hosts through any TCP/IP UNAPI implementation, and works
as a terminal on a 16550 serial port such as the cartridge's DB9. ANSI and
plain ASCII work without any setup. It is the MSX counterpart of the CPC
[PICOTERM](../picoterm/README.md), with the same menus and terminal engine,
and is written for speed. Text is drawn into RAM rows, scrolling moves row
pointers, and each pass copies the changed rows to VRAM in one block.

> [!WARNING]
> **The cartridge is untested on real hardware.** The MSX cartridge and its
> firmware have never been built or run on a real MSX. Of the MSX software,
> only MSX PICOTERM's Telnet side has run on a real machine: a OneChipBook,
> through its built-in ESP-01S Wi-Fi module and UNAPI firmware. Its RS232
> side has run only in an emulator. All of it is provided as is, without
> warranty of any kind. We decline any responsibility for malfunctions, data
> loss, or damage to your MSX, the cartridge, the Pico or anything connected
> to them. Build and use them at your own risk.

Its TCP side is tested in the openMSX emulator with the openMSXnet TCP/IP
bridge, and its RS232 side in the [1983](https://github.com/salvogendut/1983)
emulator, whose PICOTRON MSX card emulates the cartridge's 16550 (see
[Build and test](#build-and-test)).

## What you need

- An **MSX2, MSX2+ or turbo R**. PICOTERM uses the V9938's 80-column
  TEXT 2 mode, so an MSX1 is refused.
- **MSX-DOS 1, MSX-DOS 2 or Nextor**, with the TPA reaching at least 9A00h
  (every standard DOS setup does).
- For TCP: a **TCP/IP UNAPI implementation**, installed before PICOTERM
  starts. On the PICOTRON cartridge that is ducasp's ESP UNAPI BIOS, in the
  card's flash or loaded as his RAM driver. Others work as well, whether they
  live in ROM, in mapped RAM or in page 3.
- For RS232: a **16550 at port 80h or 20h**, such as the cartridge's DB9 or
  the msx-ram-serial card.

## Run

Copy [PICOTERM.COM](dist/PICOTERM.COM) to your MSX disk or SD card. Add
[PICOTERM.CFG](dist/PICOTERM.CFG) only if you want to start from a settings
file. Without one, the defaults below apply. Then type:

```
PICOTERM
```

[PICOTERM.DSK](dist/PICOTERM.DSK) holds both files on a 360 KB disk that
every MSX drive reads. It is not bootable: start your DOS first, then run
PICOTERM from it.

The main menu shows what PICOTERM found:

```
 Network  ESP8266 UNAPI  network open  IP 192.168.1.40
 Serial   16550 at port 80h: found
```

| Key at the main menu | Action |
| --- | --- |
| C | Connect. Over TCP it asks for a host name or IP address, optionally `:port` (default 23, Telnet), filled in with the last host. Over RS232 it opens the serial terminal. ESC cancels a lookup or a connection attempt. |
| S | Look for the UNAPI implementation and the 16550 again, and refresh the network status |
| O | Configuration and colours |
| Q | Quit to DOS |

## Configuration

Press **O**. A letter steps a setting forward, SHIFT and the letter steps it
back. **W** saves everything to `PICOTERM.CFG` on the current drive (and
directory). **ESC** or Return goes back to the main menu. Changes you don't
save last until you quit.

| Key | Setting | Values |
| --- | --- | --- |
| M | Connect via | **TCP/IP (UNAPI)** or RS232 |
| X | Telnet protocol (TCP) | **on**, or off for raw TCP |
| A | Host / IP (TCP) | Edited in place: Return keeps it, ESC restores it. This is the host **C** connects to. |
| | Network (TCP) | The UNAPI implementation's name, network state and IP address |
| B | Speed (RS232) | 300, 1200, 2400, 4800, **9600**, 19200, 38400, 57600, 115200 baud |
| Y | Flow control (RS232) | **none**, XON/XOFF or RTS/CTS |
| U | 16550 port (RS232) | **80h** or 20h, and whether a 16550 answers there |
| | Format (RS232) | 8N1 |
| E | Emulation | **ANSI** or ASCII |
| L | Local echo | **auto** (on for Telnet unless the server echoes; off for raw TCP and RS232), on, off |
| N | Return sends | **auto** (CR+LF over TCP, CR over RS232), CR, CR+LF |
| K | BS sends | **127** or 8 |
| I | Theme | **white**, green, amber, MSX blue, paper. "custom" appears after F or G. |
| F / G | Text / background colour | The MSX colours 1–15, by number and name. The two are never set the same. |

**Flow control.** The cartridge's receive queue holds 4 KB, and each pass
of the session reads up to 4 KB of it. When a pass finds a full 4 KB
waiting, PICOTERM holds the other end: it sends XOFF (and XON
once the queue is short again), or, with RTS/CTS, it drops RTS. With
XON/XOFF, an XOFF from the other end holds your typing until its XON. With
RTS/CTS, typing waits while CTS is off.

### PICOTERM.CFG

The file is plain text, one `KEY=value` per line with CR+LF line endings, no
spaces. You can edit it on a PC. Keys may come in any order and in either
case, and lines that start with `;` or `#` are ignored. Out-of-range values
fall back to the defaults.

```
EMUL=0      0 ANSI, 1 ASCII
ECHO=0      0 auto, 1 on, 2 off
RETURN=0    0 auto, 1 CR, 2 CR+LF
DEL=0       BS key: 0 sends 127, 1 sends 8
BAUD=4      0 300, 1 1200, 2 2400, 3 4800, 4 9600, 5 19200, 6 38400, 7 57600, 8 115200
THEME=0     0 white, 1 green, 2 amber, 3 MSX blue, 4 paper, 5 custom (PEN/PAPER)
TELNET=1    1 Telnet, 0 raw TCP
PEN=15      text colour 1-15 (MSX colour numbers, as COLOR)
PAPER=1     background colour 1-15
LINK=0      0 TCP/IP UNAPI, 1 RS232
FLOW=0      0 none, 1 XON/XOFF, 2 RTS/CTS
PORT=0      16550 at 0: 80h, 1: 20h
HOST=       host[:port]
```

(The descriptions above are for reading only. A real file has just
`KEY=value`.) A preset theme brings its own colours; PEN and PAPER are used
only with THEME=5. PICOTERM reads and writes the file through the DOS FCB
functions, so it works the same under MSX-DOS 1 and 2.

## In a session

| Key | Sends / does |
| --- | --- |
| F1 or SELECT | Session bar: **D** hang up (or leave RS232), **E** echo, **N** Return, **B** BS, **M** ANSI/ASCII, F1/ESC back |
| ESC | Escape (27) |
| Cursor keys | `ESC [ A`–`D`, or `ESC O A`–`D` in application cursor mode |
| SHIFT + cursor up / down / left / right | Page Up `ESC[5~`, Page Down `ESC[6~`, Home `ESC[H`, End `ESC[F` |
| HOME / SHIFT+HOME | Home `ESC[H` / End `ESC[F` |
| INS / DEL | Insert `ESC[2~` / Delete `ESC[3~` |
| BS | 127, or 8 (setting K) |
| CTRL+letter | The control character |

GRAPH and CODE characters are not sent. CTRL+STOP does nothing; leave
through the session bar. When the host closes the connection or the link
fails, PICOTERM says why, and a key then returns to the menu.

## Terminal emulation

The screen is 80 × 25, with a status bar below it. Telnet negotiates ECHO,
SUPPRESS GO AHEAD, TERMINAL-TYPE (`ANSI`, or `DUMB` in ASCII mode) and window
size 80 × 25, and refuses other options. ANSI mode handles the same sequences
as the [CPC version](../picoterm/README.md#terminal-emulation):
- cursor movement;
- save and restore;
- erasing and editing;
- scroll regions and the DEC modes;
- DEC line drawing and CP437 128–255 for ANSI art;
- DSR/CPR and DA replies.

TEXT 2 has one extra colour pair, the blink colours. PICOTERM shows them all
the time and uses them for highlight: text and background swapped. SGR
reverse, and a light background (green, yellow, cyan, white), show as
highlight. Other colours, bold, underline and blink are ignored. The cursor
is a highlighted cell.

The ASCII characters come from your MSX's own character ROM, so they look as
they do in BASIC. A Japanese ROM's yen sign at 5Ch is replaced by a
backslash. Codes 128–255 are PICOTERM's CP437 glyphs
([tools/font6.py](tools/font6.py), drawn for the 6-pixel TEXT 2 cell, with
box lines that join across cells).

## Speed

These figures come from openMSX, emulating a Philips NMS 8250 at 50 Hz with
Nextor and openMSXnet's UNAPINET. A scripted Telnet host sends 1,000 lines
of 79 characters (81,012 bytes), which scroll the whole screen. PICOTERM
renders them at about **18,500 bytes per second**: faster than a
115200-baud line delivers text (11,520 bytes per second). The UNAPI driver's
own copying takes about 30% of that time; PICOTERM's drawing loop takes
about the same. [Last test results](review/openmsx-tests.json).

Over RS232, 1983's PICOTRON MSX card on the same machine delivers 1,000
lines of 75 bytes at 115200 baud to PICOTERM at the line's own rate
(11,396 bytes per second, against 11,520 at most), without losing a byte,
with RTS/CTS or with no flow control. A real 16550 and the cartridge's ESP
UNAPI BIOS have not been measured.

## Build and test

```sh
python3 build.py      # needs RASM; set RASM=/path/to/rasm if not on PATH
python3 tests/test_openmsx.py /path/to/openmsxnet /path/to/dos [--wrap "distrobox enter BOX --"]
```

`build.py` does the following:
- Generates the CP437 glyphs ([tools/font6.py](tools/font6.py); `--preview
  PATH [ROM]` draws a contact sheet).
- Assembles [src/picoterm.s](src/picoterm.s) and checks the entry point,
  memory bounds and buffer alignment.
- Writes the default settings file (CR+LF) from the defaults in the binary,
  with the keys the program parses.
- Packs the DSK.

The tests run headless in an [openMSXnet](https://github.com/antxiko/openMSXnet)
build. The NMS 8250 and Nextor 2.1 SunriseIDE system ROMs must be where
openMSX finds them. The DOS folder holds `NEXTOR.SYS`, `COMMAND2.COM` and
`UNAPINET.COM`. Each run boots Nextor from a host folder holding
`PICOTERM.COM`, types at the emulated keyboard, and decodes the screen from
VRAM: the name table, and the blink table that holds the highlight. Scripted
Telnet and raw TCP hosts run on localhost. The cases cover:
- menus without a network and without a 16550;
- configuration, colours, settings saved, reloaded, and quitting to DOS;
- UNAPI discovery, Telnet negotiation, keys and echo;
- an ANSI screen-operations page;
- scrolling and the speed flood;
- the session bar, a host closing, a refused connection, and raw TCP.

openMSX has no 16550, so those tests do not cover RS232. The RS232 path
was tested by hand in [1983](https://github.com/salvogendut/1983) with
`--picotron`, a scripted host on its PTY (`/tmp/1983-picotron`) and
`LINK=1` in PICOTERM.CFG: the 16550 found at 80h and at 20h, keys and
echo, an ANSI page with a cursor-position report, and the speed flood
with RTS/CTS and with no flow control. XON/XOFF has not been tested.

| Address | Use |
| --- | --- |
| 0100h–4FFFh | Program (about 13 KB now) |
| 5000h–67FFh | Character classes, 25 RAM rows and the status bar, row pointers, the font |
| 8000h–97FFh | Receive buffer (4 KB), transmit buffer, host name, TCP parameters, FCB, settings text. Everything an UNAPI implementation reads or writes is in page 2. |

## Licence

BSD-3-Clause, as the rest of this repository ([LICENSE.md](../../LICENSE.md)).
PICOTERM MSX is original work. It reads the MSX's character ROM at run time
and distributes none of it.
