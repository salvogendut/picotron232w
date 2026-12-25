/* SPDX-License-Identifier: GPL-3.0-or-later
   6551 / Turbo232 model: register behaviour, rates, pacing and interrupts. */
#include "acia.h"
#include "check.h"
#include <string.h>

static uint8_t rxb[256], txb[256], rx2b[256], tx2b[256];
static ring_t rx, tx, rx2, tx2;
static acia_t a;

static void setup(void) {
    ring_init(&rx, rxb, sizeof rxb); ring_init(&tx, txb, sizeof txb);
    ring_init(&rx2, rx2b, sizeof rx2b); ring_init(&tx2, tx2b, sizeof tx2b);
    acia_init(&a, &rx, &tx);
}

static uint8_t rd(unsigned r) { uint8_t v = acia_peek(&a, r); acia_read_done(&a, r); return v; }

static void test_reset_state(void) {
    setup();
    CHECK_EQ(acia_peek(&a, A_STATUS), ST_TDRE);         /* DCD and DSR asserted read 0 */
    CHECK_EQ(acia_peek(&a, A_CMD), 0);
    CHECK_EQ(acia_peek(&a, A_CTRL), 0);
    CHECK_EQ(acia_peek(&a, A_ES), 0x04);                /* control 0000: enhanced speed active */
    CHECK_EQ(acia_baud(&a), 230400);
    CHECK(!acia_dtr(&a) && !acia_rts(&a));
}

static void test_rates(void) {
    setup();
    static const uint32_t want[16] = { 230400, 100, 150, 219, 269, 300, 600, 1200, 2400, 3600, 4800, 7200,
                                       9600, 14400, 19200, 38400 };
    for (unsigned n = 0; n < 16; ++n) {
        acia_write(&a, A_CTRL, (uint8_t)(0x10 | n), 0);
        CHECK_EQ(acia_baud(&a), want[n]);
    }
    /* Turbo232 enhanced speed only while control selects it. */
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_ES, 0x01, 0);
    CHECK_EQ(acia_peek(&a, A_ES), 0x00);
    CHECK_EQ(acia_baud(&a), 38400);
    acia_write(&a, A_CTRL, 0x10, 0);
    acia_write(&a, A_ES, 0x01, 0);
    CHECK_EQ(acia_peek(&a, A_ES), 0x05);
    CHECK_EQ(acia_baud(&a), 115200);
    acia_write(&a, A_ES, 0x02, 0);
    CHECK_EQ(acia_baud(&a), 57600);
    /* Format: 7 data bits, even parity, two stop bits. */
    acia_write(&a, A_CTRL, 0x1e | 0x20 | 0x80, 0);
    acia_write(&a, A_CMD, 0x60 | 0x0b, 0);
    CHECK_EQ(acia_data_bits(&a), 7);
    CHECK_EQ(acia_stop_bits(&a), 2);
    CHECK_EQ(acia_parity(&a), 2);
    CHECK_EQ(acia_char_us(&a), (1 + 7 + 1 + 2) * 1000000 / 19200 + 1);
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_CMD, 0x0b, 0);
    CHECK_EQ(acia_char_us(&a), 261);                   /* 10 bits at 38400 */
}

static void test_receive_pacing(void) {
    setup();
    acia_write(&a, A_CTRL, 0x1f, 0);                    /* 38400 */
    acia_tick(&a, 1);
    ring_put(&rx, 'A');
    CHECK(!acia_tick(&a, 2));                           /* DTR off: receiver disabled */
    acia_write(&a, A_CMD, 0x09, 10);                    /* DTR, RX IRQ on, RTS on, no TX IRQ */
    ring_put(&rx, 'B');
    CHECK(acia_tick(&a, 20));
    uint8_t st = rd(A_STATUS);
    CHECK(st & ST_RDRF);
    CHECK(st & ST_IRQ);
    CHECK(!(acia_peek(&a, A_STATUS) & ST_IRQ));         /* reading status clears IRQ */
    CHECK_EQ(rd(A_DATA), 'A');
    CHECK(!(acia_peek(&a, A_STATUS) & ST_RDRF));
    CHECK(!acia_tick(&a, 100));                         /* next byte waits one character time */
    CHECK(acia_tick(&a, 20 + 261));
    CHECK_EQ(rd(A_DATA), 'B');
    /* Unread data is not overwritten: the ring keeps the rest. */
    ring_put(&rx, 'C'); ring_put(&rx, 'D');
    acia_tick(&a, 1000);
    acia_tick(&a, 5000);
    CHECK_EQ(rd(A_DATA), 'C');
    acia_tick(&a, 10000);
    CHECK_EQ(rd(A_DATA), 'D');
    /* RX IRQ disabled (bit 1): RDRF still sets, no IRQ. */
    rd(A_STATUS);
    acia_write(&a, A_CMD, 0x0b, 20000);
    ring_put(&rx, 'E');
    acia_tick(&a, 21000);
    st = rd(A_STATUS);
    CHECK((st & ST_RDRF) && !(st & ST_IRQ));
    /* Word length masks the data. */
    acia_write(&a, A_CTRL, 0x1f | 0x40, 22000);       /* 6 bits */
    rd(A_DATA);
    ring_put(&rx, 0xff);
    acia_tick(&a, 30000);
    CHECK_EQ(rd(A_DATA), 0x3f);
}

