/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "acia.h"

/* SwiftLink: the 6551 table doubled by the 3.6864 MHz crystal. Entry 0 is the
   Turbo232 enhanced mode, read from ectrl. Rates in centi-bps for 219.84/269.16. */
static const uint32_t rate_cbps[16] = {
    0, 10000, 15000, 21984, 26916, 30000, 60000, 120000, 240000, 360000,
    480000, 720000, 960000, 1440000, 1920000, 3840000
};
static const uint32_t turbo_bps[4] = { 230400, 115200, 57600, 28800 };   /* 11 is reserved */

#define CMD_DTR 0x01
#define CMD_RXIRQ_OFF 0x02
#define CMD_TXC 0x0c
#define CMD_TX_IRQ 0x04
#define CMD_TX_BREAK 0x0c

static inline bool after(uint32_t now, uint32_t t) { return (int32_t)(now - t) >= 0; }
static bool rx_irq_on(const acia_t *a) { return (a->cmd & CMD_DTR) && !(a->cmd & CMD_RXIRQ_OFF); }
static bool tx_irq_on(const acia_t *a) { return (a->cmd & CMD_DTR) && (a->cmd & CMD_TXC) == CMD_TX_IRQ; }

void acia_init(acia_t *a, ring_t *rx, ring_t *tx) {
    a->rx = rx; a->tx = tx;
    a->line_seq = 0;
    acia_reset(a);
}

void acia_reset(acia_t *a) {
    a->cmd = a->ctrl = a->ectrl = 0;    /* 65C51/Rockwell: command 0 after reset */
    a->rdr = 0; a->err = a->pending_err = 0;
    a->rdrf = false; a->tdre = true; a->irq = false;
    a->dcd = a->dsr = true;
    a->rx_at = a->tx_at = a->shift_free_at = 0;
    a->line_seq++;
}

void acia_set_rings(acia_t *a, ring_t *rx, ring_t *tx) { a->rx = rx; a->tx = tx; }

uint32_t acia_baud(const acia_t *a) {
    unsigned n = a->ctrl & 15;
    return n ? rate_cbps[n] / 100 : turbo_bps[a->ectrl & 3];
}
unsigned acia_data_bits(const acia_t *a) { return 8 - ((a->ctrl >> 5) & 3); }
unsigned acia_stop_bits(const acia_t *a) { return (a->ctrl & 0x80) ? 2 : 1; }
int acia_parity(const acia_t *a) { return (a->cmd & 0x20) ? 1 + ((a->cmd >> 6) & 3) : 0; }
bool acia_dtr(const acia_t *a) { return a->cmd & CMD_DTR; }
bool acia_rts(const acia_t *a) { return (a->cmd & CMD_TXC) != 0; }
bool acia_break(const acia_t *a) { return (a->cmd & CMD_TXC) == CMD_TX_BREAK; }

uint32_t acia_char_us(const acia_t *a) {
    unsigned n = a->ctrl & 15;
    uint32_t bits = 1 + acia_data_bits(a) + (acia_parity(a) ? 1 : 0) + acia_stop_bits(a);
    uint64_t cbps = n ? rate_cbps[n] : (uint64_t)turbo_bps[a->ectrl & 3] * 100;
    return (uint32_t)(((uint64_t)bits * 100000000u + cbps - 1) / cbps);
}

uint8_t acia_peek(const acia_t *a, unsigned reg) {
    switch (reg & 7) {
    case A_DATA: return a->rdr;
    case A_STATUS:
        return (uint8_t)(a->err | (a->rdrf ? ST_RDRF : 0) | (a->tdre ? ST_TDRE : 0) |
                         (a->dcd ? 0 : ST_DCD) | (a->dsr ? 0 : ST_DSR) | (a->irq ? ST_IRQ : 0));
    case A_CMD: return a->cmd;
    case A_CTRL: return a->ctrl;
    case A_ES: return (uint8_t)(a->ectrl | ((a->ctrl & 15) == 0 ? 0x04 : 0));
    default: return 0xff;               /* 4-6 belong to bus.c */
    }
}

void acia_read_done(acia_t *a, unsigned reg) {
    switch (reg & 7) {
    case A_DATA: a->rdrf = false; a->err = 0; break;
    case A_STATUS: a->irq = false; break;
    default: break;
    }
}

void acia_write(acia_t *a, unsigned reg, uint8_t v, uint32_t now) {
    switch (reg & 7) {
    case A_DATA:
        /* A real 6551 needs TX control != 00; VICE only checks DTR. Accept either. */
        if (!(a->cmd & (CMD_DTR | CMD_TXC)) || acia_break(a)) break;
        (void)ring_put(a->tx, v);       /* full ring: TDRE was low, the program did not wait */
        a->tdre = false;
        if (after(now, a->shift_free_at)) {     /* shifter idle: the byte moves on at once */
            a->tx_at = now + acia_char_us(a) / 10 + 1;
            a->shift_free_at = now + acia_char_us(a);
        } else {                                /* wait for the byte ahead of it */
            a->tx_at = a->shift_free_at;
            a->shift_free_at += acia_char_us(a);
        }
        break;
    case A_STATUS:                      /* programmed reset */
        a->err &= (uint8_t)~ST_OVR;
        a->cmd &= 0xe0;
        a->irq = false;
        break;
    case A_CMD: {
        bool was_tx_irq = tx_irq_on(a), was_rx_irq = rx_irq_on(a);
        a->cmd = v;
        if (tx_irq_on(a) && !was_tx_irq && a->tdre) a->irq = true;
        if (rx_irq_on(a) && !was_rx_irq && a->rdrf) a->irq = true;
        a->line_seq++;                  /* parity and break live here */
        break;
    }
    case A_CTRL:
        a->ctrl = v;
        a->line_seq++;
        break;
    case A_ES:
        if ((a->ctrl & 15) == 0) { a->ectrl = v & 3; a->line_seq++; }
        break;
    default: break;
    }
}

bool acia_tick(acia_t *a, uint32_t now) {
    bool changed = false;
    if (!a->tdre && after(now, a->tx_at) && ring_space(a->tx)) {
        a->tdre = true; changed = true;
        if (tx_irq_on(a)) a->irq = true;
    }
    if (!a->rdrf && (a->cmd & CMD_DTR) && after(now, a->rx_at)) {
        int b = ring_get(a->rx);
        if (b >= 0) {
            a->rdr = (uint8_t)(b & (0xff >> (8 - acia_data_bits(a))));
            a->rdrf = true;
            a->err |= a->pending_err; a->pending_err = 0;
            a->rx_at = now + acia_char_us(a);
            if (rx_irq_on(a)) a->irq = true;
            changed = true;
        }
    }
    return changed;
}

void acia_set_dcd(acia_t *a, bool on) {
    if (on == a->dcd) return;
    a->dcd = on;
    if (rx_irq_on(a)) a->irq = true;
}

void acia_set_dsr(acia_t *a, bool on) {
    if (on == a->dsr) return;
    a->dsr = on;
    if (rx_irq_on(a)) a->irq = true;
}

void acia_rx_error(acia_t *a, uint8_t bits) { a->pending_err |= bits & (ST_PE | ST_FE | ST_OVR); }
