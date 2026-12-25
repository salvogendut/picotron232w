/* SPDX-License-Identifier: GPL-3.0-or-later
   6551 ACIA register model, as on the SwiftLink and Turbo232 cartridges.
   Pure logic, no hardware access: bus.c moves bytes between the rings and the
   RP2040/RP2350 UART (or the Wi-Fi modem), and the host tests drive it
   directly. Everything runs on one core (core 1). Times are microseconds.

   Registers at base+0..3 behave as a 6551 with the SwiftLink's 3.6864 MHz
   crystal: every rate in the control register is twice the 6551 data-sheet
   value (1111 = 38400 bps). Control 0000 selects the Turbo232 enhanced
   speed register at base+7 (00 = 230400, 01 = 115200, 10 = 57600).

   The receiver has a deep FIFO (the ring) but hands the C128 at most one byte
   per character time at the programmed rate, as a real 6551 would, so
   NMI-driven software sees the timing it was written for. The transmitter
   likewise clears TDRE for one character time per byte. */
#ifndef C128_ACIA_H
#define C128_ACIA_H
#include <stdbool.h>
#include <stdint.h>
#include "ring.h"

enum { A_DATA = 0, A_STATUS = 1, A_CMD = 2, A_CTRL = 3, A_ES = 7 };
enum { ST_PE = 0x01, ST_FE = 0x02, ST_OVR = 0x04, ST_RDRF = 0x08, ST_TDRE = 0x10,
       ST_DCD = 0x20, ST_DSR = 0x40, ST_IRQ = 0x80 };

/* Status bits that survive a read of status / of data (acia_read_done). */
#define ACIA_STATUS_READ_KEEPS ((uint8_t)~ST_IRQ)
#define ACIA_DATA_READ_KEEPS ((uint8_t)~(ST_RDRF | ST_PE | ST_FE | ST_OVR))

typedef struct {
    uint8_t cmd, ctrl, ectrl;
    uint8_t rdr;                /* receive data register */
    uint8_t err;                /* ST_PE | ST_FE | ST_OVR, cleared by reading data */
    uint8_t pending_err;        /* errors for the next byte handed over */
    bool rdrf, tdre, irq;
    bool dcd, dsr;              /* inputs, true = asserted (status reads 0) */
    uint32_t rx_at;             /* earliest time the next byte may be handed over */
    uint32_t tx_at;             /* time TDRE comes back */
    uint32_t shift_free_at;     /* time the (modelled) shift register is free */
    uint32_t line_seq;          /* bumps when rate or format change */
    ring_t *rx, *tx;
} acia_t;

void acia_init(acia_t *a, ring_t *rx, ring_t *tx);
void acia_reset(acia_t *a);                                 /* hardware reset (C128 /RESET) */
void acia_set_rings(acia_t *a, ring_t *rx, ring_t *tx);     /* link switch: DB9 or modem */
uint8_t acia_peek(const acia_t *a, unsigned reg);           /* value a read returns now */
void acia_read_done(acia_t *a, unsigned reg);               /* side effects of that read */
void acia_write(acia_t *a, unsigned reg, uint8_t v, uint32_t now);
bool acia_tick(acia_t *a, uint32_t now);                    /* pacing; true if a register changed */
void acia_set_dcd(acia_t *a, bool asserted);
void acia_set_dsr(acia_t *a, bool asserted);
void acia_rx_error(acia_t *a, uint8_t st_bits);             /* shown with the next byte */

bool acia_dtr(const acia_t *a);             /* command bit 0: receiver and interrupts on */
bool acia_rts(const acia_t *a);             /* RTS output asserted (TX control != 00) */
bool acia_break(const acia_t *a);
uint32_t acia_baud(const acia_t *a);        /* bps; fractional table rates are truncated */
unsigned acia_data_bits(const acia_t *a);   /* 5..8 */
unsigned acia_stop_bits(const acia_t *a);   /* 1 or 2 */
int acia_parity(const acia_t *a);           /* 0 none, 1 odd, 2 even, 3 mark, 4 space */
uint32_t acia_char_us(const acia_t *a);     /* one character on the line, start to stop */
#endif
