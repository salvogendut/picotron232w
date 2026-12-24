/* SPDX-License-Identifier: GPL-3.0-or-later
   MSX I/O bus: PIO + DMA answer reads from a 256-entry port table; core 1
   applies the side effects of reads and writes and keeps the table current.

   Port table entry: bits 0-7 data, bit 8 DRIVE. Entries without DRIVE are not
   ours and the card stays off the data bus. A 32-bit store updates an entry
   atomically for the DMA reader.

   Timing: msx_rnotify reports a read only after /RD has risen, so core 1
   updates an entry at the earliest at the end of the cycle that used it. The
   next read of the same port is at least one Z80 instruction later (an INIR
   loop at 3.58 MHz reads every 5.9 us; core 1 needs well under 1 us). */
#include "bus.h"
#include "pins.h"
#include "ring.h"
#include "u16550.h"
#include "msx_bus.pio.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "hardware/structs/busctrl.h"
#include "hardware/structs/sio.h"
#include "hardware/uart.h"
#include "pico/multicore.h"
#include <string.h>

#define RAMFUNC(f) __not_in_flash_func(f)
#define DRIVE (1u << 8)

enum { SM_READ = 0, SM_NOTIFY = 1, SM_WRITE = 2 };
#define BUS_PIO pio0

static uint32_t port_table[256] __attribute__((aligned(1024)));

/* ESP channel: m2e filled by core 1 (07h writes), read by core 0;
   e2m filled by core 0, read by core 1 (06h reads). */
static uint8_t m2e_buf[4096], e2m_buf[8192];   /* one command is at most 2151 bytes */
static ring_t m2e, e2m;
static bool esp_enabled, esp_underrun;
static uint32_t e2m_seen;
static uint8_t f2_value = 0xff;     /* power-on value; MSX resets keep it */

/* DB9 UART. */
static uint8_t urx_buf[4096], utx_buf[4096];
static ring_t urx, utx;
static u16550_t uart;
static volatile uint8_t uart_base_now, uart_base_req;
static uint32_t line_seen, line_applied;
static volatile uint32_t line_pub, line_baud, line_fmt;
static bool uart_dirty, tx_was_busy, rts_now, cts_now;

static bus_stats_t stats;
static volatile bool in_reset;
static bool e2m_pub_has, rbr_pub_has, esp_dirty;
static unsigned phase;

#define NOTIFY_EMPTY (1u << (PIO_FSTAT_RXEMPTY_LSB + SM_NOTIFY))
#define WRITE_EMPTY (1u << (PIO_FSTAT_RXEMPTY_LSB + SM_WRITE))

/* True when no read cycle is under way and none waits to be processed. A
   change made right after this returns true lands in the table before the
   DMA can fetch it for a read that starts now (that takes 10+ cycles after
   IORD falls), so the read sees the new value and core 1 knows which value
   each read returned. Only background updates need this: updates made in
   answer to a read happen before the next read can start. */
static inline bool RAMFUNC(bus_quiet)(void) {
    return (sio_hw->gpio_in & (1u << PIN_IORD)) && (BUS_PIO->fstat & NOTIFY_EMPTY);
}

/* ---- port table ------------------------------------------------------ */

static void RAMFUNC(esp_refresh)(void) {
    uint32_t t = e2m.tail, h = e2m.head;
    bool has = h != t;
    RING_BARRIER();
    port_table[ESP_PORT_DATA] = DRIVE | (has ? e2m.buf[t & e2m.mask] : 0xffu);
    e2m_pub_has = has;
    port_table[ESP_PORT_STATUS] = DRIVE | (has ? 0x01u : 0) | (h - t > e2m.mask - 64 ? 0x04u : 0) |
                                  0x08u | (esp_underrun ? 0x10u : 0);   /* bit 3: quick receive */
}

