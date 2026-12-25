# PICOTRON/232/W C128 firmware 0.1.0-dev

Firmware for the [PICOTRON/232/W C128 cartridge](../../docs/c128/README.md).
One UF2 file per Pico module:

| Module on the card | UF2 | What the C128 gets |
| --- | --- | --- |
| Pico W / WH | `picotron232w_c128_pico_w.uf2` | SwiftLink/Turbo232 6551 on the DB9 or the Wi-Fi Hayes modem |
| Pico 2 W | `picotron232w_c128_pico2_w.uf2` | the same, on RP2350 |
| Pico / H (no Wi-Fi) | `picotron232w_c128_pico.uf2` | the 6551 on the DB9 only |
| Pico 2 (no Wi-Fi) | `picotron232w_c128_pico2.uf2` | the same, on RP2350 |

> [!WARNING]
> **The cartridge is an untested prototype.** The C128 cartridge, its
> firmware and its software have never been built or run on a real C128 or
> C64. All of it is provided as is, without warranty of any kind. We decline
> any responsibility for malfunctions, data loss, or damage to your C128 or
> C64, the cartridge, the Pico or anything connected to them. Build and use
> them at your own risk.

**Status: untested prototype.** The firmware builds and passes its host tests
but has not run on a C128, and no card has been made yet. The 6551 model, the
modem, the settings store and the PIO bus programs pass the tests below. Bus
timing has been checked on a model only; nothing has been measured on a C128.
Treat the first card as a bring-up board.

> **Flash only these files onto the C128 card's Pico.** The CPC and MSX
> firmware use the same GPIOs for other jobs and would fight the C128 data
> bus.

## Flash

1. Take the cartridge out of the C128.
2. Hold the Pico's **BOOTSEL** button while connecting its USB cable to a PC.
3. Copy the UF2 for your module onto the `RPI-RP2` (or `RP2350`) drive.

Later updates don't need the button: type `bootsel` on the USB console (below).

## What the C128 sees

A 6551 at **$DE00** (JP2 on I/O1) or **$DF00** (I/O2), repeated every 8 bytes
through the page. The [hardware README](../../docs/c128/README.md#register-map)
has the full register map.

| Offset | Register |
| --- | --- |
| +0..+3 | 6551: data, status (write: programmed reset), command, control |
| +4 | PICOTRON link: DB9 or modem, CTS flow, Wi-Fi state; bit 7 on a write keeps the setting for power-on |
| +5, +6 | signature `P` `T` |
| +7 | Turbo232 enhanced speed (57600, 115200, 230400) |

How the 6551 behaves:

- **Rates:** SwiftLink rates, twice the 6551 data sheet's (control 1111 =
  38400 bps), and the Turbo232 extension. The DB9 UART follows the
  programmed rate, word length, parity and stop bits. Rates under 150 bps run
  at 150.
- **Pacing:** received bytes wait in a 4 KB buffer (8 KB from the modem), but
  the C128 gets at most one per character time at the programmed rate. After
  each transmitted byte, "transmit empty" stays clear for one character time.
  Interrupt-driven software sees a real 6551's timing.
- **Interrupts:** receive full (DTR on, receive interrupt enabled), transmit
  empty (transmit control 01), and DCD/DSR changes. Reading status clears
  the interrupt. With JP3 on /NMI, as on a SwiftLink, each new interrupt is a
  fresh NMI edge.
- **Flow control:** the DB9 RTS output (pin 8) follows the 6551's RTS and
  drops while the receive buffer is nearly full. The transmitter waits for
  CTS (pin 7) only when link bit 1 is set.
- **Reset:** a C128 reset puts the 6551 back to its power-on state, the link
  back to its saved setting, and hangs up the modem.

Reads are answered from a 32-entry table in Pico RAM. A PIO state machine and
two chained DMA channels fetch the entry, so no CPU code runs between the
read strobe and the data reaching the bus. Core 1 applies each access's side
effects and keeps the table current, and core 0 runs Wi-Fi, lwIP and the
modem.

## Hayes modem

On the W boards the 6551 can talk to a modem in the Pico instead of the DB9.
Select it with link bit 0 (`POKE 56836,1`, or `POKE 56836,129` to keep it
for power-on) or with `link modem` on the USB console. Then any terminal
program set to 300–230400 bps sees a modem:

| Command | Action |
| --- | --- |
| `ATDT host:port`, `ATDT host port` | connect (port 23 if omitted); `CONNECT <rate>` or `BUSY`, `NO ANSWER`, `NO DIALTONE` |
| `+++` | with a second of silence before and after: back to command mode, connection kept |
| `ATO` | back online |
| `ATH` | hang up |
| `ATZ`, `AT&F`, `AT&W` | stored settings, factory settings, store settings |
| `ATE0/1`, `ATV0/1`, `ATQ0/1` | echo, word or number results, quiet |
| `AT&C0/1` | DCD always on, or DCD = connected (default) |
| `AT&D0/2` | ignore DTR, or hang up when DTR drops (default) |
| `ATNET0/1`, `ATNET?` | raw TCP, or Telnet (default): answer option negotiation, double FFh |
| `AT$SSID=name`, `AT$PASS=password`, `AT$JOIN` | join a Wi-Fi network and save it |
| `AT$SCAN`, `AT$SSID?`, `ATI1` | list networks, show the Wi-Fi state |
| `ATI`, `ATI2`, `AT&V` | version, command summary, settings |
| `A/` | repeat the last command |

