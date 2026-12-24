/* SPDX-License-Identifier: GPL-3.0-or-later
   Settings journal: survives reboots, wraps between the two sectors, and a
   power cut during a save always leaves the previous settings loadable. */
#include "check.h"
#include "flash_fake.h"
#include "store.h"
#include <string.h>

void esp_emit(const uint8_t *d, uint32_t n) { (void)d; (void)n; }

static settings_t with_gmt(int g) { settings_t s = *store_get(); s.esp.gmt = (int8_t)g; return s; }

int main(void) {
    flash_reset();
    CHECK(store_init());
    CHECK_EQ(store_get()->uart_base, 0x80);
    CHECK_EQ(store_get()->esp.always_on, 1);
    CHECK_EQ(store_get()->esp.ip_auto, 1);
    CHECK_EQ(flash_erases, 0);                      /* blank flash needs no erase */

    store_set_wifi("Lab", "secret-pass");
    store_set_uart_base(0x20);
    CHECK(store_init());
    CHECK(!strcmp(store_ssid(), "Lab")); CHECK(!strcmp(store_password(), "secret-pass"));
    CHECK_EQ(store_get()->uart_base, 0x20);

    /* Saving identical settings writes nothing. */
    int programs = flash_programs;
    store_set_uart_base(0x20);
    CHECK_EQ(flash_programs, programs);

    /* Bad values are refused. */
    settings_t bad = *store_get(); bad.uart_base = 0x40;
    CHECK(!store_save(&bad));
    bad = *store_get(); bad.esp.gmt = 13;
    CHECK(!store_save(&bad));

    /* 50 saves: wraps through both sectors several times; each reboot finds the newest. */
    for (int i = 0; i < 50; ++i) {
        settings_t s = with_gmt(i % 25 - 12);
        CHECK(store_save(&s));
        if (i % 7 == 0) CHECK(store_init());
        CHECK_EQ(store_get()->esp.gmt, i % 25 - 12);
    }
    CHECK_EQ(flash_erases, 2);                      /* 52 records = 3.25 sectors; the second starts blank */
    CHECK(store_init());
    CHECK_EQ(store_get()->esp.gmt, 49 % 25 - 12);
    CHECK(!strcmp(store_ssid(), "Lab"));

    /* Power cut in the middle of a save: the previous record wins at boot. */
    int before = store_get()->esp.gmt;
    flash_fail_after = 0;
    settings_t s = with_gmt(5);
    CHECK(!store_save(&s));                         /* read-back check fails */
    CHECK(store_init());
    CHECK_EQ(store_get()->esp.gmt, before);
    /* The half-written page is skipped and the next save works. */
    s = with_gmt(6);
    CHECK(store_save(&s));
    CHECK(store_init());
    CHECK_EQ(store_get()->esp.gmt, 6);

    /* Power cut on the first page after erasing the older sector: both sectors
       full, so the next save erases sector 0. The newest record in sector 1 wins. */
    flash_reset();
    CHECK(store_init());
    for (int i = 0; i < 32; ++i) { s = with_gmt(i % 2 ? 3 : 4); CHECK(store_save(&s)); }
    CHECK_EQ(flash_erases, 0);
    CHECK_EQ(store_get()->esp.gmt, 3);
    flash_fail_after = 0;
    s = with_gmt(-9);
    CHECK(!store_save(&s));
    CHECK_EQ(flash_erases, 1);
    CHECK(store_init());
    CHECK_EQ(store_get()->esp.gmt, 3);
    s = with_gmt(-9);
    CHECK(store_save(&s));
    CHECK(store_init());
    CHECK_EQ(store_get()->esp.gmt, -9);

    /* Corrupt record (bad CRC) is ignored. */
    flash_reset();
    store_init();
    s = with_gmt(-7); store_save(&s);
    s = with_gmt(8); store_save(&s);
    flash_mem[STORE_PAGE + 20] ^= 0x01;             /* second record */
    CHECK(store_init());
    CHECK_EQ(store_get()->esp.gmt, -7);

    printf("test_store: %d checks passed\n", checks);
    return 0;
}