static void RAMFUNC(uart_refresh)(void) {
    uint32_t b = uart_base_now;
    for (unsigned r = 0; r < 8; ++r) port_table[(b + r) & 0xff] = DRIVE | u16550_peek(&uart, r);
    rbr_pub_has = !(uart.lcr & 0x80) && ring_count(uart.rx);
    uart_dirty = false;
}

/* ---- bus events -------------------------------------------------------- */

static void RAMFUNC(on_read)(uint32_t a) {
    if (esp_enabled && (a == ESP_PORT_DATA || a == ESP_PORT_STATUS)) {
        stats.reads++;
        if (a == ESP_PORT_DATA) {
            /* Pop only the byte the read was actually given. */
            if (e2m_pub_has) (void)ring_get(&e2m);
            else { esp_underrun = true; stats.esp_underruns++; }
        } else esp_underrun = false;    /* the status read reported it */
        e2m_seen = e2m.head; esp_dirty = false;
        esp_refresh();
        return;
    }
    uint32_t r = (a - uart_base_now) & 0xff;
    if (r < 8) {
        stats.reads++;
        if (r != U_RBR || (uart.lcr & 0x80) || rbr_pub_has) u16550_read_done(&uart, r);
        uart_refresh();
    }
}

static void RAMFUNC(on_write)(uint32_t v) {
    uint32_t a = (v >> 8) & 0xff, d = v & 0xff;
    if (esp_enabled) {
        if (a == ESP_PORT_STATUS) {
            stats.writes++;
            if (!ring_put(&m2e, (uint8_t)d)) stats.esp_rx_drops++;
            return;
        }
        if (a == ESP_PORT_DATA) {
            stats.writes++;
            if (d == 20) { ring_drain(&e2m); esp_underrun = false; esp_refresh(); }
            return;     /* 0-9 select the ESP UART speed: nothing to do here */
        }
        if (a == ESP_PORT_F2) {
            stats.writes++;
            f2_value = (uint8_t)d; port_table[ESP_PORT_F2] = DRIVE | d;
            return;
        }
    }
    uint32_t r = (a - uart_base_now) & 0xff;
    if (r < 8) {
        stats.writes++;
        u16550_write(&uart, r, (uint8_t)d);
        if (r == U_MCR) {
            bool rts = u16550_rts(&uart);
            if (rts != rts_now) { rts_now = rts; gpio_put(PIN_RTS, !rts); }
        }
        uart_refresh();
    }
}

static void RAMFUNC(msx_reset)(void) {
    stats.msx_resets++;
    u16550_reset(&uart);
    if (rts_now) { rts_now = false; gpio_put(PIN_RTS, 1); }
    ring_drain(&e2m); esp_underrun = false; e2m_seen = e2m.head;
    if (esp_enabled) esp_refresh();
    uart_refresh();
}

/* Background work, one short step per call, so that bus events are never
   more than a few hundred nanoseconds from being noticed. */
