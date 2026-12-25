/* SPDX-License-Identifier: GPL-3.0-or-later
   C128 I/O bus service. Core 1 owns the bus, the register table, the 6551
   model and the DB9 UART; core 0 runs the Wi-Fi modem and talks to core 1
   through two byte rings and a few status words.

   Registers, repeated every 8 bytes through the selected page ($DE00 with
   JP2 on I/O1, $DF00 on I/O2):
     +0..+3  6551: data, status / programmed reset, command, control
     +4      PICOTRON link register. Write: bit 0 link (0 DB9, 1 Wi-Fi modem),
             bit 1 DB9 transmitter waits for CTS, bit 7 also keep both as the
             power-on setting (saved in flash). Read: bit 0 link, bit 1 CTS
             flow, bit 2 Wi-Fi board, bit 3 Wi-Fi joined, bit 4 modem online,
             bit 5 DB9 CTS asserted.
     +5, +6  signature 'P' 'T' (a Turbo232 reads FF, a SwiftLink mirrors +1/+2)
     +7      Turbo232 enhanced speed register */
#ifndef C128_BUS_H
#define C128_BUS_H
#include <stdbool.h>
#include <stdint.h>

#define REG_LINK 4
#define REG_SIG1 5
#define REG_SIG2 6
#define LINK_BIT_MODEM 0x01
#define LINK_BIT_CTS 0x02
#define LINK_BIT_SAVE 0x80

typedef struct {
    volatile uint32_t reads, writes;
    volatile uint32_t uart_rx_drops, modem_rx_drops;
    volatile uint32_t c128_resets, link_changes;
} bus_stats_t;

/* Core 0, before bus_start(). wifi=false keeps the link on the DB9. */
void bus_init(bool wifi, uint8_t link, bool cts_flow);
void bus_start(void);                       /* launches core 1 and the state machines */
void bus_core0_poll(void);                  /* applies 6551 line settings to the UART */

/* Modem side, core 0. */
int bus_modem_getc(void);
uint32_t bus_modem_space(void);
bool bus_modem_write(const uint8_t *d, uint32_t n);
void bus_set_modem_state(bool wifi_up, bool online, bool dcd);

void bus_set_link(uint8_t link, bool cts_flow);   /* now and after each C128 reset */
int bus_take_save_request(void);            /* link register bits 0-1 the C128 asked to save, or -1 */
uint8_t bus_link(void);
bool bus_cts_flow(void);
bool bus_dtr(void);
uint32_t bus_baud(void);
bool bus_c128_in_reset(void);
uint32_t bus_reg_snapshot(void);            /* command << 16 | control << 8 | status */
const bus_stats_t *bus_stats(void);
#endif
