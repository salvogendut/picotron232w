/* SPDX-License-Identifier: GPL-3.0-or-later
   C128 I/O bus: PIO + DMA answer reads from a 32-entry register table; core 1
   applies the side effects of reads and writes, runs the 6551 model and keeps
   the table current.

   Register table entry: bits 0-7 data, bit 8 DRIVE. The card decodes A0-A4
   inside the selected I/O page, so 32 entries cover it; the eight registers
   repeat every 8 bytes, as on a Turbo232. A 32-bit store updates an entry
   atomically for the DMA reader.

   Timing: c128_rnotify reports a read only after the cycle has ended, so core
   1 updates an entry at the earliest at the end of the cycle that used it.
   The tightest case is two reads of the card in consecutive cycles (the dummy
   and real reads of an indexed read-modify-write instruction): the side
   effect of the first must reach the table within about 500 ns, the PHI1 half
   of the next cycle. on_read() therefore touches only the status entries, and
   every update writes only entries whose value changed (shadow[]).

   Background changes (a byte arriving, TDRE coming back) are made only while
   no read is under way or waiting to be processed. Within an update the data
   entry is written before the status entry that announces it, and the
   interrupt pin last, so a program that reads data after seeing RDRF (or
   after an interrupt) always gets the new byte. */
#include "bus.h"
#include "acia.h"
#include "pins.h"
#include "ring.h"
#include "c128_bus.pio.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "hardware/structs/busctrl.h"
#include "hardware/structs/sio.h"
#include "hardware/timer.h"
#include "hardware/uart.h"
#include "pico/multicore.h"
#include <string.h>

#define RAMFUNC(f) __not_in_flash_func(f)
#define DRIVE (1u << 8)
#define RTS_ROOM 1024u              /* deassert DB9 RTS when less than this is free */

enum { SM_READ = 0, SM_NOTIFY = 1, SM_WRITE = 2 };
#define BUS_PIO pio0

static uint32_t reg_table[32] __attribute__((aligned(128)));

/* DB9: urx filled by core 1 from the UART, utx drained by core 1 into it.
   Modem: mrx filled by core 0 (modem output), mtx drained by core 0. Core 1
   is the only consumer of urx/mrx and the only producer of utx/mtx. */
static uint8_t urx_buf[4096], utx_buf[4096], mrx_buf[8192], mtx_buf[4096];
static ring_t urx, utx, mrx, mtx;
static acia_t acia;

static bool wifi_board;
static uint8_t link_default; static bool cts_default;
static uint8_t link_now; static bool cts_flow_now;
static volatile uint8_t link_pub; static volatile bool cts_flow_pub;
static volatile uint32_t link_req_seq, link_req_val; static uint32_t link_req_seen;
static volatile uint32_t save_seq, save_val; static uint32_t save_seen;
static volatile bool m_wifi_up, m_online, m_dcd;
static bool s_wifi_up, s_online;
static volatile bool dtr_pub, in_reset;
static volatile uint32_t snapshot;
static uint32_t line_seen, line_applied;
static volatile uint32_t line_pub, line_baud, line_fmt;
static bool dirty, rts_now, cts_now, int_now;
static bus_stats_t stats;
static unsigned phase;
static uint16_t shadow[8];          /* value in the table now, 0x100 = not yet written */

#define NOTIFY_EMPTY (1u << (PIO_FSTAT_RXEMPTY_LSB + SM_NOTIFY))
#define WRITE_EMPTY (1u << (PIO_FSTAT_RXEMPTY_LSB + SM_WRITE))

/* True when no read cycle is under way and none waits to be processed, so no
   read sits between its table fetch and its notification. Background changes
   wait for this. A read that starts during the update that follows sees
   either the old or the new values; the update order (data before status,
   interrupt pin last) keeps either answer consistent. */
static inline bool RAMFUNC(bus_quiet)(void) {
    return (sio_hw->gpio_in & (1u << PIN_IORD)) && (BUS_PIO->fstat & NOTIFY_EMPTY);
}

/* ---- register table ------------------------------------------------------ */