static void RAMFUNC(housekeeping)(void) {
    uart_hw_t *hw = uart_get_hw(uart0);
    switch (phase++ & 3) {
    case 0: {
        uint32_t in = sio_hw->gpio_in;
        bool reset = !(in & (1u << PIN_RESET));
        if (reset != in_reset) { in_reset = reset; if (reset) msx_reset(); }
        bool cts = !(in & (1u << PIN_CTS));
        if (cts != cts_now) { cts_now = cts; u16550_set_cts(&uart, cts); uart_dirty = true; }
        if (esp_enabled && (esp_dirty || e2m.head != e2m_seen)) {
            esp_dirty = true;
            if (bus_quiet()) { e2m_seen = e2m.head; esp_dirty = false; esp_refresh(); }
        }
        break;
    }
    case 1:
        for (int i = 0; i < 4 && !(hw->fr & UART_UARTFR_RXFE_BITS); ++i) {
            uint32_t dr = hw->dr;
            uint8_t err = (uint8_t)(((dr & UART_UARTDR_OE_BITS) ? LSR_OE : 0) | ((dr & UART_UARTDR_PE_BITS) ? LSR_PE : 0) |
                                    ((dr & UART_UARTDR_FE_BITS) ? LSR_FE : 0) | ((dr & UART_UARTDR_BE_BITS) ? LSR_BI : 0));
            if (!ring_put(&urx, (uint8_t)dr)) { err |= LSR_OE; stats.uart_rx_drops++; }
            if (err) u16550_rx_error(&uart, err);
            uart_dirty = true;
        }
        break;
    case 2: {
        for (int i = 0; i < 4 && ring_count(&utx) && !(hw->fr & UART_UARTFR_TXFF_BITS); ++i) {
            hw->dr = (uint32_t)ring_get(&utx);
            tx_was_busy = true; uart_dirty = true;
        }
        bool idle = !ring_count(&utx) && !(hw->fr & UART_UARTFR_BUSY_BITS);
        if (idle != uart.tx_idle) { uart.tx_idle = idle; uart_dirty = true; }
        if (tx_was_busy && !ring_count(&utx)) { tx_was_busy = false; u16550_tx_drained(&uart); uart_dirty = true; }
        break;
    }
    default:
        if (uart.line_seq != line_seen) {   /* core 0 applies it: the SDK waits 15 bit times */
            line_seen = uart.line_seq;
            line_baud = u16550_baud(&uart);
            line_fmt = u16550_data_bits(&uart) | u16550_stop_bits(&uart) << 4 |
                       (uint32_t)u16550_parity(&uart) << 8 | (u16550_break(&uart) ? 1u << 12 : 0);
            RING_BARRIER();
            line_pub++;
        }
        if (uart_base_req != uart_base_now) {
            for (unsigned r = 0; r < 8; ++r) port_table[(uart_base_now + r) & 0xff] = 0;
            uart_base_now = uart_base_req; uart_dirty = true;
        }
        if (uart_dirty && bus_quiet()) uart_refresh();
        break;
    }
}

static void RAMFUNC(core1_main)(void) {
    io_ro_32 *fstat = &BUS_PIO->fstat;
    for (;;) {
        uint32_t f = *fstat;
        if (!(f & NOTIFY_EMPTY)) { on_read(BUS_PIO->rxf[SM_NOTIFY] & 0xff); continue; }
        if (!(f & WRITE_EMPTY)) { on_write(BUS_PIO->rxf[SM_WRITE]); continue; }
        housekeeping();
    }
}

/* ---- set-up (core 0) ----------------------------------------------------- */

