/* SPDX-License-Identifier: GPL-3.0-or-later
   16550 register model, as an MSX driver sees it: a read returns peek(),
   then read_done() applies the side effects. */
#include "check.h"
#include "u16550.h"

static uint8_t rxb[4096], txb[4096];
static ring_t rx, tx;
static u16550_t u;

static uint8_t rd(unsigned reg) { uint8_t v = u16550_peek(&u, reg); u16550_read_done(&u, reg); return v; }

int main(void) {
    ring_init(&rx, rxb, sizeof rxb); ring_init(&tx, txb, sizeof txb);
    u16550_init(&u, &rx, &tx);

    /* Reset state: 9600 8N1, THR empty, no interrupt pending, FIFO off. */
    CHECK_EQ(u16550_baud(&u), 9600);
    CHECK_EQ(rd(U_LCR), 0x03);
    CHECK_EQ(rd(U_LSR), LSR_THRE | LSR_TEMT);
    CHECK_EQ(rd(U_IIR), 0x01);
    CHECK_EQ(u16550_data_bits(&u), 8); CHECK_EQ(u16550_stop_bits(&u), 1); CHECK_EQ(u16550_parity(&u), 0);

    /* Detection as msx-ram-serial's FOSSIL driver does it: scratch register round trip. */
    u16550_write(&u, U_SCR, 0xaa); CHECK_EQ(rd(U_SCR), 0xaa);
    u16550_write(&u, U_SCR, 0x55); CHECK_EQ(rd(U_SCR), 0x55);

    /* Divisor latch: 115200 / 1 and back; 7E2. */
    uint32_t seq = u.line_seq;
    u16550_write(&u, U_LCR, 0x80);
    u16550_write(&u, U_RBR, 1); u16550_write(&u, U_IER, 0);
    CHECK_EQ(rd(U_RBR), 1); CHECK_EQ(rd(U_IER), 0);
    u16550_write(&u, U_LCR, 0x1e);
    CHECK_EQ(u16550_baud(&u), 115200);
    CHECK_EQ(u16550_data_bits(&u), 7); CHECK_EQ(u16550_stop_bits(&u), 2); CHECK_EQ(u16550_parity(&u), 2);
    CHECK(u.line_seq != seq);
    u16550_write(&u, U_LCR, 0x80); u16550_write(&u, U_RBR, 0x0c); u16550_write(&u, U_IER, 0x00);
    u16550_write(&u, U_LCR, 0x03);
    CHECK_EQ(u16550_baud(&u), 9600);

    /* Transmit: bytes go to the ring; THRE drops once less than 16 bytes fit. */
    u16550_write(&u, U_RBR, 'A');
    CHECK_EQ(ring_count(&tx), 1);
    CHECK_EQ(rd(U_LSR) & (LSR_THRE | LSR_TEMT), LSR_THRE);
    while (ring_space(&tx) >= 16) u16550_write(&u, U_RBR, 'x');
    CHECK_EQ(rd(U_LSR) & LSR_THRE, 0);
    u16550_write(&u, U_IIR, 0x05);                  /* FCR: enable FIFO, clear TX */
    CHECK_EQ(ring_count(&tx), 0);
    CHECK_EQ(rd(U_IIR) & 0xc0, 0xc0);

    /* Receive: DR, read pops, and THRE interrupt identification. */
    ring_put(&rx, 'h'); ring_put(&rx, 'i');
    CHECK(rd(U_LSR) & LSR_DR);
    CHECK_EQ(rd(U_RBR), 'h'); CHECK_EQ(rd(U_RBR), 'i');
    CHECK_EQ(rd(U_LSR) & LSR_DR, 0);
    CHECK_EQ(rd(U_RBR), 0);                         /* empty: nothing popped */
    u16550_write(&u, U_IER, 0x03);
    ring_put(&rx, 'z');
    CHECK_EQ(rd(U_IIR) & 0x0f, 0x04);               /* data available beats THRE */
    rd(U_RBR);
    CHECK_EQ(rd(U_IIR) & 0x0f, 0x02);               /* THRE, cleared by reading IIR */
    CHECK_EQ(rd(U_IIR) & 0x0f, 0x01);
    u16550_write(&u, U_RBR, 'q'); u16550_tx_drained(&u);
    CHECK_EQ(rd(U_IIR) & 0x0f, 0x02);

    /* Line errors: reported once, highest priority, cleared by reading LSR. */
    u16550_write(&u, U_IER, 0x07);
    u16550_rx_error(&u, LSR_FE | LSR_OE);
    CHECK_EQ(rd(U_IIR) & 0x0f, 0x06);
    uint8_t lsr = rd(U_LSR);
    CHECK_EQ(lsr & (LSR_FE | LSR_OE | LSR_FIFOERR), LSR_FE | LSR_OE | LSR_FIFOERR);
    CHECK_EQ(rd(U_LSR) & (LSR_FE | LSR_OE), 0);
    u16550_write(&u, U_IIR, 0x07);                  /* clear both FIFOs */

    /* Modem status: CTS from the DB9, DSR and DCD always on; delta bits clear on read. */
    u16550_write(&u, U_IER, 0x08);
    u16550_set_cts(&u, true);
    CHECK_EQ(rd(U_IIR) & 0x0f, 0x00);
    CHECK_EQ(rd(U_MSR), 0x10 | 0x20 | 0x80 | 0x01);
    CHECK_EQ(rd(U_MSR), 0x10 | 0x20 | 0x80);
    u16550_set_cts(&u, false);
    CHECK_EQ(rd(U_MSR), 0x20 | 0x80 | 0x01);

    /* RTS output and loopback (TX feeds RX, modem outputs feed inputs). */
    u16550_write(&u, U_MCR, 0x02);
    CHECK(u16550_rts(&u)); CHECK(!u16550_loopback(&u));
    rd(U_MSR);
    u16550_write(&u, U_MCR, 0x13);                  /* loopback, RTS, DTR */
    CHECK(!u16550_rts(&u)); CHECK(u16550_loopback(&u));
    CHECK_EQ(rd(U_MSR) & 0xf0, 0x30);
    u16550_write(&u, U_RBR, 0x5a);
    CHECK_EQ(ring_count(&tx), 0);
    CHECK_EQ(rd(U_RBR), 0x5a);
    u16550_write(&u, U_MCR, 0x00);

    /* Break and MSX reset. */
    u16550_write(&u, U_LCR, 0x43); CHECK(u16550_break(&u));
    ring_put(&rx, 1); u16550_write(&u, U_RBR, 2);
    u16550_reset(&u);
    CHECK(!u16550_break(&u)); CHECK_EQ(ring_count(&rx), 0); CHECK_EQ(ring_count(&tx), 0);
    CHECK_EQ(u16550_baud(&u), 9600); CHECK_EQ(rd(U_IER), 0); CHECK_EQ(rd(U_SCR), 0);

    printf("test_u16550: %d checks passed\n", checks);
    return 0;
}
