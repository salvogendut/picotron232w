/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef REV_D_PN_STORE_H
#define REV_D_PN_STORE_H
#include "perrynet.h"
#define PN_STORE_OFFSET (2u*1024u*1024u-8192u)
#define PN_STORE_SECTOR 4096u
#define PN_STORE_PAGE 256u
void pn_store_init(void); /* before core 1, interrupts, radio and bus startup */
const uint8_t *pn_store_flash(void);
bool pn_store_erase(unsigned offset);
bool pn_store_program(unsigned offset,const uint8_t *page);
#endif