static uint8_t RAMFUNC(link_reg)(void) {
    return (uint8_t)((link_now ? LINK_BIT_MODEM : 0) | (cts_flow_now ? LINK_BIT_CTS : 0) | (wifi_board ? 0x04 : 0) |
                     (s_wifi_up ? 0x08 : 0) | (s_online ? 0x10 : 0) | (cts_now ? 0x20 : 0));
}

/* Write register r's four mirrors if its value changed. */
static inline void RAMFUNC(put)(unsigned r, uint8_t v) {
    if (shadow[r] == v) return;
    shadow[r] = v;
    uint32_t e = DRIVE | v;
    reg_table[r] = e; reg_table[r + 8] = e; reg_table[r + 16] = e; reg_table[r + 24] = e;
}

static inline void RAMFUNC(irq_pin)(void) {
    if (acia.irq != int_now) { int_now = acia.irq; gpio_put(PIN_INT_EN, int_now); }
}

static void RAMFUNC(refresh)(void) {
    put(A_DATA, acia.rdr);                  /* before the status that may announce it */
    put(A_CMD, acia.cmd);
    put(A_CTRL, acia.ctrl);
    put(A_ES, acia_peek(&acia, A_ES));
    put(REG_LINK, link_reg());
    put(A_STATUS, acia_peek(&acia, A_STATUS));
    irq_pin();
    dtr_pub = acia_dtr(&acia);
    snapshot = (uint32_t)acia.cmd << 16 | (uint32_t)acia.ctrl << 8 | shadow[A_STATUS];
    dirty = false;
}

static void RAMFUNC(set_link)(uint8_t link, bool cts_flow) {
    if (!wifi_board) link = 0;
    cts_flow_now = cts_flow; cts_flow_pub = cts_flow;
    if (link == link_now) return;
    link_now = link; link_pub = link;
    stats.link_changes++;
    acia_set_rings(&acia, link ? &mrx : &urx, link ? &mtx : &utx);
    ring_drain(link ? &mrx : &urx);     /* nothing stale from the other side */
    acia_set_dcd(&acia, link ? m_dcd : true);
    acia_set_dsr(&acia, true);
}

/* ---- bus events -------------------------------------------------------- */

/* Only data and status reads have side effects, and on the status register
   alone: the table gets the new status first (ACIA_*_READ_KEEPS, checked by
   tests/test_acia.c against the model), then the model catches up. */
static void RAMFUNC(on_read)(uint32_t a) {
    unsigned r = a & 7;
    if (r <= A_STATUS) {
        put(A_STATUS, (uint8_t)(shadow[A_STATUS] & (r == A_STATUS ? ACIA_STATUS_READ_KEEPS : ACIA_DATA_READ_KEEPS)));
        acia_read_done(&acia, r);
        irq_pin();
        dirty = true;                       /* snapshot, later */
    }
    stats.reads++;
}

static void RAMFUNC(on_write)(uint32_t v) {
    unsigned r = (v >> 8) & 7;
    uint8_t d = (uint8_t)v;
    stats.writes++;
    if (r == REG_LINK) {
        set_link(d & LINK_BIT_MODEM, d & LINK_BIT_CTS);
        if (d & LINK_BIT_SAVE) {                /* core 0 writes the flash */
            link_default = link_now; cts_default = cts_flow_now;
            save_val = (link_now ? LINK_BIT_MODEM : 0) | (cts_flow_now ? LINK_BIT_CTS : 0);
            RING_BARRIER();
            save_seq++;
        }
    }
    else if (r != REG_SIG1 && r != REG_SIG2) acia_write(&acia, r, d, time_us_32());
    refresh();
}

static void RAMFUNC(c128_reset)(void) {
    stats.c128_resets++;
    acia_reset(&acia);
    set_link(link_default, cts_default);
    ring_drain(&urx); ring_drain(&mrx);     /* core 1 consumes both; the modem hangs up on core 0 */
    refresh();
}

/* Background work, one short step per call, so that bus events are never
   more than a few hundred nanoseconds from being noticed. */
