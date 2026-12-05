/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "pn_store.h"
#include "hardware/flash.h"
#include "hardware/sync.h"
#include "pico/stdlib.h"
extern char __flash_binary_end;
const uint8_t *pn_store_flash(void) {
    if((uintptr_t)&__flash_binary_end>XIP_BASE+PN_STORE_OFFSET)return NULL;
    return (const uint8_t *)(XIP_BASE+PN_STORE_OFFSET);
}
bool pn_store_erase(unsigned offset) {
    if(!pn_store_flash() || offset>=8192 || offset%4096)return false;
    uint32_t irq=save_and_disable_interrupts();
    flash_range_erase(PN_STORE_OFFSET+offset,PN_STORE_SECTOR);
    restore_interrupts(irq);return true;
}
bool pn_store_program(unsigned offset,const uint8_t *page) {
    if(!pn_store_flash() || offset>=8192 || offset%256)return false;
    /* copy_to_ram keeps both cores' executable code and normal constants in
       SRAM. Core 1 never reads CYW43 flash resources; its local safety check
       continues during this single-page program. No runtime sector erases. */
    uint32_t irq=save_and_disable_interrupts();
    flash_range_program(PN_STORE_OFFSET+offset,page,PN_STORE_PAGE);
    restore_interrupts(irq);return true;
}
