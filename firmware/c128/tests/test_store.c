/* SPDX-License-Identifier: GPL-3.0-or-later
   Settings journal: defaults, saves, sector rotation, power cuts, bad records. */
#include "check.h"
#include "flash_fake.h"
#include "store.h"
#include <string.h>

static void test_defaults(void) {
    flash_reset();
    CHECK(store_init());
    const settings_t *s = store_get();
    CHECK_EQ(s->link, LINK_DB9);
    CHECK_EQ(s->cts_flow, 0);
    CHECK_EQ(s->modem.echo, 1);
    CHECK_EQ(s->modem.verbose, 1);
    CHECK_EQ(s->modem.telnet, 1);
    CHECK_EQ(s->modem.dcd_mode, 1);
    CHECK_EQ(s->modem.dtr_mode, 2);
    CHECK(!store_ssid()[0]);
    CHECK_EQ(flash_programs, 0);
}

static void test_save_and_reload(void) {
    flash_reset();
    store_init();
    store_set_wifi("HomeNet", "good-password");
    CHECK(store_set_link(LINK_MODEM, 1));
    modem_cfg_t m = store_get()->modem;
    m.echo = 0; m.telnet = 0;
    CHECK(store_set_modem(&m));
    int programs = flash_programs;
    CHECK(store_set_modem(&m));                         /* unchanged: no write */
    CHECK_EQ(flash_programs, programs);
    CHECK(store_init());
    const settings_t *s = store_get();
    CHECK(!strcmp(s->ssid, "HomeNet") && !strcmp(s->password, "good-password"));
    CHECK_EQ(s->link, LINK_MODEM);
    CHECK_EQ(s->cts_flow, 1);
    CHECK_EQ(s->modem.echo, 0);
    CHECK_EQ(s->modem.telnet, 0);
    CHECK_EQ(store_sequence(), 3);
}

static void test_rotation(void) {
    flash_reset();
    store_init();
    for (int i = 0; i < 40; ++i) CHECK(store_set_link((uint8_t)(i & 1), (uint8_t)((i >> 1) & 1)));
    CHECK(flash_erases >= 1);
    CHECK(store_init());
    CHECK_EQ(store_sequence(), 40);
    CHECK_EQ(store_get()->link, 1);
    CHECK_EQ(store_get()->cts_flow, 1);
}

static void test_power_cut(void) {
    flash_reset();
    store_init();
    store_set_wifi("Before", "password-1");
    flash_fail_after = 0;                               /* the next page is cut half way */
    store_set_wifi("After", "password-2");
    CHECK(store_init());
    CHECK(!strcmp(store_ssid(), "Before"));
    store_set_wifi("Again", "password-3");              /* the torn page is skipped */
    CHECK(store_init());
    CHECK(!strcmp(store_ssid(), "Again"));
}

static void test_rejects(void) {
    flash_reset();
    store_init();
    settings_t s = *store_get();
    s.link = 7;
    CHECK(!store_save(&s));
    s = *store_get();
    s.modem.dtr_mode = 1;
    CHECK(!store_save(&s));
    /* A corrupted record is ignored. */
    store_set_wifi("Good", "password-1");
    flash_mem[20] ^= 0x01;
    CHECK(store_init());
    CHECK(!store_ssid()[0]);
}

int main(void) {
    test_defaults();
    test_save_and_reload();
    test_rotation();
    test_power_cut();
    test_rejects();
    printf("test_store: %d checks passed\n", checks);
    return 0;
}