void bus_init(bool wifi, uint8_t uart_base) {
    ring_init(&m2e, m2e_buf, sizeof m2e_buf); ring_init(&e2m, e2m_buf, sizeof e2m_buf);
    ring_init(&urx, urx_buf, sizeof urx_buf); ring_init(&utx, utx_buf, sizeof utx_buf);
    u16550_init(&uart, &urx, &utx);
    esp_enabled = wifi;
    uart_base_now = uart_base_req = uart_base;
    memset(port_table, 0, sizeof port_table);
    if (wifi) { esp_refresh(); port_table[ESP_PORT_F2] = DRIVE | f2_value; }
    uart_refresh();
    line_seen = uart.line_seq; line_pub = line_applied = 0;

    /* Safe levels first: U1 toward the Pico, /WAIT released, LED off. */
    gpio_init(PIN_BUS_DIR); gpio_put(PIN_BUS_DIR, 1); gpio_set_dir(PIN_BUS_DIR, GPIO_OUT);
    gpio_init(PIN_WAIT_EN); gpio_put(PIN_WAIT_EN, 0); gpio_set_dir(PIN_WAIT_EN, GPIO_OUT);
    gpio_init(PIN_WIFI_LED); gpio_put(PIN_WIFI_LED, 0); gpio_set_dir(PIN_WIFI_LED, GPIO_OUT);
    gpio_init(PIN_RTS); gpio_put(PIN_RTS, 1); gpio_set_dir(PIN_RTS, GPIO_OUT);
    gpio_init(PIN_CTS); gpio_set_dir(PIN_CTS, GPIO_IN); gpio_pull_up(PIN_CTS);
    for (unsigned p = PIN_D0; p <= PIN_RESET; ++p) { gpio_init(p); gpio_set_dir(p, GPIO_IN); gpio_disable_pulls(p); }
    /* U3 drives these; the pull-ups only matter on a bare Pico, where they stop
       floating inputs from looking like MSX bus cycles. */
    gpio_pull_up(PIN_IORD); gpio_pull_up(PIN_IOWR); gpio_pull_up(PIN_RESET);
    cts_now = !gpio_get(PIN_CTS); u16550_set_cts(&uart, cts_now);
    in_reset = !gpio_get(PIN_RESET);

    uart_init(uart0, u16550_baud(&uart));
    uart_set_hw_flow(uart0, false, false);
    uart_set_fifo_enabled(uart0, true);
    gpio_set_function(PIN_TX, GPIO_FUNC_UART); gpio_set_function(PIN_RX, GPIO_FUNC_UART);

    /* PIO. Loaded before the CYW43 driver, which then takes another PIO block. */
    PIO pio = BUS_PIO;
    for (int sm = SM_READ; sm <= SM_WRITE; ++sm) pio_sm_claim(pio, (uint)sm);
    uint off_r = pio_add_program(pio, &msx_read_program);
    uint off_n = pio_add_program(pio, &msx_rnotify_program);
    uint off_w = pio_add_program(pio, &msx_write_program);

    pio_sm_config c = msx_read_program_get_default_config(off_r);
    sm_config_set_in_pins(&c, PIN_A0);
    sm_config_set_out_pins(&c, PIN_D0, 8);
    sm_config_set_sideset_pins(&c, PIN_BUS_DIR);
    sm_config_set_jmp_pin(&c, PIN_IORD);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_out_shift(&c, true, false, 32);
    pio_sm_init(pio, SM_READ, off_r, &c);
    /* Side-set is optional in msx_read, so the SDK's own exec'd instructions never touch BUS_DIR. */
    pio_sm_set_pins_with_mask(pio, SM_READ, 1u << PIN_BUS_DIR, 1u << PIN_BUS_DIR);
    pio_sm_set_pindirs_with_mask(pio, SM_READ, 1u << PIN_BUS_DIR, (1u << PIN_BUS_DIR) | DATA_MASK);
    pio_sm_put(pio, SM_READ, (uint32_t)(uintptr_t)port_table >> 10);
    pio_sm_exec(pio, SM_READ, pio_encode_pull(false, true));
    pio_sm_exec(pio, SM_READ, pio_encode_mov(pio_x, pio_osr));
    for (unsigned p = PIN_D0; p < PIN_D0 + 8; ++p) pio_gpio_init(pio, p);
    pio_gpio_init(pio, PIN_BUS_DIR);

    c = msx_rnotify_program_get_default_config(off_n);
    sm_config_set_in_pins(&c, PIN_A0);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio, SM_NOTIFY, off_n, &c);

    c = msx_write_program_get_default_config(off_w);
    sm_config_set_in_pins(&c, PIN_D0);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio, SM_WRITE, off_w, &c);

    /* DMA: A copies "table + 4*address" from the RX FIFO into B's read-address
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
    dma_channel_configure((uint)chb, &cb, &pio->txf[SM_READ], port_table, 1, false);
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

int bus_esp_getc(void) { return ring_get(&m2e); }
void bus_esp_discard_input(void) { ring_drain(&m2e); }
bool bus_esp_send(const uint8_t *d, uint32_t n) { return ring_write(&e2m, d, n); }
uint32_t bus_esp_space(void) { return ring_space(&e2m); }
void bus_set_uart_base(uint8_t base) { uart_base_req = base; }
uint8_t bus_uart_base(void) { return uart_base_now; }
uint32_t bus_uart_baud(void) { return u16550_baud(&uart); }
bool bus_msx_in_reset(void) { return in_reset; }
const bus_stats_t *bus_stats(void) { return &stats; }