static void test_errors_and_programmed_reset(void) {
    setup();
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_CMD, 0x09, 0);
    acia_rx_error(&a, ST_FE | ST_OVR);
    ring_put(&rx, 'x');
    acia_tick(&a, 10);
    uint8_t st = rd(A_STATUS);
    CHECK_EQ(st & (ST_FE | ST_OVR | ST_PE), ST_FE | ST_OVR);
    acia_write(&a, A_STATUS, 0, 20);                    /* programmed reset: overrun off, command bits 0-4 off */
    st = acia_peek(&a, A_STATUS);
    CHECK_EQ(st & (ST_FE | ST_OVR), ST_FE);
    CHECK_EQ(acia_peek(&a, A_CMD), 0x00);
    rd(A_DATA);                                         /* reading data clears the rest */
    CHECK_EQ(acia_peek(&a, A_STATUS) & 7, 0);
    acia_write(&a, A_CMD, 0xeb, 30);
    acia_write(&a, A_STATUS, 0, 40);
    CHECK_EQ(acia_peek(&a, A_CMD), 0xe0);               /* parity bits survive */
    acia_write(&a, A_CTRL, 0x9f, 50);
    acia_write(&a, A_STATUS, 0, 60);
    CHECK_EQ(acia_peek(&a, A_CTRL), 0x9f);              /* control register untouched */
}

static void test_transmit(void) {
    setup();
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_DATA, 'n', 0);                     /* DTR and RTS off: ignored */
    CHECK_EQ(ring_count(&tx), 0);
    acia_write(&a, A_CMD, 0x0b, 0);
    acia_write(&a, A_DATA, 'h', 100);
    CHECK_EQ(ring_count(&tx), 1);
    CHECK(!(acia_peek(&a, A_STATUS) & ST_TDRE));
    CHECK(!acia_tick(&a, 101));
    CHECK(acia_tick(&a, 100 + 27));                     /* first byte: straight to the shifter */
    CHECK(acia_peek(&a, A_STATUS) & ST_TDRE);
    acia_write(&a, A_DATA, 'i', 130);                   /* second waits for the first to finish */
    CHECK(!acia_tick(&a, 300));
    CHECK(acia_tick(&a, 100 + 261));
    acia_write(&a, A_DATA, '!', 700);                   /* 'i' left the shifter at 622 */
    CHECK(!acia_tick(&a, 700 + 26));
    CHECK(acia_tick(&a, 700 + 27));
    CHECK_EQ(ring_get(&tx), 'h');
    CHECK_EQ(ring_get(&tx), 'i');
    CHECK_EQ(ring_get(&tx), '!');
    /* TDRE stays low while the transmit ring is full. */
    for (int i = 0; i < 300; ++i) ring_put(&tx, 'f');
    acia_write(&a, A_DATA, 'z', 1000);
    CHECK(!acia_tick(&a, 100000));
    ring_get(&tx);
    CHECK(acia_tick(&a, 100001));
    /* Break: nothing is sent. */
    ring_init(&tx, txb, sizeof txb);
    acia_write(&a, A_CMD, 0x0f, 200000);
    CHECK(acia_break(&a));
    acia_write(&a, A_DATA, 'b', 200001);
    CHECK_EQ(ring_count(&tx), 0);
}

