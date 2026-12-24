# PICOTRON/232/W MSX firmware 0.1.0-dev

Firmware for the [PICOTRON/232/W MSX cartridge](../../docs/msx/README.md). One
UF2 file per Pico module:

| Module on the card | UF2 | What the MSX gets |
| --- | --- | --- |
| Pico W / WH | `picotron232w_msx_pico_w.uf2` | ESP UNAPI Wi-Fi at 06h/07h + F2h, 16550 UART on the DB9 |
| Pico 2 W | `picotron232w_msx_pico2_w.uf2` | the same, on RP2350 |
| Pico / H (no Wi-Fi) | `picotron232w_msx_pico.uf2` | 16550 UART on the DB9 only |
| Pico 2 (no Wi-Fi) | `picotron232w_msx_pico2.uf2` | the same, on RP2350 |

The builds without Wi-Fi leave 06h/07h and F2h undecoded, so the ESP UNAPI
BIOS finds no device and stays out of the way.

> [!WARNING]
> **The cartridge is untested on real hardware.** The MSX cartridge and its
> firmware have never been built or run on a real MSX. Of the MSX software,
> only MSX PICOTERM's Telnet side has run on a real machine: a OneChipBook,
> through its built-in ESP-01S Wi-Fi module and UNAPI firmware. Its RS232
> side has run only in an emulator. All of it is provided as is, without
> warranty of any kind. We decline any responsibility for malfunctions, data
> loss, or damage to your MSX, the cartridge, the Pico or anything connected
> to them. Build and use them at your own risk.

**Status: built and host-tested, not yet run on an MSX.** No card has been
made yet. The protocol, the 16550 model, the settings store and the PIO bus
programs pass the tests below. Bus timing has been checked on a model only, and
nothing has been measured on an MSX. Treat the first card as a bring-up board.

> **Flash only these files onto the MSX card's Pico.** The CPC firmware in
> [`firmware/pico-w`](../pico-w/README.md) uses the same GPIOs for other jobs
> and would fight the MSX data bus. These MSX images on a CPC board are just as
> wrong.

## Flash

1. Take the cartridge out of the MSX.
2. Hold the Pico's **BOOTSEL** button while connecting its USB cable to a PC.
3. Copy the UF2 for your module onto the `RPI-RP2` (or `RP2350`) drive.

Later updates don't need the button: type `bootsel` on the USB console (below).

## What the MSX sees

| Port | Read | Write |
| --- | --- | --- |
| 06h | next byte from the "ESP" (FFh when there is none) | 20 = clear the receive buffer; 0–9 (UART speed) are accepted and ignored |
| 07h | status: bit 0 data ready, bit 2 buffer nearly full, bit 3 quick receive supported (always 1), bit 4 underrun (cleared by this read); bits 1 and 5–7 read 0 | next byte to the "ESP" |
| F2h | stored byte, FFh after power-on | store a byte; an MSX reset keeps it, as KdL's F2 device does |
| 80h–87h (or 20h–27h) | 16550: RBR, IER, IIR, LCR, MCR, LSR, MSR, SCR; DLL/DLM with DLAB | same |

