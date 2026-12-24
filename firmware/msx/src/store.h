/* SPDX-License-Identifier: GPL-3.0-or-later
   Settings journal in the last 8 KB of flash: two 4 KB sectors of 256-byte
   records. Each save appends a record with a higher sequence number; when a
   sector is full the other one is erased and used. The newest valid record is
   loaded at boot, so a power cut during a save keeps the previous settings.
   The firmware runs from RAM (copy_to_ram), so the MSX bus keeps working
   while core 0 writes the flash. */
#ifndef MSX_STORE_H
#define MSX_STORE_H
#include <stdbool.h>
#include <stdint.h>
#include "esp.h"

#define STORE_SECTOR 4096u
#define STORE_PAGE 256u
#define STORE_SIZE (2u * STORE_SECTOR)

typedef struct {
    esp_config_t esp;
    char ssid[33];
    char password[65];
    uint8_t uart_base;          /* 0x80 (default) or 0x20 */
} settings_t;

void settings_defaults(settings_t *s);
bool store_init(void);          /* false: flash not usable, defaults in use */
const settings_t *store_get(void);
bool store_save(const settings_t *s);
const char *store_ssid(void);
const char *store_password(void);
void store_set_wifi(const char *ssid, const char *password);
void store_set_uart_base(uint8_t base);
uint32_t store_sequence(void);

/* Flash access, store_flash.c on the Pico, a RAM array in the host tests. */
const uint8_t *store_flash(void);
bool store_erase(unsigned offset);
bool store_program(unsigned offset, const uint8_t *page);
#endif
