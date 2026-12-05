#ifndef WIFI_TEST_ARCH_H
#define WIFI_TEST_ARCH_H
#include <stdbool.h>
#include <stdint.h>
#include "lwip/ip4_addr.h"
#define CYW43_ITF_STA 0
#define CYW43_LINK_DOWN 0
#define CYW43_LINK_UP 3
#define CYW43_AUTH_OPEN 0
#define CYW43_AUTH_WPA2_AES_PSK 0x00400004
struct netif { uint8_t hwaddr[6]; ip4_addr_t ip, mask, gw; };
#define netif_ip4_addr(n) (&(n)->ip)
#define netif_ip4_netmask(n) (&(n)->mask)
#define netif_ip4_gw(n) (&(n)->gw)
typedef struct { unsigned itf_state; struct netif netif[2]; } cyw43_t;
extern cyw43_t cyw43_state;
typedef struct {
    uint8_t bssid[6], ssid[32], ssid_len;
    uint16_t channel;
    int16_t rssi;
} cyw43_ev_scan_result_t;
typedef struct { int scan_type; } cyw43_wifi_scan_options_t;
int cyw43_arch_init(void);
void cyw43_arch_enable_sta_mode(void);
void cyw43_arch_deinit(void);
void cyw43_arch_poll(void);
int cyw43_wifi_scan(cyw43_t *, cyw43_wifi_scan_options_t *, void *,
                   int (*)(void *, const cyw43_ev_scan_result_t *));
bool cyw43_wifi_scan_active(cyw43_t *);
int cyw43_tcpip_link_status(cyw43_t *, int);
int cyw43_arch_wifi_connect_async(const char *, const char *, uint32_t);
#endif