All other ports are left alone. The card never asserts /WAIT. Each read gets
its answer from a 256-entry table in Pico RAM. A PIO state machine and two
chained DMA channels fetch the entry, so no CPU code runs between /IORQ falling
and the data reaching the bus. The data is on the bus about 180 ns after the
Pico sees /IORQ+/RD, against about 620 ns available on a 3.58 MHz Z80 and
about 290 ns on a 7 MHz one (the PIO model's figures). Core 1 then applies the
read's side effects, such as moving to the next byte or clearing flags. Core 0
runs Wi-Fi, lwIP and the protocol.

### Wi-Fi: Oduvaldo Pavan Junior's ESP UNAPI

The Pico speaks the command protocol of
[ESP8266-UNAPI-Firmware](https://github.com/ducasp/ESP8266-UNAPI-Firmware) 1.6
itself. ducasp's [ESP UNAPI BIOS and driver](https://github.com/ducasp/MSX-Development)
run unmodified, and every TCP/IP UNAPI program with them. That includes his
TELNET, HGET, SNTP, CFG8266 and WAITWIFI, and Konamiman's tools.

Each reply goes into the MSX-facing buffer whole before its first byte shows
at 06h. The I/O BIOS always uses its fast INIR receive path, so it can never
run ahead of the card. It still checks the underrun bit, which works as on the
ESP.

Differences from the ESP8266 firmware:

| Area | ESP8266 firmware 1.6 | This firmware |
| --- | --- | --- |
| TLS (TCP open flag 4) | one connection, BearSSL | not supported: capabilities don't offer it, and the open returns INV_PARAM |
| HTTP functions 200–202 | supported | NOT_IMP |
| Firmware/certificate update (`U`, `u`, `Z`, `Y`, `z`, `E`, `I`) | over Wi-Fi or serial | refused; update the Pico by UF2 |
| `o` (turn the ESP's serial port off) | turns it off | answered OK and ignored, so the MSX can't lose the card |
| Radio timer default | off after 120 s idle | always on (`T` still sets a timer) |
| GMT default | −3 | 0 (`C` sets it) |
| Scan list | ESP SDK limit | up to 40 networks, strongest first, one entry per SSID |
| Security on join | ESP SDK | WPA/WPA2 personal, or open when the password is empty |

Settings the protocol changes are saved in the Pico's flash, as on the ESP.
That covers the network and password, Nagle, timer, auto-clock and GMT, and
the automatic or manual IP and DNS addresses. Time comes from `pool.ntp.org`
over SNTP.

### DB9: 16550

The register layout matches the 16550 on H.J. Berends' msx-ram-serial card,
with a 1.8432 MHz clock: speed = 115200 / divisor, up to 115200 bit/s.
Its FOSSIL driver and the programs built on it should work unchanged. Details:

- The card has no interrupt line, so the receive FIFO is a 4 KB buffer instead
  of 16 bytes. The FOSSIL driver drains the UART on every VDP interrupt, so 4 KB
  covers more than 16 frames at 115200 bit/s.
- IIR, IER and FCR behave as on a 16550A (FIFO bits, clear buffers,
  priorities), so polled drivers see what they expect.
- MCR bit 1 (RTS) drives DB9 pin 8, and loopback (bit 4) works. MSR shows CTS
  from DB9 pin 7. DSR and DCD aren't wired, so they read asserted.
- LCR sets data bits, stop bits, odd or even parity and break. The RP2040 UART
  has no stick parity.
- An MSX reset (/RESET low) resets the 16550 and empties its buffers.

The UART base is 80h, or 20h for machines whose own RS-232C uses 80h. Change it
on the USB console with `uart 20` or `uart 80`; the setting is saved.

## USB console

Connect the Pico's USB to a PC and open its serial port at any speed (on Linux
this is `/dev/ttyACM0`). The console works while the card is in a running MSX.

| Command | Action |
| --- | --- |
| `status` | firmware, board, UART base and speed, bus counters, Wi-Fi state and addresses |
| `uart 80`, `uart 20` | move the 16550 (saved) |
| `scan` | list Wi-Fi networks (W modules) |
| `join "SSID" "PASSWORD"`, `join-open "SSID"` | join and save the network (W modules) |
| `forget` | erase the saved network |
| `bridge` | the USB port speaks the ESP UNAPI protocol instead of the MSX, for bench tests; reboot to leave |
| `reboot`, `bootsel` | restart, or restart into the UF2 loader |

Wi-Fi can also be set from the MSX, with the ESP UNAPI BIOS's F1 set-up
menu or ducasp's CFG8266.

### Bench test without an MSX

On a bare Pico W or Pico 2 W with this firmware:

```sh
python3 tools/esp_bench.py --port /dev/ttyACM0 --host example.com --tcp-port 80
```

It switches to bridge mode and runs the BIOS's start-up handshake (`?`, `W`,
`V`), then the station status, capabilities, IP address, a DNS lookup, and a
TCP exchange (HTTP HEAD). Join a network first with `join`. It needs pyserial.

## Build

The toolchain is pinned, as for the CPC firmware: Pico SDK 2.2.0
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
- `tests/test_esp.c`: the UNAPI protocol against a fake network. It covers
  framing, the 250 ms timeout, retry, capabilities, DNS, TCP active and
  passive, UDP, Wi-Fi, clock, timer, IP settings and refused updates;
- `tests/test_u16550.c`: the register model;
- `tests/test_store.c`: the flash journal, including power cuts mid-write and
  sector changes;
- `tests/test_pio.py`: the assembled PIO programs on a cycle model with input
  synchronisers and DMA delay. It checks answer time, that late answers are
  never driven, that the Pico never drives against U1, that other ports are
  never driven, and that reads and writes are reported;
- each image: at least 8 KB of RAM free, Wi-Fi code present only in W builds,
  and core 1 and the flash writers in RAM.

## Source

| File | Role |
| --- | --- |
| `src/msx_bus.pio` | read server (with DMA table lookup), read notifier, write capture |
| `src/bus.c` | PIO and DMA set-up; core 1 loop: port table, ESP ports, F2h, 16550 glue, DB9 UART, MSX reset |
| `src/u16550.c` | 16550 register model (no hardware access) |
| `src/esp.c` | ESP8266 UNAPI protocol on top of `net.h` |
| `src/net_lwip.c` | `net.h` on CYW43 and lwIP: join, scan, DHCP or static IP, DNS, SNTP, TCP, UDP |
| `src/store.c`, `src/store_flash.c` | settings journal in the last 8 KB of flash |
| `src/main.c` | start-up, core 0 loop, Wi-Fi LED, USB console |

The whole image runs from RAM (`copy_to_ram`), except the CYW43 radio
firmware. Core 1 never touches flash, so saving settings doesn't pause the MSX
bus.

## Licence

GPL-3.0-or-later, with the Pico SDK/CYW43 linking permission in
[LICENSE](LICENSE). `src/esp.c` follows the LGPL-2.1-or-later ESP8266 UNAPI
firmware; see LICENSE. Notices for the linked components are in
[licenses](licenses/); keep them with the UF2 files.
