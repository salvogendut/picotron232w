/* SPDX-License-Identifier: GPL-3.0-or-later
   PICOTRON/232/W C128 cartridge: Pico GPIO map (hardware/c128, design 0.1).
   The same header pins exist on Pico, Pico W, Pico 2 and Pico 2 W. */
#ifndef C128_PINS_H
#define C128_PINS_H

enum {
    PIN_TX = 0,         /* UART0 TX -> MAX3232 -> DB9 pin 2 */
    PIN_RX = 1,         /* UART0 RX <- MAX3232 <- DB9 pin 3 */
    PIN_CTS = 2,        /* LOW = DB9 pin 7 (RTS in) asserted */
    PIN_RTS = 3,        /* LOW = DB9 pin 8 (CTS out) asserted */
    PIN_D0 = 4,         /* GP4..GP11: D0..D7 through U1 (74LVC245) */
    PIN_A0 = 12,        /* GP12..GP16: A0..A4 through U2 (74LVC244) */
    PIN_PHI2 = 17,      /* HIGH = PHI2 high: the CPU half of the bus cycle */
    PIN_IOWR = 18,      /* LOW = our I/O page, R/W low, PHI2 high (U3 Y0) */
    PIN_IORD = 19,      /* LOW = our I/O page, R/W high, PHI2 high (U3 Y1) */
    PIN_RESET = 20,     /* LOW = C128 /RESET */
    PIN_BUS_DIR = 21,   /* LOW = U1 C128 -> Pico (R1 default); HIGH = U1 drives the C128 data bus */
    PIN_INT_EN = 22,    /* HIGH = Q1 pulls /NMI or /IRQ (JP3) low */
    PIN_WIFI_LED = 28,  /* HIGH = white Wi-Fi LED on */
};

#define DATA_MASK (0xffu << PIN_D0)

#endif
