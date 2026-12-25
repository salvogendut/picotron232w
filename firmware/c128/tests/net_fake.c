/* SPDX-License-Identifier: GPL-3.0-or-later
   Fake network for the host tests: a Wi-Fi link, a DNS table, an NTP clock,
   TCP peers that echo what they receive (or record it), and UDP sockets that
   echo datagrams. */
#include "net_fake.h"
#include "store.h"
#include <stdio.h>
#include <string.h>

fake_net_t fake;

typedef struct { bool open; uint8_t buf[8192]; uint16_t len; bool listen, peer_closed; uint8_t ip[4]; uint16_t rport, lport; } ftcp_t;
typedef struct { bool open; uint16_t port; uint8_t q[4][1600]; uint16_t qlen[4]; uint8_t qip[4][4]; uint16_t qport[4]; int n; } fudp_t;
static ftcp_t tcp[NET_SLOTS];
static fudp_t udp[NET_SLOTS];

void fake_reset(void) {
    memset(&fake, 0, sizeof fake);
    memset(tcp, 0, sizeof tcp); memset(udp, 0, sizeof udp);
    fake.link = true; fake.radio = true;
    fake.unix_time = 1797854400u;      /* 2026-12-21 12:00:00 UTC */
    strcpy(fake.ssid, "HomeNet");
}

void fake_peer_send(int s, const uint8_t *d, uint16_t n) { memcpy(tcp[s].buf + tcp[s].len, d, n); tcp[s].len = (uint16_t)(tcp[s].len + n); }
void fake_peer_close(int s) { tcp[s].peer_closed = true; }
void fake_accept(int s, const uint8_t ip[4], uint16_t rport) { tcp[s].listen = false; memcpy(tcp[s].ip, ip, 4); tcp[s].rport = rport; }

uint32_t net_ms(void) { return fake.ms; }
void net_poll(void) { fake.ms++; }
void net_service(void) { fake.ms++; fake.services++; }
void net_init(void) {}

bool net_link_up(void) { return fake.radio && fake.link; }
int net_station_status(void) { return net_link_up() ? 5 : fake.radio ? 1 : 0; }
bool net_wait_link(uint32_t ms) { uint32_t t0 = fake.ms; while (!net_link_up()) { if (fake.ms - t0 >= ms) return false; net_service(); } return true; }
void net_radio(bool on) { fake.radio = on; fake.radio_changes++; }
int net_join(const char *ssid, const char *password, uint32_t ms) {
    (void)ms;
    store_set_wifi(ssid, password);
    strcpy(fake.ssid, ssid);
    return strcmp(password, "good-password") ? 2 : (fake.link = true, 0);
}
void net_forget(void) { store_set_wifi("", ""); fake.forgot = true; }
const char *net_ssid(void) { return fake.ssid; }
bool net_scan_start(void) { fake.scan_started = true; return true; }
int net_scan_results(net_ap_t *out, int max) {
    if (!fake.scan_started) return -2;
    static const net_ap_t aps[] = { { "HomeNet", false, -40 }, { "Cafe", true, -70 } };
    int n = 2 < max ? 2 : max;
    memcpy(out, aps, sizeof aps[0] * (size_t)n);
    return n;
}

void net_get_ip(int which, uint8_t ip[4]) {
    static const uint8_t v[7][4] = { {0}, {192, 168, 1, 50}, {0}, {255, 255, 255, 0}, {192, 168, 1, 1}, {192, 168, 1, 1}, {8, 8, 8, 8} };
    memcpy(ip, v[which], 4);
}
void net_set_static(bool ip_auto, bool dns_auto, const uint8_t ip[4], const uint8_t mask[4],
                    const uint8_t gw[4], const uint8_t d1[4], const uint8_t d2[4]) {
    (void)mask; (void)gw; (void)d2;
    fake.ip_auto = ip_auto; fake.dns_auto = dns_auto;
    memcpy(fake.static_ip, ip, 4); memcpy(fake.static_dns, d1, 4);
    fake.static_calls++;
}
int net_dns(const char *name, uint8_t ip[4]) {
    if (!strcmp(name, "example.com")) { const uint8_t a[4] = { 93, 184, 216, 34 }; memcpy(ip, a, 4); return 0; }
    if (!strcmp(name, "zero.test")) { memset(ip, 0, 4); return 0; }
    return UNAPI_DNS;
}
bool net_time(uint32_t *t, uint32_t wait_ms) { (void)wait_ms; if (!fake.time_ok) return false; *t = fake.unix_time; return true; }
void net_set_nodelay(bool on) { fake.nodelay = on; }

