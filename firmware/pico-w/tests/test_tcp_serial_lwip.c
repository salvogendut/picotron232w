/* SPDX-License-Identifier: BSD-3-Clause
 * Copyright (c) 2026, salvogendut
 * Real lwIP PCBs, TCP windows and packet delivery on its IPv4 loopback netif.
 * The UART peer echoes each byte with bit 7 inverted. */
#include <assert.h>
#include <stdio.h>
#include "tcp_serial.h"
#include "lwip/init.h"
#include "lwip/netif.h"
#include "lwip/tcp.h"
#include "lwip/timeouts.h"

static uint32_t now;
static struct tcp_pcb *terminal;
static unsigned sent, received;
static bool connected, refused, fin;
static const unsigned total = 16384;

u32_t sys_now(void) { return now; }
static uint8_t sample(unsigned i) { return (uint8_t)(i + i / 256u); }

static err_t on_data(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t error) {
    (void)arg;
    assert(error == ERR_OK);
    if (!p) {
        fin = true;
        assert(tcp_close(pcb) == ERR_OK);
        terminal = NULL;
        return ERR_OK;
    }
    for (struct pbuf *part = p; part; part = part->next) {
        const uint8_t *bytes = part->payload;
        for (unsigned i = 0; i < part->len; ++i)
            assert(bytes[i] == (sample(received++) ^ 0x80));
    }
    tcp_recved(pcb, p->tot_len);
    pbuf_free(p);
    return ERR_OK;
}

static err_t on_connect(void *arg, struct tcp_pcb *pcb, err_t error) {
    (void)arg;
    assert(error == ERR_OK && terminal == pcb);
    connected = true;
    return ERR_OK;
}

static void on_error(void *arg, err_t error) {
    (void)arg;
    assert(error == ERR_RST);
    terminal = NULL;
    refused = true;
}

static void dial(uint16_t port) {
    const ip_addr_t loopback = IPADDR4_INIT_BYTES(127,0,0,1);
    terminal = tcp_new();
    assert(terminal);
    connected = refused = fin = false;
    tcp_recv(terminal, on_data);
    tcp_err(terminal, on_error);
    assert(tcp_connect(terminal, &loopback, port, on_connect) == ERR_OK);
}

static void tick(bool run_uart) {
    ++now;
    sys_check_timeouts();
    netif_poll_all();
    uint32_t request = bridge_load(&bridge_uart.request);
    if (request != bridge_load(&bridge_uart.acknowledge))
        tcp_serial_uart_ack(&bridge_uart, request);
    if (run_uart && serial_owner_of(request) == SERIAL_CLIENT) {
        for (unsigned i = 0; i < 13; ++i) {
            uint8_t byte;
            if (!bridge_read(&bridge_uart.to_uart, &byte)) break;
            byte ^= 0x80;
            assert(bridge_write(&bridge_uart.from_uart, &byte, 1));
        }
        bridge_store(&bridge_uart.drained_tail, bridge_load(&bridge_uart.to_uart.tail));
    }
    tcp_serial_poll(true, now);
}

int main(void) {
    const uint16_t port = 31415;
    lwip_init();
    tcp_serial_enable(port, 9600);
    tick(false);
    assert(bridge_status.listening);
    dial(2323);
    for (unsigned i = 0; i < 1000 && !refused; ++i) tick(false);
    assert(refused);
    for (unsigned round = 0; round < 3; ++round) {
        sent = received = 0;
        dial(port);
        for (unsigned i = 0; i < 1000 && !connected; ++i) tick(false);
        assert(connected);
        uint32_t start = now;
        while (received < total && now - start < 20000) {
            uint8_t buffer[256];
            unsigned n = sizeof buffer;
            if (n > total - sent) n = total - sent;
            if (n > tcp_sndbuf(terminal)) n = tcp_sndbuf(terminal);
            for (unsigned i = 0; i < n; ++i) buffer[i] = sample(sent + i);
            if (n && tcp_write(terminal, buffer, (u16_t)n, TCP_WRITE_FLAG_COPY) == ERR_OK) {
                sent += n;
                tcp_output(terminal);
            }
            tick(now - start >= 1000); /* hold the UART until TCP fills its window */
        }
        assert(received == total && bridge_status.connected);
        assert(tcp_shutdown(terminal, 0, 1) == ERR_OK);
        for (unsigned i = 0; i < 1000 && !fin; ++i) tick(true);
        assert(fin && !bridge_status.connected);
    }
    tcp_serial_disable();
    tick(false);
    dial(port);
    for (unsigned i = 0; i < 1000 && !refused; ++i) tick(false);
    assert(refused && !bridge_status.listening);
    puts("TCP/RS232: real lwIP IPv4 loopback PASS (port selection, three 16 KiB duplex transfers, window stalls and shutdown)");
}
