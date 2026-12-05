/* SPDX-License-Identifier: BSD-3-Clause
 * Copyright (c) 2026, salvogendut
 * One raw IPv4 TCP client owns the DB9. lwIP runs in polling mode on core 0. */
#include "tcp_serial.h"
#include "lwip/tcp.h"
#include <string.h>

_Static_assert(BRIDGE_SIZE >= TCP_WND, "a full TCP receive window must fit");
tcp_serial_uart bridge_uart;
tcp_serial_status bridge_status;
static struct tcp_pcb *listener, *client;
static uint32_t credited_tail, retry_at, drain_started;
static bool received_fin, draining, retry_bind;

static void request_uart(enum serial_owner owner) {
    uint32_t next = (bridge_load(&bridge_uart.request) & ~3u) + 4u;
    bridge_store(&bridge_uart.request, next | owner);
}

static bool uart_ready(void) {
    return bridge_load(&bridge_uart.acknowledge) == bridge_load(&bridge_uart.request);
}

static void forget_client(void) {
    client = NULL;
    bridge_status.connected = false;
    bridge_status.peer_port = 0;
    memset(bridge_status.peer, 0, sizeof bridge_status.peer);
    received_fin = false;
    draining = false;
    request_uart(SERIAL_LISTEN);
}

static void client_error(void *arg, err_t error) {
    (void)arg;
    (void)error;
    ++bridge_status.net_errors;
    forget_client(); /* lwIP already freed the PCB */
}

static void close_client(bool graceful) {
    tcp_err(client, NULL);
    tcp_recv(client, NULL);
    if (!graceful || tcp_close(client) != ERR_OK) tcp_abort(client);
    forget_client();
}

static err_t receive(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t error) {
    (void)arg;
    (void)pcb;
    if (!p) {
        received_fin = true;
        return ERR_OK;
    }
    if (error != ERR_OK) return error;
    if (!uart_ready() || p->tot_len > bridge_free(&bridge_uart.to_uart)) return ERR_MEM;
    for (struct pbuf *part = p; part; part = part->next)
        bridge_write(&bridge_uart.to_uart, part->payload, part->len);
    pbuf_free(p);
    return ERR_OK;
}

static err_t accept_client(void *arg, struct tcp_pcb *pcb, err_t error) {
    (void)arg;
    if (!pcb) return ERR_VAL;
    if (error != ERR_OK || client) {
        tcp_abort(pcb);
        return ERR_ABRT;
    }
    client = pcb;
    tcp_nagle_disable(pcb);
    tcp_recv(pcb, receive);
    tcp_err(pcb, client_error);
    memcpy(bridge_status.peer, &ip_2_ip4(&pcb->remote_ip)->addr, 4);
    bridge_status.peer_port = pcb->remote_port;
    bridge_status.connected = true;
    credited_tail = 0;
    request_uart(SERIAL_CLIENT);
    return ERR_OK;
}

void tcp_serial_network_down(void) {
    if (listener) {
        tcp_accept(listener, NULL);
        tcp_close(listener);
        listener = NULL;
    }
    if (client) close_client(false);
    bridge_status.listening = false;
    retry_bind = false;
}

void tcp_serial_disable(void) {
    tcp_serial_network_down();
    bridge_status.enabled = false;
    request_uart(SERIAL_CPC);
}

void tcp_serial_enable(uint16_t port, uint32_t baud) {
    bridge_status.port = port;
    bridge_status.enabled = true;
    bridge_store(&bridge_uart.baud, baud);
    request_uart(SERIAL_LISTEN);
}

static bool listen_on_port(void) {
    struct tcp_pcb *pcb = tcp_new();
    if (!pcb) return false;
    if (tcp_bind(pcb, IP_ADDR_ANY, bridge_status.port) == ERR_OK)
        listener = tcp_listen(pcb);
    if (!listener) {
        tcp_abort(pcb);
        return false;
    }
    tcp_accept(listener, accept_client);
    bridge_status.listening = true;
    return true;
}

void tcp_serial_poll(bool online, uint32_t now) {
    if (!bridge_status.enabled) return;
    if (!online) {
        tcp_serial_network_down();
        return;
    }
    if (!uart_ready()) return;
    if (!listener && (!retry_bind || (int32_t)(now - retry_at) >= 0)) {
        retry_bind = !listen_on_port();
        if (retry_bind) {
            ++bridge_status.net_errors;
            retry_at = now + 1000;
        }
    }
    if (!client) return;
    /* Credit only bytes core 1 actually delivered to the UART FIFO. */
    uint32_t tail = bridge_load(&bridge_uart.to_uart.tail);
    uint16_t delivered = (uint16_t)(tail - credited_tail);
    if (delivered) {
        tcp_recved(client, delivered);
        bridge_status.to_serial += delivered;
        credited_tail = tail;
    }
    /* Peek a contiguous slice. A short send window or ERR_MEM leaves the
       unsent bytes in place for another poll. tcp_write copies on success. */
    bridge_ring *rx = &bridge_uart.from_uart;
    uint32_t start = bridge_load(&rx->tail);
    unsigned offset = start & (BRIDGE_SIZE - 1);
    size_t n = bridge_count(rx);
    if (n > BRIDGE_SIZE - offset) n = BRIDGE_SIZE - offset;
    if (n > tcp_sndbuf(client)) n = tcp_sndbuf(client);
    if (n) {
        err_t err = tcp_write(client, rx->data + offset, (u16_t)n, TCP_WRITE_FLAG_COPY);
        if (err == ERR_OK) {
            bridge_store(&rx->tail, start + n);
            bridge_status.to_tcp += n;
            tcp_output(client);
        } else if (err != ERR_MEM) {
            ++bridge_status.net_errors;
            close_client(false);
            return;
        }
    }
    /* A FIN drains received data even at 300 baud. Give a stalled TCP
       reader up to five more seconds for already buffered serial output. */
    if (received_fin && credited_tail == bridge_load(&bridge_uart.to_uart.head) &&
        bridge_load(&bridge_uart.drained_tail) == credited_tail) {
        if (!draining) { draining = true; drain_started = now; }
        if (!bridge_count(rx)) close_client(true);
        else if ((uint32_t)(now - drain_started) >= 5000) close_client(false);
    }
}
