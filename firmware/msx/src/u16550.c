/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "u16550.h"

#ifndef MSX_RAMFUNC
#define MSX_RAMFUNC(f) f
#endif

#define DLAB(u) ((u)->lcr & 0x80)
#define THR_ROOM 16u    /* THRE means "a 16-byte FIFO's worth fits" */

void u16550_init(u16550_t *u, ring_t *rx, ring_t *tx) {
    u->rx = rx; u->tx = tx; u->line_seq = 0;
    u16550_reset(u);
}

void u16550_reset(u16550_t *u) {
    u->ier = 0; u->lcr = 0x03; u->mcr = 0; u->scr = 0; u->fcr = 0;
    u->dll = 12; u->dlm = 0;                /* 9600 bps until software sets it */
    u->lsr_err = 0; u->msr_delta = 0; u->thre_int = false; u->tx_idle = true;
    ring_drain(u->rx); ring_clear_local(u->tx);
    u->msr_in = 0;
    u16550_set_cts(u, u->cts);
    u->msr_delta = 0;
    u->line_seq++;
}

static uint8_t MSX_RAMFUNC(modem_inputs)(const u16550_t *u) {
    if (u->mcr & 0x10) {                    /* loopback: outputs feed inputs */
        uint8_t m = u->mcr;
        return (uint8_t)(((m & 0x02) ? 0x10 : 0) | ((m & 0x01) ? 0x20 : 0) |
                         ((m & 0x04) ? 0x40 : 0) | ((m & 0x08) ? 0x80 : 0));
    }
    /* DSR and DCD are not wired on the DB9: report them asserted. */
    return (uint8_t)((u->cts ? 0x10 : 0) | 0x20 | 0x80);
}

static void MSX_RAMFUNC(update_inputs)(u16550_t *u) {
    uint8_t now = modem_inputs(u), old = u->msr_in, d = 0;
    if ((now ^ old) & 0x10) d |= 0x01;
    if ((now ^ old) & 0x20) d |= 0x02;
    if ((old & 0x40) && !(now & 0x40)) d |= 0x04;
    if ((now ^ old) & 0x80) d |= 0x08;
    u->msr_delta |= d; u->msr_in = now;
}

static uint8_t MSX_RAMFUNC(lsr)(const u16550_t *u) {
    uint8_t v = u->lsr_err;
    if (ring_count(u->rx)) v |= LSR_DR;
    if (ring_space(u->tx) >= THR_ROOM) v |= LSR_THRE;
    if (!ring_count(u->tx) && u->tx_idle) v |= LSR_TEMT;
    if ((u->fcr & 1) && u->lsr_err) v |= LSR_FIFOERR;
    return v;
}

static uint8_t MSX_RAMFUNC(iir)(const u16550_t *u) {
    uint8_t fifo = (u->fcr & 1) ? 0xc0 : 0;
    if ((u->ier & 0x04) && (u->lsr_err & 0x1e)) return fifo | 0x06;
    if ((u->ier & 0x01) && ring_count(u->rx)) return fifo | 0x04;
    if ((u->ier & 0x02) && u->thre_int) return fifo | 0x02;
    if ((u->ier & 0x08) && (u->msr_delta & 0x0f)) return fifo | 0x00;
    return fifo | 0x01;
}

uint8_t MSX_RAMFUNC(u16550_peek)(const u16550_t *u, unsigned reg) {
    switch (reg & 7) {
    case U_RBR: { if (DLAB(u)) return u->dll; int b = ring_peek(u->rx); return b < 0 ? 0 : (uint8_t)b; }
    case U_IER: return DLAB(u) ? u->dlm : (uint8_t)(u->ier & 0x0f);
    case U_IIR: return iir(u);
    case U_LCR: return u->lcr;
    case U_MCR: return (uint8_t)(u->mcr & 0x1f);
    case U_LSR: return lsr(u);
    case U_MSR: return (uint8_t)(u->msr_in | u->msr_delta);
    default:    return u->scr;
    }
}

void MSX_RAMFUNC(u16550_read_done)(u16550_t *u, unsigned reg) {
    switch (reg & 7) {
    case U_RBR: if (!DLAB(u)) (void)ring_get(u->rx); break;
    case U_IIR: if ((iir(u) & 0x0f) == 0x02) u->thre_int = false; break;
    case U_LSR: u->lsr_err = 0; break;
    case U_MSR: u->msr_delta = 0; break;
    default: break;
    }
}

void MSX_RAMFUNC(u16550_write)(u16550_t *u, unsigned reg, uint8_t v) {
    switch (reg & 7) {
    case U_RBR:
        if (DLAB(u)) { u->dll = v; u->line_seq++; break; }
        if (u->mcr & 0x10) { if (!ring_put(u->rx, v)) u->lsr_err |= LSR_OE; }
        else (void)ring_put(u->tx, v);      /* a full 4 KB ring drops, as a full FIFO would */
        u->thre_int = false;
        break;
    case U_IER:
        if (DLAB(u)) { u->dlm = v; u->line_seq++; break; }
        if (!(u->ier & 0x02) && (v & 0x02) && ring_space(u->tx) >= THR_ROOM) u->thre_int = true;
        u->ier = v & 0x0f;
        break;
    case U_IIR:                             /* FCR */
        u->fcr = v & 0xc9;
        if (v & 0x02) ring_drain(u->rx);
        if (v & 0x04) ring_clear_local(u->tx);
        break;
    case U_LCR: u->lcr = v; u->line_seq++; break;
    case U_MCR: u->mcr = v & 0x1f; update_inputs(u); break;
    case U_SCR: u->scr = v; break;
    default: break;                         /* LSR/MSR writes: factory test only */
    }
}

void MSX_RAMFUNC(u16550_set_cts)(u16550_t *u, bool asserted) { u->cts = asserted; update_inputs(u); }
void MSX_RAMFUNC(u16550_rx_error)(u16550_t *u, uint8_t bits) { u->lsr_err |= bits & 0x1e; }
void MSX_RAMFUNC(u16550_tx_drained)(u16550_t *u) { if (u->ier & 0x02) u->thre_int = true; }
bool u16550_rts(const u16550_t *u) { return (u->mcr & 0x02) && !(u->mcr & 0x10); }
bool u16550_loopback(const u16550_t *u) { return (u->mcr & 0x10) != 0; }
bool u16550_break(const u16550_t *u) { return (u->lcr & 0x40) != 0; }
uint32_t u16550_baud(const u16550_t *u) {
    uint32_t div = (uint32_t)u->dlm << 8 | u->dll;
    return 115200u / (div ? div : 1u);
}
unsigned u16550_data_bits(const u16550_t *u) { return 5u + (u->lcr & 3u); }
unsigned u16550_stop_bits(const u16550_t *u) { return (u->lcr & 4) ? 2u : 1u; }
int u16550_parity(const u16550_t *u) {
    if (!(u->lcr & 0x08)) return 0;
    return (u->lcr & 0x10) ? 2 : 1;         /* stick parity is not supported by the PL011 */
}
