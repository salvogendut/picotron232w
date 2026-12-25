/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "store.h"
#include "hardware/flash.h"
#include "hardware/sync.h"
#include "pico/stdlib.h"

#define STORE_OFFSET (PICO_FLASH_SIZE_BYTES - STORE_SIZE)
extern char __flash_binary_end;

const uint8_t *store_flash(void) {
    if ((uintptr_t)&__flash_binary_end > XIP_BASE + STORE_OFFSET) return NULL;
    return (const uint8_t *)(XIP_BASE + STORE_OFFSET);
}

/* Only core 0 runs these, with its interrupts off. Core 1 executes from RAM
   and never reads flash, so it keeps answering the C128. */
bool store_erase(unsigned offset) {
    if (!store_flash() || offset >= STORE_SIZE || offset % STORE_SECTOR) return false;
    uint32_t irq = save_and_disable_interrupts();
    flash_range_erase(STORE_OFFSET + offset, STORE_SECTOR);
    restore_interrupts(irq);
    return true;
}

bool store_program(unsigned offset, const uint8_t *page) {
    if (!store_flash() || offset >= STORE_SIZE || offset % STORE_PAGE) return false;
    uint32_t irq = save_and_disable_interrupts();
    flash_range_program(STORE_OFFSET + offset, page, STORE_PAGE);
    restore_interrupts(irq);
    return true;
}
