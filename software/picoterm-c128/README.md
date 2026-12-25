# PICOTERM-128 1.0

An 80-column terminal for the Commodore 128 in CP/M mode, written for the
[PICOTRON/232/W C128 cartridge](../../docs/c128/README.md). It connects to
Telnet or raw TCP hosts through the cartridge's Wi-Fi modem, and works as a
terminal on the cartridge's DB9. ANSI and plain ASCII work without any
setup. It is the C128 counterpart of the CPC [PICOTERM](../picoterm/README.md)
and [MSX PICOTERM](../picoterm-msx/README.md), with the same menus and
terminal engine. It runs on the C128's Z80 and draws on the VDC 80-column
display.

> [!WARNING]
> **Untested on real hardware.** The C128 cartridge, its firmware and
> PICOTERM-128 have never been built or run on a real C128. PICOTERM-128 has
> run only in the [1986](https://github.com/salvogendut/1986) emulator,
> whose PICOTRON/232/W card models the cartridge. All of it is provided as
> is, without warranty of any kind. We decline any responsibility for
> malfunctions, data loss, or damage to your C128, the cartridge, the Pico
> or anything connected to them. Build and use them at your own risk.

## What you need

- A **C128, C128D or C128DCR** with an 80-column (RGBI) monitor. A 16 KB or
  64 KB VDC both work.
- The C128's **CP/M 3.0** system disk. PICOTERM-128 is a CP/M program; it
  checks for CP/M 3 and the 80-column display.
- The **PICOTRON/232/W C128 cartridge** at $DE00 (or $DF00).
- For TCP: a **Pico W or Pico 2 W** on the cartridge, joined to your Wi-Fi
  network (see the [firmware README](../../firmware/c128/README.md)).

PICOTERM-128 polls the 6551 with interrupts off. It relies on the card's
receive queue (4 KB from the DB9, 8 KB from the modem): the card hands over
the next byte only after the C128 has read the last, so nothing is lost
while the screen is being drawn. A genuine SwiftLink or Turbo232 has no such
queue and loses bytes with PICOTERM-128; use a terminal written for those.

## Run

[PICOTERM.D64](dist/PICOTERM.D64) is a CP/M data disk in the C128's 1541
format, which the 1541, 1570 and 1571 drives read. It holds
[PICOTERM.COM](dist/PICOTERM.COM) and the default
[PICOTERM.CFG](dist/PICOTERM.CFG). It is not bootable: boot the CP/M system
disk first, put PICOTERM.D64 in a second drive (unit 9), and type:

```
B:PICOTERM
```

With one drive, copy PICOTERM.COM (and PICOTERM.CFG if you like) to a CP/M
disk with PIP, for example through drive E:, the C128's disk-swapping
drive. PICOTERM.CFG is optional; without it, the defaults below apply.
PICOTERM-128 reads and writes PICOTERM.CFG on the drive it was loaded from.

The main menu shows what PICOTERM found:

```
  Card     PICOTRON/232/W at DE00h: found
  Wi-Fi    WIFI UP "HOME" IP 192.168.1.40
```

| Key at the main menu | Action |
| --- | --- |
| C | Connect. Over the Wi-Fi modem it asks for a host name or IP address, optionally `:port` (default 23, Telnet), filled in with the last host. Over RS232 it opens the serial terminal. ESC cancels a connection attempt. |
| S | Look for the card again and refresh the Wi-Fi status |
| O | Configuration and colours |
| Q | Quit to CP/M. The CP/M screen, its colours, its cursor and its character set come back as they were. |

## Configuration

Press **O**. A letter steps a setting forward, SHIFT and the letter steps it
back. **W** saves everything to `PICOTERM.CFG`. **ESC** or Return goes back
to the main menu. Changes you don't save last until you quit.

| Key | Setting | Values |
| --- | --- | --- |
| M | Connect via | **Wi-Fi modem** or RS232 (DB9) |
| U | Card at | **DE00h** or DF00h (jumper JP2 on the card), and whether it answers |
| X | Telnet protocol (modem) | **on**, or off for raw TCP |
| A | Host / IP (modem) | Edited in place: Return keeps it, ESC restores it. This is the host **C** connects to. |
| | Wi-Fi (modem) | The modem's own report: network, address, or why it is down |
| B | Speed (RS232) | 300, 1200, 2400, 4800, **9600**, 19200, 38400, 57600, 115200, 230400 baud |
| Y | Flow control (RS232) | **none**, XON/XOFF or RTS/CTS |
| | Format (RS232) | 8N1 |
| E | Emulation | **ANSI** or ASCII |
| L | Local echo | **auto** (on for Telnet unless the server echoes; off for raw TCP and RS232), on, off |
| N | Return sends | **auto** (CR+LF over the modem, CR over RS232), CR, CR+LF |
| K | DEL sends | **127** or BS (8) |
| I | Theme | **white**, green, amber, blue, paper. "custom" appears after F or G. |
| F / G | Text / background colour | The VDC colours 0–15, by number and name. The two are never set the same. |

The modem link always runs at 230400 bps between the C128 and the Pico.

**Flow control (RS232).** With RTS/CTS the card's transmitter waits for
CTS, and the card drops its own RTS when its receive queue fills. With
XON/XOFF, PICOTERM sends XOFF when a pass finds the line still busy after
its whole budget, and XON once the line is quiet; an XOFF from the other end
holds your typing until its XON.

### PICOTERM.CFG

The file is plain text, one `KEY=value` per line with CR+LF line endings,
ending with ^Z as CP/M text files do. You can edit it on a PC. Keys may come
in any order and in either case, and lines that start with `;` or `#` are
ignored. Out-of-range values fall back to the defaults.

```
EMUL=0      0 ANSI, 1 ASCII
ECHO=0      0 auto, 1 on, 2 off
RETURN=0    0 auto, 1 CR, 2 CR+LF
DEL=0       DEL key: 0 sends 127, 1 sends 8
BAUD=4      0 300, 1 1200, 2 2400, 3 4800, 4 9600, 5 19200, 6 38400, 7 57600, 8 115200, 9 230400
THEME=0     0 white, 1 green, 2 amber, 3 blue, 4 paper, 5 custom (PEN/PAPER)
TELNET=1    1 Telnet, 0 raw TCP
PEN=15      text colour 0-15 (VDC colours)
PAPER=0     background colour 0-15
LINK=0      0 Wi-Fi modem, 1 RS232
FLOW=0      0 none, 1 XON/XOFF, 2 RTS/CTS
PORT=0      card at 0: DE00h, 1: DF00h
HOST=       host[:port]
```

(The descriptions above are for reading only. A real file has just
`KEY=value`.) A preset theme brings its own colours; PEN and PAPER are used
only with THEME=5.

## In a session

| Key | Sends / does |
| --- | --- |
| F1 or HELP | Session bar: **D** hang up (or leave RS232), **E** echo, **N** Return, **B** DEL, **M** ANSI/ASCII, F1/HELP/ESC back |
| ESC | Escape (27) |
| Cursor keys (either set) | `ESC [ A`–`D`, or `ESC O A`–`D` in application cursor mode |
| SHIFT + ↑ ↓ ← → (top-row keys) | Page Up `ESC[5~`, Page Down `ESC[6~`, Home `ESC[H`, End `ESC[F` |
| CLR/HOME / SHIFT+CLR/HOME | Home `ESC[H` / End `ESC[F` |
| SHIFT+INST/DEL / CTRL+INST/DEL | Insert `ESC[2~` / Delete `ESC[3~` |
| INST/DEL | 127, or 8 (setting K) |
| RETURN, keypad ENTER | CR, or CR LF (setting N) |
| TAB, LINE FEED | 9, 10 |
| RUN/STOP | ^C (3) |
| CTRL+letter | The control character |
| C= | Caps lock on/off for letters |

The C128 keyboard has no keys for some ASCII characters:

| Character | Key | | Character | Key |
| --- | --- | --- | --- | --- |
| `\` | £ | | `{` `}` | SHIFT + `+` `-` |
| `\|` | SHIFT+£ or SHIFT+↑ | | `[` `]` | SHIFT + `:` `;` |
| `^` | ↑ (next to RESTORE) | | `` ` `` | SHIFT+@ |
| `_` | ← (top left) | | `~` | SHIFT+`*` |

CTRL with £, `;`, ↑ and ← sends 28–31; CTRL+`:` sends ESC. When the host
closes the connection or the carrier drops, PICOTERM says so, and a key then
returns to the menu.

## Terminal emulation

The screen is 80 × 24, with a status bar below it. Telnet negotiates ECHO,
SUPPRESS GO AHEAD, TERMINAL-TYPE (`ANSI`, or `DUMB` in ASCII mode) and window
size 80 × 24, and refuses other options. ANSI mode handles the same sequences
as the [CPC version](../picoterm/README.md#terminal-emulation):
- cursor movement;
- save and restore;
- erasing and editing;
- scroll regions and the DEC modes;
- DEC line drawing and CP437 128–255 for ANSI art;
- DSR/CPR and DA replies.

The VDC gives each cell a colour, underline, blink and reverse, so SGR
colours 30–37, 90–97 and 38;5;0–15, bold (the bright colour), underline,
blink and reverse are shown as they are. The VDC has one background colour
for the whole screen, so a cell background other than the screen's (SGR
40–47, 100–107, 48;5;n) is shown as reverse video in that colour.

The ASCII characters come from CP/M's own character set, so they look as
they do at the A> prompt. Codes 128–255 are PICOTERM's CP437 glyphs (the CPC
PICOTERM's 8 × 8 font, [../picoterm/tools/font.py](../picoterm/tools/font.py)),
loaded into the upper half of the VDC's second character set while PICOTERM
runs and replaced by CP/M's on quitting.

## Speed

PICOTERM keeps the screen in RAM rows and copies the changed cells to the
VDC once per pass. A pass that brings more than 1 KB redraws the screen once
instead of scrolling the VDC line by line. A row whose cells all have one
attribute gets it by a VDC block fill.

In 1986 (a C128DCR, PAL), a scripted Telnet host sends 3,000 lines of
76 bytes through the Wi-Fi modem. PICOTERM renders them at about **6,700
bytes per second**, with the last lines intact. The Z80 in a C128 runs at
about 2 MHz, and two limits dominate. The card hands over one byte per
character time at 230400 bps (87 Z80 cycles), and every character drawn
costs a VDC register write. Over RS232 at 115200 baud with no flow control,
300 lines arrive without a byte lost. [Last test results](review/1986-tests.json).

## Build and test

```sh
python3 build.py      # needs RASM; set RASM=/path/to/rasm if not on PATH
python3 tests/test_1986.py /path/to/1986 /path/to/cpm-system.d64 [--rom DIR] [--wrap "distrobox enter BOX --"]
```

`build.py` does the following:
- Generates the CP437 glyphs from the CPC PICOTERM's font.
- Assembles [src/picoterm.s](src/picoterm.s) and checks the entry point,
  memory bounds and buffer alignment.
- Writes the default settings file (CR+LF) from the defaults in the binary.
- Packs the D64 ([tools/cpmdisk.py](tools/cpmdisk.py): C128 CP/M 1541
  format, 1 KB blocks, 64 directory entries).

The tests run headless in [1986](https://github.com/salvogendut/1986) with
its PICOTRON/232/W card. The C128 ROMs must be in 1986's ROM folder, and the
C128 CP/M 3.0 system disk image is copied for each run (never changed). Each
case boots CP/M with PICOTERM.D64 in drive B, types a script through 1986's
`--paste`, and reads the screen from the VDC RAM in a 1986 snapshot
([tests/vsf1986.py](tests/vsf1986.py)). A scripted Telnet host and a serial
peer on the card's DB9 (`--picotron-tcp`) run on localhost. The cases cover:
- the menu without a card, and quitting back to CP/M with its screen, font
  and VDC registers restored;
- configuration, a setting saved to B:PICOTERM.CFG and read back;
- Telnet negotiation, an ANSI page with colours, attributes, CP437 and DEC
  line drawing, a cursor-position report, keys and echo;
- a host closing the connection, and a refused connection;
- the flood above, and RS232 at 115200 baud.

1986's paste types only printable characters and Return, so the session bar
was tried in a 1986 build whose paste also types F1 and ESC: opening it,
resuming, and hanging up. The HELP key and the bar's settings have not been
tried.

| Address | Use |
| --- | --- |
| 0100h–5FFFh | Program (about 13 KB now) |
| 6000h–7AFFh | Character classes, 24 RAM rows and the status bar, row pointers, keyboard and dirty-cell tables |
| 7B00h–92FFh | CP/M's screen and its glyphs 128–255, saved for quitting |
| 9300h–AEFFh | Receive buffer (4 KB), spill buffer, transmit buffer, host name, FCB, settings text, stack |

## Licence

BSD-3-Clause, as the rest of this repository ([LICENSE.md](../../LICENSE.md)).
PICOTERM-128 is original work. It uses CP/M's character set at run time and
distributes none of it.
