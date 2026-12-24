/* SPDX-License-Identifier: GPL-3.0-or-later
   PICOTRON/232/W MSX cartridge: Pico GPIO map (hardware/msx, design 0.1).
   The same header pins exist on Pico, Pico W, Pico 2 and Pico 2 W. */
#ifndef MSX_PINS_H
#define MSX_PINS_H

enum {
    PIN_TX = 0,         /* UART0 TX -> MAX3232 -> DB9 pin 2 */
    PIN_RX = 1,         /* UART0 RX <- MAX3232 <- DB9 pin 3 */
    PIN_CTS = 2,        /* LOW = DB9 pin 7 (RTS in) asserted */
    PIN_RTS = 3,        /* LOW = DB9 pin 8 (CTS out) asserted */
    PIN_D0 = 4,         /* GP4..GP11: D0..D7 through U1 (74LVC245) */
    PIN_A0 = 12,        /* GP12..GP19: A0..A7 through U2, always MSX -> Pico */
    PIN_IORD = 20,      /* LOW = /IORQ and /RD both low (U4, U3) */
    PIN_IOWR = 21,      /* LOW = /IORQ and /WR both low */
    PIN_RESET = 22,     /* LOW = MSX /RESET */
    PIN_BUS_DIR = 26,   /* HIGH = U1 MSX -> Pico (R1 default); LOW = Pico drives D0..D7 and /BUSDIR */
    PIN_WAIT_EN = 27,   /* HIGH = Q1 pulls /WAIT low. This firmware never asserts it. */
    PIN_WIFI_LED = 28,  /* HIGH = white Wi-Fi LED on */
};

#define DATA_MASK (0xffu << PIN_D0)

#endif