`S`, `X`, `M`, `L` and `B` commands are accepted and ignored, so common
init strings work. Results are `0 OK`, `1 CONNECT`, `3 NO CARRIER`,
`4 ERROR`, `6 NO DIALTONE`, `7 BUSY` and `8 NO ANSWER`. Telnet mode refuses
every option except echo and suppress-go-ahead, and strips sub-negotiation.

## USB console

Connect the Pico's USB to a PC and open its serial port at any speed (on Linux
this is `/dev/ttyACM0`). The console works while the card is in a running C128.

| Command | Action |
| --- | --- |
| `status` | firmware, board, link, 6551 registers and rate, bus counters, Wi-Fi state |
| `link db9`, `link modem` | switch the 6551's line now and for power-on |
| `cts on`, `cts off` | DB9 transmitter waits for CTS (saved) |
| `scan` | list Wi-Fi networks (W modules) |
| `join "SSID" "PASSWORD"`, `join-open "SSID"` | join and save the network (W modules) |
| `forget` | erase the saved network |
| `bridge` | this USB port becomes the modem's terminal, for bench tests; reset the Pico to leave |
| `reboot`, `bootsel` | restart, or restart into the UF2 loader |

### Bench test without a C128

On a bare Pico W or Pico 2 W, open the USB console, `join` a network, type
`bridge`, then talk to the modem: `AT`, `ATI1`, `ATDT example.com:80`,
`GET / HTTP/1.0` and two returns.

## Build

The toolchain is pinned, as for the CPC and MSX firmware: Pico SDK 2.2.0
`a1438dff1d38bd9c65dbd693f0e5db4b9ae91779` (TinyUSB `86ad6e56…`, lwIP
`77dcd25a…`, cyw43-driver `dd756822…`) and Arm GNU **14.3.Rel1 / GCC 14.3.1**.

```sh
export PICO_SDK_PATH=/path/to/pico-sdk
export PICO_TOOLCHAIN_PATH=/path/to/arm-gnu-toolchain-14.3.rel1-x86_64-arm-none-eabi
python3 build.py              # host tests, all four boards, PIO model, image checks
python3 build.py --publish    # the same, then copy the UF2 files to dist/ and write SHA256SUMS
```

Without a host C++ compiler, point `pioasm_DIR` and `picotool_DIR` at prebuilt
SDK tools. `CMAKE` and `CC_HOST` select other cmake and cc binaries.

`build.py` checks:

- the SDK, submodule and compiler pins;
- `tests/test_acia.c`: the 6551 model. It covers reset state, every rate,
  the Turbo232 register, pacing, errors and programmed reset, the transmitter,
  interrupts, DCD/DSR, link switching, and the status masks core 1 applies
  before the model (20,000 random states);
- `tests/test_modem.c`: the modem against a fake network. It covers
  commands, results, stored settings, dialling and its failures, online data,
  `+++` guard times, DTR hang-up, Telnet negotiation without loops, raw TCP,
  Wi-Fi commands, and a call kept while the 6551 is on the DB9;
- `tests/test_store.c`: the flash journal, including power cuts mid-write and
  sector changes;
- `tests/test_pio.py`: the assembled PIO programs on a cycle model of the
  C128 bus (PHI1/PHI2, U1–U3 delays, 6502 set-up and hold times, DMA delay,
  NTSC and PAL, RP2040 and RP2350). It checks answer time and release time,
  that late table entries are never driven, that the Pico never drives against
  U1, that U1 faces the C128 only during the card's own reads, and that reads
  and writes are reported, including read-modify-write cycles;
- each image: at least 8 KB of RAM free, modem code only in W builds, and
  core 1, the 6551 model and the flash writers in RAM.

The host tests also run clean under AddressSanitizer and UBSan with clang.

## Source

| File | Role |
| --- | --- |
| `src/c128_bus.pio` | read server (with DMA table lookup), read notifier, write capture |
| `src/bus.c` | PIO and DMA set-up; core 1 loop: register table, link register, DB9 UART, flow control, interrupt pin, C128 reset |
| `src/acia.c` | 6551/Turbo232 register model (no hardware access) |
| `src/modem.c` | Hayes modem on top of `net.h` (W boards) |
| `src/net_lwip.c` | `net.h` on CYW43 and lwIP, from the MSX firmware |
| `src/store.c`, `src/store_flash.c` | settings journal in the last 8 KB of flash |
| `src/main.c` | start-up, core 0 loop, UART line settings, Wi-Fi LED, USB console |

The whole image runs from RAM (`copy_to_ram`), except the CYW43 radio
firmware. Core 1 never touches flash, so saving settings doesn't pause the
C128 bus.

## Licence

GPL-3.0-or-later, with the Pico SDK/CYW43 linking permission in
[LICENSE](LICENSE). Notices for the linked components are in
[licenses](licenses/); keep them with the UF2 files.
