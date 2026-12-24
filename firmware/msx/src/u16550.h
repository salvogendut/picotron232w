/* SPDX-License-Identifier: GPL-3.0-or-later
   16550A register model for the DB9 port. Pure logic, no hardware access:
   bus.c moves bytes between the rings and the RP2040/RP2350 UART, and the
   host tests drive it directly. Everything runs on one core (core 1).

   Registers at base+0..7 match a 16550 with a 1.8432 MHz clock, as on the
   msx-ram-serial card, so its FOSSIL driver and others work unchanged. There
   is no interrupt line on this card; drivers poll (the FOSSIL driver drains
   the port on every VDP interrupt), so the receive FIFO is 4 KB deep. */
#ifndef MSX_U16550_H
#define MSX_U16550_H
#include <stdbool.h>
#include <stdint.h>
#include "ring.h"

enum { U_RBR = 0, U_IER = 1, U_IIR = 2, U_LCR = 3, U_MCR = 4, U_LSR = 5, U_MSR = 6, U_SCR = 7 };
enum { LSR_DR = 0x01, LSR_OE = 0x02, LSR_PE = 0x04, LSR_FE = 0x08, LSR_BI = 0x10,
       LSR_THRE = 0x20, LSR_TEMT = 0x40, LSR_FIFOERR = 0x80 };

typedef struct {
    uint8_t ier, lcr, mcr, scr, dll, dlm, fcr;
    uint8_t lsr_err;        /* OE PE FE BI, cleared by reading LSR */
    uint8_t msr_delta;      /* DCTS DDSR TERI DDCD, cleared by reading MSR */
    uint8_t msr_in;         /* last modem inputs, MSR bits 4-7 */
    bool cts;               /* CTS input from the DB9, true = asserted */
    bool thre_int;          /* THRE interrupt pending (visible in IIR) */
    bool tx_idle;           /* set by the glue: UART shifter idle */
    uint32_t line_seq;      /* bumps when divisor or LCR change */
    ring_t *rx, *tx;
} u16550_t;

void u16550_init(u16550_t *u, ring_t *rx, ring_t *tx);
void u16550_reset(u16550_t *u);
uint8_t u16550_peek(const u16550_t *u, unsigned reg);   /* value a read returns now */
void u16550_read_done(u16550_t *u, unsigned reg);       /* side effects of that read */
void u16550_write(u16550_t *u, unsigned reg, uint8_t v);
void u16550_set_cts(u16550_t *u, bool asserted);
void u16550_rx_error(u16550_t *u, uint8_t lsr_bits);
void u16550_tx_drained(u16550_t *u);                    /* tx ring became empty */
bool u16550_rts(const u16550_t *u);                     /* RTS output, true = asserted */
bool u16550_loopback(const u16550_t *u);
bool u16550_break(const u16550_t *u);
uint32_t u16550_baud(const u16550_t *u);                /* 115200 / divisor */
unsigned u16550_data_bits(const u16550_t *u);
unsigned u16550_stop_bits(const u16550_t *u);
int u16550_parity(const u16550_t *u);                   /* 0 none, 1 odd, 2 even */
#endif
