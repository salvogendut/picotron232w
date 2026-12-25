/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef C128_FLASH_FAKE_H
#define C128_FLASH_FAKE_H
#include "store.h"
extern uint8_t flash_mem[STORE_SIZE];
extern int flash_erases, flash_programs, flash_fail_after;
void flash_reset(void);
#endif
