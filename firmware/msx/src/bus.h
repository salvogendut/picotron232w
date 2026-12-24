/* SPDX-License-Identifier: GPL-3.0-or-later
   MSX I/O bus service. Core 1 owns the bus, the port table, the 16550 model
   and the UART; core 0 talks to it through two byte rings for the ESP UNAPI
   ports and a few status words. */
#ifndef MSX_BUS_H
#define MSX_BUS_H
#include <stdbool.h>
#include <stdint.h>

#define ESP_PORT_DATA 0x06      /* read: data from the "ESP"; write: UART command */
#define ESP_PORT_STATUS 0x07    /* read: status; write: data to the "ESP" */
#define ESP_PORT_F2 0xf2        /* one byte that survives MSX resets (KdL's F2 device) */

typedef struct {
    volatile uint32_t reads, writes;        /* our ports only */
    volatile uint32_t esp_rx_drops;         /* MSX wrote 07h while the ring was full */
    volatile uint32_t esp_underruns;        /* MSX read 06h with nothing queued */
    volatile uint32_t uart_rx_drops;
    volatile uint32_t msx_resets;
} bus_stats_t;

/* Core 0, before bus_start(). wifi=false leaves 06h/07h/F2h undecoded. */
void bus_init(bool wifi, uint8_t uart_base);
void bus_start(void);                       /* launches core 1 and the state machines */
void bus_core0_poll(void);                  /* applies 16550 line settings; call often */

/* ESP channel, core 0 side. */
int bus_esp_getc(void);                     /* byte the MSX wrote to 07h, or -1 */
void bus_esp_discard_input(void);
bool bus_esp_send(const uint8_t *d, uint32_t n);    /* appears at 06h all at once, or not at all */
uint32_t bus_esp_space(void);

void bus_set_uart_base(uint8_t base);       /* 0x80 or 0x20; applied by core 1 */
uint8_t bus_uart_base(void);
uint32_t bus_uart_baud(void);
bool bus_msx_in_reset(void);
const bus_stats_t *bus_stats(void);
#endif
