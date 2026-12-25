/* SPDX-License-Identifier: GPL-3.0-or-later
   8 KB of NOR flash in RAM: erase sets a sector to FF, programming can only
   clear bits. flash_fail_after makes a program stop half way, like a power cut. */
#include "flash_fake.h"
#include <string.h>

uint8_t flash_mem[STORE_SIZE];
int flash_erases, flash_programs, flash_fail_after = -1;

void flash_reset(void) { memset(flash_mem, 0xff, sizeof flash_mem); flash_erases = flash_programs = 0; flash_fail_after = -1; }
const uint8_t *store_flash(void) { return flash_mem; }

bool store_erase(unsigned offset) {
    if (offset >= STORE_SIZE || offset % STORE_SECTOR) return false;
    memset(flash_mem + offset, 0xff, STORE_SECTOR);
    flash_erases++;
    return true;
}

bool store_program(unsigned offset, const uint8_t *page) {
    if (offset >= STORE_SIZE || offset % STORE_PAGE) return false;
    unsigned n = STORE_PAGE;
    if (flash_fail_after >= 0) {
        if (flash_fail_after == 0) n = STORE_PAGE / 2;      /* power lost mid-page */
        flash_fail_after--;
    }
    for (unsigned i = 0; i < n; ++i) flash_mem[offset + i] &= page[i];
    flash_programs++;
    return true;
}
