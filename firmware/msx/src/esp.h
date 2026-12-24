/* SPDX-License-Identifier: GPL-3.0-or-later
   ESP8266 UNAPI firmware protocol, as spoken by Oduvaldo Pavan Junior's ESP
   UNAPI BIOS and RAM driver at MSX ports 06h/07h. See esp.c. */
#ifndef MSX_ESP_H
#define MSX_ESP_H
#include <stdbool.h>
#include <stdint.h>

/* Persistent settings, as the ESP firmware's ESPConfig plus the Wi-Fi credentials. */
typedef struct {
    uint8_t nagle;              /* 1 = Nagle on ('D'), 0 = TCP_NODELAY ('N') */
    uint8_t always_on;          /* 1 = never turn the radio off */
    uint16_t radio_off_s;       /* idle seconds before the radio goes off, 30..600 */
    uint8_t auto_clock;         /* 0 off, 1 / 2 set the MSX clock at boot, 3 adapter disabled */
    int8_t gmt;                 /* -12..12 hours */
    uint8_t ip_auto, dns_auto;
    uint8_t ip[4], mask[4], gw[4], dns1[4], dns2[4];
} esp_config_t;

/* Platform hooks: esp_emit in main.c (or the tests), the others in store.c. */
void esp_emit(const uint8_t *d, uint32_t n);            /* bytes toward the MSX, kept together */
void esp_save_config(const esp_config_t *c);
void esp_config_defaults(esp_config_t *c);

void esp_init(const esp_config_t *saved);
void esp_feed(uint8_t b);                               /* one byte the MSX wrote to 07h */
void esp_poll(void);                                    /* timers: banner, Ready, radio off */
void esp_msx_reset(void);                               /* drop a half-received command */
const esp_config_t *esp_config(void);
bool esp_busy(void);
#endif