static void RAMFUNC(housekeeping)(void) {
    uart_hw_t *hw = uart_get_hw(uart0);
    switch (phase++ & 3) {
    case 0: {
        uint32_t in = sio_hw->gpio_in;
        bool reset = !(in & (1u << PIN_RESET));
        if (reset != in_reset) { in_reset = reset; if (reset) c128_reset(); }
        bool cts = !(in & (1u << PIN_CTS));
        if (cts != cts_now) { cts_now = cts; dirty = true; }
        if (link_req_seq != link_req_seen && bus_quiet()) {
            link_req_seen = link_req_seq;
            uint32_t v = link_req_val;
            set_link(v & LINK_BIT_MODEM, v & LINK_BIT_CTS);
            link_default = link_now; cts_default = cts_flow_now;
            refresh();
        }
        if (m_wifi_up != s_wifi_up || m_online != s_online) { s_wifi_up = m_wifi_up; s_online = m_online; dirty = true; }
        if (link_now && m_dcd != acia.dcd && bus_quiet()) { acia_set_dcd(&acia, m_dcd); refresh(); }
        break;
    }
    case 1:
        for (int i = 0; i < 4 && !(hw->fr & UART_UARTFR_RXFE_BITS); ++i) {
            uint32_t dr = hw->dr;
            uint8_t err = (uint8_t)(((dr & UART_UARTDR_OE_BITS) ? ST_OVR : 0) | ((dr & UART_UARTDR_PE_BITS) ? ST_PE : 0) |
                                    ((dr & UART_UARTDR_FE_BITS) ? ST_FE : 0));
            if (!ring_put(&urx, (uint8_t)dr)) { err |= ST_OVR; stats.uart_rx_drops++; }
            if (err && !link_now) acia_rx_error(&acia, err);
        }
        break;
    case 2:
        if (!cts_flow_now || cts_now)
            for (int i = 0; i < 4 && ring_count(&utx) && !(hw->fr & UART_UARTFR_TXFF_BITS); ++i)
                hw->dr = (uint32_t)ring_get(&utx);
        break;
    default: {
        if (acia.line_seq != line_seen) {   /* core 0 applies it: the SDK waits 15 bit times */
            line_seen = acia.line_seq;
            uint32_t b = acia_baud(&acia);
            line_baud = b < 150 ? 150 : b;
            int p = acia_parity(&acia);
            line_fmt = acia_data_bits(&acia) | acia_stop_bits(&acia) << 4 | (uint32_t)(p == 1 ? 1 : p == 2 ? 2 : 0) << 8 |
                       (acia_break(&acia) ? 1u << 12 : 0);
            RING_BARRIER();
            line_pub++;
        }
        bool rts = !link_now && acia_rts(&acia) && ring_space(&urx) >= RTS_ROOM;   /* DB9 idle on the modem link */
        if (rts != rts_now) { rts_now = rts; gpio_put(PIN_RTS, !rts); }
        if (bus_quiet()) {
            if (acia_tick(&acia, time_us_32())) dirty = true;
            if (dirty) refresh();
        }
        break;
    }
    }
}

static void RAMFUNC(core1_main)(void) {
    io_ro_32 *fstat = &BUS_PIO->fstat;
    for (;;) {
        uint32_t f = *fstat;
        if (!(f & NOTIFY_EMPTY)) { on_read(BUS_PIO->rxf[SM_NOTIFY]); continue; }
        if (!(f & WRITE_EMPTY)) { on_write(BUS_PIO->rxf[SM_WRITE]); continue; }
        housekeeping();
    }
}

/* ---- set-up (core 0) ----------------------------------------------------- */

