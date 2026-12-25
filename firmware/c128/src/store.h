/* SPDX-License-Identifier: GPL-3.0-or-later
   Settings journal in the last 8 KB of flash: two 4 KB sectors of 256-byte
   records. Each save appends a record with a higher sequence number; when a
   sector is full the other one is erased and used. The newest valid record is
   loaded at boot, so a power cut during a save keeps the previous settings.
   The firmware runs from RAM (copy_to_ram), so the C128 bus keeps working
   while core 0 writes the flash. Same journal as the MSX firmware. */
#ifndef C128_STORE_H
#define C128_STORE_H
#include <stdbool.h>
#include <stdint.h>
#include "modem.h"

#define STORE_SECTOR 4096u
#define STORE_PAGE 256u
#define STORE_SIZE (2u * STORE_SECTOR)

enum { LINK_DB9 = 0, LINK_MODEM = 1 };

typedef struct {
    modem_cfg_t modem;
    char ssid[33];
    char password[65];
    uint8_t link;               /* power-on link of the 6551: LINK_DB9 or LINK_MODEM (console, link register bit 7) */
    uint8_t cts_flow;           /* 1 = the DB9 transmitter waits for CTS */
} settings_t;

void settings_defaults(settings_t *s);
bool store_init(void);          /* false: flash not usable, defaults in use */
const settings_t *store_get(void);
bool store_save(const settings_t *s);
const char *store_ssid(void);
const char *store_password(void);
void store_set_wifi(const char *ssid, const char *password);
bool store_set_link(uint8_t link, uint8_t cts_flow);
bool store_set_modem(const modem_cfg_t *c);
uint32_t store_sequence(void);

/* Flash access, store_flash.c on the Pico, a RAM array in the host tests. */
const uint8_t *store_flash(void);
bool store_erase(unsigned offset);
bool store_program(unsigned offset, const uint8_t *page);
#endif
