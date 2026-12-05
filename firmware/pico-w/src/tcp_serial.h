/* SPDX-License-Identifier: BSD-3-Clause
 * Copyright (c) 2026, salvogendut */
#ifndef PICOTRON_TCP_SERIAL_H
#define PICOTRON_TCP_SERIAL_H

#include "bridge.h"

enum serial_owner { SERIAL_CPC, SERIAL_LISTEN, SERIAL_CLIENT };

/* Core 0 publishes a new generation for every mode or client change, then
   leaves both rings alone until core 1 has flushed the UART and queues. */
typedef struct {
    bridge_ring to_uart, from_uart;
    uint32_t request, acknowledge, baud;
    uint32_t drained_tail, rx_dropped, uart_errors;
} tcp_serial_uart;

static inline enum serial_owner serial_owner_of(uint32_t generation) {
    return (enum serial_owner)(generation & 3u);
}
/* Core 1 publishes this only after resetting the hardware FIFO. */
static inline void tcp_serial_uart_ack(tcp_serial_uart *uart, uint32_t generation) {
    bridge_clear(&uart->to_uart);
    bridge_clear(&uart->from_uart);
    bridge_store(&uart->drained_tail, 0);
    bridge_store(&uart->acknowledge, generation);
}

typedef struct {
    bool enabled, listening, connected;
    uint16_t port, peer_port;
    uint8_t peer[4];
    uint32_t to_serial, to_tcp, net_errors;
} tcp_serial_status;

extern tcp_serial_uart bridge_uart;
extern tcp_serial_status bridge_status;

/* Network-side functions run only on core 0. */
void tcp_serial_enable(uint16_t port, uint32_t baud);
void tcp_serial_disable(void);
void tcp_serial_network_down(void);
void tcp_serial_poll(bool online, uint32_t now);

#endif