void bus_init(bool wifi, uint8_t link, bool cts_flow) {
    ring_init(&urx, urx_buf, sizeof urx_buf); ring_init(&utx, utx_buf, sizeof utx_buf);
    ring_init(&mrx, mrx_buf, sizeof mrx_buf); ring_init(&mtx, mtx_buf, sizeof mtx_buf);
    acia_init(&acia, &urx, &utx);
    wifi_board = wifi;
    link_default = wifi ? link : 0; cts_default = cts_flow;
    link_now = 0; link_pub = 0;
    m_dcd = true;
    set_link(link_default, cts_default);
    line_seen = acia.line_seq - 1; line_pub = line_applied = 0;

    /* Safe levels first: U1 toward the Pico, interrupt released, LED off. */
    gpio_init(PIN_BUS_DIR); gpio_put(PIN_BUS_DIR, 0); gpio_set_dir(PIN_BUS_DIR, GPIO_OUT);
    gpio_init(PIN_INT_EN); gpio_put(PIN_INT_EN, 0); gpio_set_dir(PIN_INT_EN, GPIO_OUT);
    gpio_init(PIN_WIFI_LED); gpio_put(PIN_WIFI_LED, 0); gpio_set_dir(PIN_WIFI_LED, GPIO_OUT);
    gpio_init(PIN_RTS); gpio_put(PIN_RTS, 1); gpio_set_dir(PIN_RTS, GPIO_OUT);
    gpio_init(PIN_CTS); gpio_set_dir(PIN_CTS, GPIO_IN); gpio_pull_up(PIN_CTS);
    for (unsigned p = PIN_D0; p <= PIN_RESET; ++p) { gpio_init(p); gpio_set_dir(p, GPIO_IN); gpio_disable_pulls(p); }
    /* U2 drives these; the pulls only matter on a bare Pico, where they stop
       floating inputs from looking like C128 bus cycles. */
    gpio_pull_up(PIN_IORD); gpio_pull_up(PIN_IOWR); gpio_pull_up(PIN_RESET); gpio_pull_down(PIN_PHI2);
    cts_now = !gpio_get(PIN_CTS);
    in_reset = !gpio_get(PIN_RESET);
    for (unsigned r = 0; r < 8; ++r) shadow[r] = 0x100;
    for (unsigned i = 0; i < 32; ++i) reg_table[i] = DRIVE | 0xff;
    put(REG_SIG1, 'P');
    put(REG_SIG2, 'T');
    refresh();

    uart_init(uart0, acia_baud(&acia));
    uart_set_hw_flow(uart0, false, false);
    uart_set_fifo_enabled(uart0, true);
    gpio_set_function(PIN_TX, GPIO_FUNC_UART); gpio_set_function(PIN_RX, GPIO_FUNC_UART);

    /* PIO. Loaded before the CYW43 driver, which then takes another PIO block. */
    PIO pio = BUS_PIO;
    for (int sm = SM_READ; sm <= SM_WRITE; ++sm) pio_sm_claim(pio, (uint)sm);
    uint off_r = pio_add_program(pio, &c128_read_program);
    uint off_n = pio_add_program(pio, &c128_rnotify_program);
    uint off_w = pio_add_program(pio, &c128_write_program);

    pio_sm_config c = c128_read_program_get_default_config(off_r);
    sm_config_set_in_pins(&c, PIN_A0);
    sm_config_set_out_pins(&c, PIN_D0, 8);
    sm_config_set_sideset_pins(&c, PIN_BUS_DIR);
    sm_config_set_jmp_pin(&c, PIN_IORD);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_out_shift(&c, true, false, 32);
    pio_sm_init(pio, SM_READ, off_r, &c);
    /* Side-set is optional in c128_read, so the SDK's own exec'd instructions never touch BUS_DIR. */
    pio_sm_set_pins_with_mask(pio, SM_READ, 0, 1u << PIN_BUS_DIR);
    pio_sm_set_pindirs_with_mask(pio, SM_READ, 1u << PIN_BUS_DIR, (1u << PIN_BUS_DIR) | DATA_MASK);
    pio_sm_put(pio, SM_READ, (uint32_t)(uintptr_t)reg_table >> 7);
    pio_sm_exec(pio, SM_READ, pio_encode_pull(false, true));
    pio_sm_exec(pio, SM_READ, pio_encode_mov(pio_x, pio_osr));
    for (unsigned p = PIN_D0; p < PIN_D0 + 8; ++p) pio_gpio_init(pio, p);
    pio_gpio_init(pio, PIN_BUS_DIR);

    c = c128_rnotify_program_get_default_config(off_n);
    sm_config_set_in_pins(&c, PIN_A0);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio, SM_NOTIFY, off_n, &c);

    c = c128_write_program_get_default_config(off_w);
    sm_config_set_in_pins(&c, PIN_D0);
    sm_config_set_jmp_pin(&c, PIN_PHI2);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio, SM_WRITE, off_w, &c);

    /* DMA: A copies "table + 4*register" from the RX FIFO into B's read-address
       trigger; B copies that entry into the TX FIFO and re-arms A. */
    int cha = dma_claim_unused_channel(true), chb = dma_claim_unused_channel(true);
    dma_channel_config ca = dma_channel_get_default_config((uint)cha);
    channel_config_set_transfer_data_size(&ca, DMA_SIZE_32);
    channel_config_set_read_increment(&ca, false);
    channel_config_set_write_increment(&ca, false);
    channel_config_set_dreq(&ca, pio_get_dreq(pio, SM_READ, false));
    channel_config_set_high_priority(&ca, true);
    dma_channel_config cb = dma_channel_get_default_config((uint)chb);
    channel_config_set_transfer_data_size(&cb, DMA_SIZE_32);
    channel_config_set_read_increment(&cb, false);
    channel_config_set_write_increment(&cb, false);
    channel_config_set_dreq(&cb, pio_get_dreq(pio, SM_READ, true));
    channel_config_set_chain_to(&cb, (uint)cha);
    channel_config_set_high_priority(&cb, true);
    dma_channel_configure((uint)chb, &cb, &pio->txf[SM_READ], reg_table, 1, false);
    dma_channel_configure((uint)cha, &ca, &dma_hw->ch[chb].al3_read_addr_trig, &pio->rxf[SM_READ], 1, true);

    /* The table fetch and core 1 win bus arbitration against core 0 and other DMA. */
    busctrl_hw->priority = BUSCTRL_BUS_PRIORITY_DMA_R_BITS | BUSCTRL_BUS_PRIORITY_DMA_W_BITS |
                           BUSCTRL_BUS_PRIORITY_PROC1_BITS;
}

