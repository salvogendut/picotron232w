# PICOTERM 1.0

An 80-column terminal for **PICOTRON/232/W** on the Amstrad CPC 464, 664 and
6128. It connects to Telnet or raw TCP hosts over Wi-Fi (PerryNet) and also
works as a terminal on the board's DB9 RS232 port. ANSI and plain ASCII work
without any setup. PICOTERM is written from scratch for speed. It draws
straight to mode 2 screen memory, scrolls with the CRTC, and moves data over
the CPC bus in bursts.

It uses the board's fixed ports, **&FBD0** (data) and **&FBD1**
(control/status), with the PICOTRON/232/W 1.0.0 CPC firmware. Firmware 0.4.0
or later is needed for Wi-Fi.

## Run on your CPC

Copy these files together to a disc, a Cyboard CF card or other storage the
CPC can read:

- [PICOTERM.BAS](dist/PICOTERM.BAS): the loader. It also reads and saves
  settings.
- [PICOTERM.BIN](dist/PICOTERM.BIN): the program.
- [PICOTERM.CFG](dist/PICOTERM.CFG): settings. Optional; the defaults apply
  without it.

You can use the complete [PICOTERM.DSK](dist/PICOTERM.DSK) instead. Then
type:

```basic
RUN"PICOTERM"
```

PICOTERM uses memory from &4000 to &95FF, so leave HIMEM at &95FF or higher.
At start-up it finds the board and measures the fastest reliable bus pace.
The main menu then shows the board's status:

```
 Board    PerryNet 1.0  PerryNet Pico W
 Wi-Fi    connected  IP 192.168.1.40  signal -55 dBm
 Bus      fast (auto)
```

| Key at the main menu | Action |
| --- | --- |
| C | Connect. With Wi-Fi it asks for a host name or IP address, optionally `:port` (default 23, Telnet), filled in with the last host. With RS232 it opens the serial terminal. |
| R | Join Wi-Fi again with the board's saved credentials, as NETTEST's retry does: a working link is left alone; otherwise the board is asked to join once and its status is read every second until it connects, reports a failure, or 35 s pass. Each reply may take up to 20 s, because the board answers nothing while its radio driver is busy. Runs at the safe bus pace; ESC stops waiting. |
| S | Find the board again and refresh its status |
| O | Configuration and colours |
| Q | Quit to BASIC. The board goes back to its RS232 stream. |

Wi-Fi credentials are stored on the board. Set them over USB with
[sysinst](../../firmware/pico-w/SETUP.md).

## Configuration

Press **O**. A letter steps a setting forward; SHIFT and the letter steps it
back (with Caps Lock on, the other way round). **W** saves everything to
`PICOTERM.CFG` and returns to the page. AMSDOS keeps the previous file as
`PICOTERM.BAK`. **ESC** goes back to the main menu. Changes you don't save
last until you quit.

