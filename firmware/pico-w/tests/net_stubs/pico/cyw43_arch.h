#ifndef PN_TEST_CYW_H
#define PN_TEST_CYW_H
#include "lwip/netif.h"
#define CYW43_ITF_STA 0
#define CYW43_LINK_UP 3
#define CYW43_LINK_NONET -2
typedef struct { struct netif netif[1]; } cyw43_t;
extern cyw43_t cyw43_state;
int cyw43_wifi_get_rssi(cyw43_t *,int32_t *);
int cyw43_wifi_get_bssid(cyw43_t *,uint8_t *);
#endif