void bus_start(void) {
    multicore_launch_core1(core1_main);
    pio_enable_sm_mask_in_sync(BUS_PIO, (1u << SM_READ) | (1u << SM_NOTIFY) | (1u << SM_WRITE));
}

void bus_core0_poll(void) {
    uint32_t pub = line_pub;
    if (pub == line_applied) return;
    line_applied = pub;
    RING_BARRIER();
    uint32_t fmt = line_fmt, p = (fmt >> 8) & 3;
    uart_set_baudrate(uart0, line_baud);
    uart_set_format(uart0, fmt & 15, (fmt >> 4) & 15,
                    p == 0 ? UART_PARITY_NONE : p == 1 ? UART_PARITY_ODD : UART_PARITY_EVEN);
    uart_set_break(uart0, (fmt >> 12) & 1);
}

int bus_modem_getc(void) { return ring_get(&mtx); }
uint32_t bus_modem_space(void) { return ring_space(&mrx); }
bool bus_modem_write(const uint8_t *d, uint32_t n) { return ring_write(&mrx, d, n); }
void bus_set_modem_state(bool wifi_up, bool online, bool dcd) { m_wifi_up = wifi_up; m_online = online; m_dcd = dcd; }
void bus_set_link(uint8_t link, bool cts_flow) {
    link_req_val = (link ? LINK_BIT_MODEM : 0) | (cts_flow ? LINK_BIT_CTS : 0);
    RING_BARRIER();
    link_req_seq++;
}
int bus_take_save_request(void) {
    uint32_t s = save_seq;
    if (s == save_seen) return -1;
    save_seen = s;
    RING_BARRIER();
    return (int)save_val;
}
uint8_t bus_link(void) { return link_pub; }
bool bus_cts_flow(void) { return cts_flow_pub; }
bool bus_dtr(void) { return dtr_pub; }
uint32_t bus_baud(void) { return line_baud ? line_baud : 300; }
bool bus_c128_in_reset(void) { return in_reset; }
uint32_t bus_reg_snapshot(void) { return snapshot; }
const bus_stats_t *bus_stats(void) { return &stats; }