static void test_tx_irq(void) {
    setup();
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_CMD, 0x07, 0);                     /* DTR, RX IRQ off, TX IRQ on */
    CHECK(acia_peek(&a, A_STATUS) & ST_IRQ);            /* TDRE already set */
    rd(A_STATUS);
    acia_write(&a, A_DATA, 'q', 10);
    CHECK(!(acia_peek(&a, A_STATUS) & ST_IRQ));
    acia_tick(&a, 100);
    CHECK_EQ(acia_peek(&a, A_STATUS) & (ST_IRQ | ST_TDRE), ST_IRQ | ST_TDRE);
    rd(A_STATUS);
    acia_write(&a, A_CMD, 0x0b, 200);                   /* TX IRQ off */
    acia_write(&a, A_DATA, 'r', 300);
    acia_tick(&a, 1000);
    CHECK(!(acia_peek(&a, A_STATUS) & ST_IRQ));
}

static void test_modem_lines(void) {
    setup();
    acia_write(&a, A_CMD, 0x09, 0);
    acia_set_dcd(&a, false);
    uint8_t st = rd(A_STATUS);
    CHECK((st & ST_DCD) && (st & ST_IRQ));              /* DCD high = no carrier */
    acia_set_dcd(&a, false);
    CHECK(!(acia_peek(&a, A_STATUS) & ST_IRQ));         /* no change, no interrupt */
    acia_set_dcd(&a, true);
    st = rd(A_STATUS);
    CHECK(!(st & ST_DCD) && (st & ST_IRQ));
    acia_set_dsr(&a, false);
    CHECK(acia_peek(&a, A_STATUS) & ST_DSR);
}

static void test_ring_switch(void) {
    setup();
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_CMD, 0x0b, 0);
    acia_set_rings(&a, &rx2, &tx2);
    acia_write(&a, A_DATA, 'm', 10);
    CHECK_EQ(ring_count(&tx), 0);
    CHECK_EQ(ring_get(&tx2), 'm');
    ring_put(&rx, 'u'); ring_put(&rx2, 'w');
    acia_tick(&a, 100);
    CHECK_EQ(rd(A_DATA), 'w');
}

static void test_hardware_reset(void) {
    setup();
    acia_write(&a, A_CTRL, 0x1f, 0);
    acia_write(&a, A_CMD, 0x09, 0);
    ring_put(&rx, 'k');
    acia_tick(&a, 10);
    uint32_t seq = a.line_seq;
    acia_reset(&a);
    CHECK_EQ(acia_peek(&a, A_STATUS), ST_TDRE);
    CHECK_EQ(acia_peek(&a, A_CTRL), 0);
    CHECK(a.line_seq != seq);
}

/* bus.c updates the status entry with these masks before the model runs. */
static void test_read_masks(void) {
    uint32_t seed = 12345;
    for (int i = 0; i < 20000; ++i) {
        setup();
        seed = seed * 1103515245u + 12345u;
        acia_write(&a, A_CTRL, (uint8_t)(seed >> 8), 0);
        acia_write(&a, A_CMD, (uint8_t)(seed >> 16) | 1, 0);
        if (seed & 0x10000000u) acia_rx_error(&a, (uint8_t)(seed >> 24));
        if (seed & 0x20000000u) ring_put(&rx, 'r');
        if (seed & 0x40000000u) acia_write(&a, A_DATA, 'w', 1);
        if (seed & 0x80000000u) acia_set_dcd(&a, false);
        acia_tick(&a, seed & 0xffff);
        unsigned reg = (seed >> 3) & 1;
        uint8_t before = acia_peek(&a, A_STATUS);
        acia_read_done(&a, reg);
        CHECK_EQ(acia_peek(&a, A_STATUS), before & (reg == A_STATUS ? ACIA_STATUS_READ_KEEPS : ACIA_DATA_READ_KEEPS));
    }
}

int main(void) {
    test_read_masks();
    test_reset_state();
    test_rates();
    test_receive_pacing();
    test_errors_and_programmed_reset();
    test_transmit();
    test_tx_irq();
    test_modem_lines();
    test_ring_switch();
    test_hardware_reset();
    printf("test_acia: %d checks passed\n", checks);
    return 0;
}
