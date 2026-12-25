/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef C128_NET_FAKE_H
#define C128_NET_FAKE_H
#include "net.h"

typedef struct {
    uint32_t ms, services;
    bool link, radio, time_ok, nodelay, scan_started, forgot, ip_auto, dns_auto;
    uint32_t unix_time;
    int radio_changes, static_calls, tcp_closes;
    char ssid[33];
    uint8_t static_ip[4], static_dns[4];
    bool no_echo;                       /* TCP peers keep what they receive in sent[] */
    uint8_t sent[4096];
    uint32_t sent_len;
} fake_net_t;

extern fake_net_t fake;
void fake_reset(void);
void fake_peer_send(int slot, const uint8_t *d, uint16_t n);
void fake_peer_close(int slot);
void fake_accept(int slot, const uint8_t ip[4], uint16_t rport);
void net_service(void);
#endif