| Key | Setting | Values |
| --- | --- | --- |
| M | Connect via | **Wi-Fi** or RS232 |
| X | Telnet protocol (Wi-Fi) | **on**, or off for raw TCP |
| A | Host / IP (Wi-Fi) | Edited in place: Return keeps it, ESC restores it. This is the host **C** connects to. |
| | Board Wi-Fi (Wi-Fi) | Status: connected with IP address and signal, or why not |
| B | Speed (RS232) | 300, 2400, **9600**, 19200, 38400, 57600, 115200, 31250 baud |
| Y | Flow control (RS232) | **none** or XON/XOFF |
| | Format (RS232) | 8N1, no RTS/CTS. The board fixes this. |
| P | Bus pacing | **auto** (fast or safe), safe, fast, turbo (see [Turbo](#turbo-and-board-firmware-100)) |
| E | Emulation | **ANSI** or ASCII |
| L | Local echo | **auto** (on for Telnet unless the server echoes; off for raw TCP and RS232), on, off |
| N | Return sends | **auto** (CR+LF for TCP, CR for RS232), CR, CR+LF |
| K | DEL sends | **127** or 8 |
| I | Theme | **white**, green, amber, CPC blue, paper. "custom" appears after F, G or H. |
| F / G / H | Text / background / border colour | The 27 CPC colours, by number and name. Text and background are never set to the same colour. |

The stock theme is bright white on black. **green** is bright green on black,
and **amber** is orange on black.

**XON/XOFF.** The board's receive queue holds 4 KB. PICOTERM sends XOFF when
the queue backs up and XON once it has drained. If the other end sends XOFF,
typing waits until its XON. At 115200 baud a stream of text arrives faster
than a CPC can draw it: use XON/XOFF if the other end supports it, or a lower
speed.

### PICOTERM.CFG

The file is plain text with CR+LF line endings, one `KEY=value` per line, no
spaces. You can edit it on a PC. Out-of-range values fall back to the
defaults.

```
EMUL=0      0 ANSI, 1 ASCII
ECHO=0      0 auto, 1 on, 2 off
RETURN=0    0 auto, 1 CR, 2 CR+LF
DEL=0       0 sends 127, 1 sends 8
BAUD=2      0 300, 1 2400, 2 9600, 3 19200, 4 38400, 5 57600, 6 115200, 7 31250
THEME=0     0 white, 1 green, 2 amber, 3 CPC blue, 4 paper, 5 custom (PEN/PAPER/BORDER)
PACING=0    0 auto, 1 safe, 2 fast, 3 turbo
TELNET=1    1 Telnet, 0 raw TCP
PEN=26      text colour, CPC colour number 0-26 (as INK)
PAPER=0     background colour
BORDER=0    border colour
LINK=0      0 Wi-Fi, 1 RS232
FLOW=0      0 none, 1 XON/XOFF
HOST=       host[:port]
```

(The descriptions above are for reading only; a real file has just
`KEY=value`.) A preset theme brings its own colours. PEN, PAPER and BORDER
are used only with THEME=5. The loader does all file access through BASIC
(`OPENIN`/`OPENOUT`). PICOTERM itself never calls the AMSDOS cassette
jumpblock, whose input entries move on some mass-storage ROMs.

## In a session

| Key | Sends / does |
| --- | --- |
| COPY | Session bar: **D** hang up (or leave RS232), **E** echo, **N** Return, **B** DEL, **M** ANSI/ASCII, COPY/ESC back |
| ESC | Escape (27) |
| Cursor keys | `ESC [ A`-`D`, or `ESC O A`-`D` in application cursor mode |
| SHIFT or CTRL + cursor up / down / left / right | Page Up `ESC[5~`, Page Down `ESC[6~`, Home `ESC[H`, End `ESC[F` |
| CLR | Delete `ESC[3~` |
| CTRL+letter | The control character |

When the host closes the connection or the link fails, PICOTERM says why. A
key then returns to the menu.

## Terminal emulation

The screen is 80 × 25 in two colours. Telnet negotiates ECHO, SUPPRESS GO
AHEAD, TERMINAL-TYPE (`ANSI`, or `DUMB` in ASCII mode) and window size 80 × 25,
and refuses other options.

**ANSI mode**
- **Cursor movement:** CUU/CUD/CUF/CUB, CNL/CPL, CHA, VPA, CUP/HVP, IND, NEL
  and RI.
- **Save and restore:** `ESC 7`/`8` and `CSI s`/`u`.
- **Erasing:** ED, EL, ECH.
- **Editing:** IL, DL, ICH, DCH.
- **Scrolling:** SU, SD and scroll regions (DECSTBM). A region that leaves only
  a status line fixed still uses hardware scrolling.
- **Modes:** autowrap (DECAWM), cursor show/hide (DECTCEM), application cursor
  keys (DECCKM).
- **Character sets:** DEC line drawing (`ESC ( 0`, SO/SI) and the full CP437
  set, 128–255, for ANSI art.
- **Replies:** DSR/CPR, DA.
- **Attributes:** SGR reverse and underline. On the two-colour screen a light
  background (green, yellow, cyan, white) shows as reverse video. Other
  colours, bold and blink are ignored.

**ASCII mode** handles CR, LF, BS, TAB, BEL and FF and prints 32–126. Escape
sequences and bytes 128–255 are not interpreted.

## Speed

Measured with the shipped DSK under CPC 6128 ROMs in the 1984 emulator, using
the production PerryNet framing code and a scripted host. The test is 400
lines of 80 characters (32,400 bytes) scrolling the whole screen. PICO4EWEN
was measured with the same harness and payload.
[Full record](review/performance.json).

| Client and bus pacing | Wi-Fi TCP, bytes per second |
| --- | --- |
| PICOTERM turbo | 7,043 |
| PICOTERM fast | 5,243 |
| PICOTERM safe | 1,474 |
| PICO4EWEN 1.0.0 Fast | 833 |
| PICO4EWEN 1.0.0 Safe | 600 |

RS232 at 115200 baud with auto (fast) pacing and XON/XOFF: 5,492 bytes per
second and nothing lost. Without flow control, 12,391 of the 32,400 bytes
were dropped.

The emulated board never misses a bus cycle, so the fast and turbo figures
are what the CPC side can do. **Auto** pacing measures each board at start-up
(three 128-byte PINGs per profile). It tries fast, falls back to safe, and
never chooses turbo. It steps down a profile if transport errors repeat
during a session. **Safe** is the access pattern already proven on real
boards. Fast works on the owner's board.

### Turbo and board firmware 1.0.0

On a real board, turbo can make the board stop answering after a while; fast
does not. A power cycle, or the USB console commands `status` and then
`arm`, brings it back. The cause is in the board firmware's safety monitor:
- It samples the CPC's WAIT line every 100 µs. It latches `FAULT_WAIT` if 1 ms
  of samples all find WAIT asserted, then stops serving the bus until `arm`.
- Turbo's back-to-back reads repeat about every 33 µs, three per sample
  period. The samples can lock onto the same point of every cycle, and when
  that point falls inside the few microseconds a healthy cycle spends in
  WAIT, each sample reads "asserted".

Fast's period of about 77 µs does not line up the same way. Until the
firmware tracks completed bus cycles instead of sampled levels, use auto or
fast.

## Build and test

```sh
python3 build.py                        # needs RASM; set RASM=/path/to/rasm if not on PATH
python3 tests/test_rom.py /path/to/1984    # 17 cases on 464/664/6128 ROMs
python3 tests/test_rom.py /path/to/1984 --bench
```

`build.py` does the following:
- Generates the CP437 glyphs ([tools/font.py](tools/font.py); `--preview`
  draws a contact sheet).
- Assembles [src/picoterm.s](src/picoterm.s) and checks the AMSDOS header and
  memory limits.
- Writes the loader and the default settings file, both CR+LF, with addresses
  taken from the assembler's symbols.
- Packs the DSK.

The ROM tests boot each run from a copy of the DSK. They need a built 1984
checkout (its objects and ROMs). They drive the keyboard and decode the
screen, colours and CRTC scroll offset from emulated video memory. The board
side is the production register and PerryNet code, with a scripted network
and serial peer ([tests/rom_bridge.c](tests/rom_bridge.c)). The cases cover:
- Menus and quitting.
- Telnet negotiation and keys.
- An ANSI screen-operations check.
- Configuration, colours and settings saved and reloaded.
- RS232 at 9600, and 115200 with XON/XOFF.
- Rejoining Wi-Fi, with the board joining in the background as the firmware
  does and going silent for 2.5 s in the middle, and a join that fails.
- Connection failure, an absent board, and a board that ignores the speed
  change.

[Last results](review/rom-tests.json). The tests do not cover PIO bus timing,
RF or the electrical interface.

| Address | Use |
| --- | --- |
| &4000–&7FFF | Program (about 13 KB); configuration block at &4003 (see `src/picoterm.s`) |
| &8000–&95FF | Character classes, glyph planes, CRC tables, receive and transmit buffers |
