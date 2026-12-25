/* SPDX-License-Identifier: GPL-3.0-or-later
   Network services the Hayes modem needs (taken from the MSX firmware). net_lwip.c implements them on
   the Pico W / Pico 2 W (CYW43 + lwIP); tests/net_fake.c implements them for
   the host tests. Connection slots are 0..3, as the ESP firmware's four. Calls
   that wait (join, DNS, TCP connect, send) keep the network stack running. */
#ifndef C128_NET_H
#define C128_NET_H
#include <stdbool.h>
#include <stdint.h>

#define NET_SLOTS 4

/* TCP/IP UNAPI error codes. */
enum {
    UNAPI_OK = 0, UNAPI_NOT_IMP, UNAPI_NO_NETWORK, UNAPI_NO_DATA, UNAPI_INV_PARAM,
    UNAPI_QUERY_EXISTS, UNAPI_INV_IP, UNAPI_NO_DNS, UNAPI_DNS, UNAPI_NO_FREE_CONN,
    UNAPI_CONN_EXISTS, UNAPI_NO_CONN, UNAPI_CONN_STATE, UNAPI_BUFFER, UNAPI_LARGE_DGRAM, UNAPI_INV_OPER
};

typedef struct { char ssid[33]; bool open; int16_t rssi; } net_ap_t;

typedef struct {
    bool has_client;            /* TCP connection object exists (active, or accepted passive) */
    bool listening;             /* passive slot still waiting for a client */
    uint8_t state;              /* UNAPI/lwIP TCP state number, 0 = gone */
    uint16_t rx_avail;          /* bytes waiting to be read */
    uint16_t tx_free;           /* bytes that can be sent now */
    uint8_t rip[4];
    uint16_t rport, lport;
} net_tcp_info_t;

void net_init(void);                        /* after cyw43_arch_init */
uint32_t net_ms(void);
void net_poll(void);                        /* one pass of the stack and timers */
void net_service(void);                     /* net_poll plus the rest of core 0's housekeeping */

/* Wi-Fi. Station status codes are the ESP8266 ones the BIOS shows:
   0 idle, 1 connecting, 2 wrong password, 3 no AP found, 4 failed, 5 got IP. */
bool net_link_up(void);
int net_station_status(void);
bool net_wait_link(uint32_t ms);
void net_radio(bool on);
int net_join(const char *ssid, const char *password, uint32_t ms);   /* 0 ok, else 2 */
void net_forget(void);
const char *net_ssid(void);
bool net_scan_start(void);
int net_scan_results(net_ap_t *out, int max);   /* count, -1 running, -2 failed */

/* Addresses: 1 local, 3 mask, 4 gateway, 5 DNS 1, 6 DNS 2 (TCP/IP UNAPI numbering). */
void net_get_ip(int which, uint8_t ip[4]);
void net_set_static(bool ip_auto, bool dns_auto, const uint8_t ip[4], const uint8_t mask[4],
                    const uint8_t gw[4], const uint8_t dns1[4], const uint8_t dns2[4]);
int net_dns(const char *name, uint8_t ip[4]);   /* 0 ok, else UNAPI_DNS */
bool net_time(uint32_t *unix_seconds, uint32_t wait_ms);
void net_set_nodelay(bool nodelay);

/* UDP. */
int net_udp_open(int slot, uint16_t port);      /* 0 ok, else UNAPI error */
void net_udp_close(int slot);
bool net_udp_send(int slot, const uint8_t ip[4], uint16_t port, const uint8_t *d, uint16_t n);
bool net_udp_peek(int slot, uint16_t *len, uint8_t ip[4], uint16_t *port);
int net_udp_recv(int slot, uint8_t *d, uint16_t max, uint8_t ip[4], uint16_t *port);  /* bytes, 0 none */

/* TCP. lport 0 means "pick one"; the chosen port is returned. */
bool net_tcp_connect(int slot, const uint8_t ip[4], uint16_t rport, uint16_t lport, uint16_t *bound);
bool net_tcp_listen(int slot, uint16_t lport);
void net_tcp_close(int slot, bool abort);
bool net_tcp_info(int slot, net_tcp_info_t *info);
int net_tcp_send(int slot, const uint8_t *d, uint16_t n);  /* UNAPI_OK, _BUFFER, _CONN_STATE or _NO_CONN */
uint16_t net_tcp_recv(int slot, uint8_t *d, uint16_t max);
#endif