int net_udp_open(int s, uint16_t port) { if (udp[s].open) return UNAPI_CONN_EXISTS; memset(&udp[s], 0, sizeof udp[s]); udp[s].open = true; udp[s].port = port; return 0; }
void net_udp_close(int s) { udp[s].open = false; udp[s].n = 0; }
bool net_udp_send(int s, const uint8_t ip[4], uint16_t port, const uint8_t *d, uint16_t n) {
    fudp_t *u = &udp[s];
    if (!u->open || u->n == 4) return false;
    memcpy(u->q[u->n], d, n); u->qlen[u->n] = n; memcpy(u->qip[u->n], ip, 4); u->qport[u->n] = port; u->n++;
    return true;
}
bool net_udp_peek(int s, uint16_t *len, uint8_t ip[4], uint16_t *port) {
    fudp_t *u = &udp[s];
    if (!u->n) return false;
    *len = u->qlen[0]; memcpy(ip, u->qip[0], 4); *port = u->qport[0];
    return true;
}
int net_udp_recv(int s, uint8_t *d, uint16_t max, uint8_t ip[4], uint16_t *port) {
    fudp_t *u = &udp[s];
    uint16_t len;
    if (!net_udp_peek(s, &len, ip, port)) return 0;
    uint16_t n = len < max ? len : max;
    memcpy(d, u->q[0], n);
    memmove(u->q[0], u->q[1], sizeof u->q[0] * 3); memmove(u->qlen, u->qlen + 1, 6);
    memmove(u->qip[0], u->qip[1], 12); memmove(u->qport, u->qport + 1, 6);
    u->n--;
    return n;
}

bool net_tcp_connect(int s, const uint8_t ip[4], uint16_t rport, uint16_t lport, uint16_t *bound) {
    if (ip[0] == 10) return false;      /* "unreachable" */
    memset(&tcp[s], 0, sizeof tcp[s]);
    tcp[s].open = true; memcpy(tcp[s].ip, ip, 4); tcp[s].rport = rport; tcp[s].lport = lport;
    *bound = lport;
    return true;
}
bool net_tcp_listen(int s, uint16_t lport) { memset(&tcp[s], 0, sizeof tcp[s]); tcp[s].open = tcp[s].listen = true; tcp[s].lport = lport; return true; }
void net_tcp_close(int s, bool abort) { (void)abort; tcp[s].open = false; fake.tcp_closes++; }
bool net_tcp_info(int s, net_tcp_info_t *i) {
    memset(i, 0, sizeof *i);
    if (!tcp[s].open) return false;
    i->listening = tcp[s].listen; i->has_client = !tcp[s].listen;
    i->state = tcp[s].peer_closed ? 7 : 4;
    i->rx_avail = tcp[s].len; i->tx_free = 5840;
    memcpy(i->rip, tcp[s].ip, 4); i->rport = tcp[s].rport; i->lport = tcp[s].lport;
    return true;
}
int net_tcp_send(int s, const uint8_t *d, uint16_t n) {
    if (!tcp[s].open || tcp[s].listen) return UNAPI_NO_CONN;
    if (tcp[s].peer_closed) return UNAPI_CONN_STATE;
    if (fake.no_echo) { memcpy(fake.sent + fake.sent_len, d, n); fake.sent_len += n; }
    else fake_peer_send(s, d, n);       /* the peer echoes */
    return UNAPI_OK;
}
uint16_t net_tcp_recv(int s, uint8_t *d, uint16_t max) {
    uint16_t n = tcp[s].len < max ? tcp[s].len : max;
    memcpy(d, tcp[s].buf, n);
    memmove(tcp[s].buf, tcp[s].buf + n, tcp[s].len - n);
    tcp[s].len = (uint16_t)(tcp[s].len - n);
    return n;
}
