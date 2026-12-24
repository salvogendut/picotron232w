/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "store.h"
#include <string.h>

#define MAGIC "PMX1"
/* Record: magic[4] seq[4] cfg_size[2] esp_config_t ssid[33] password[65] uart_base ... crc[2] at 254 */
#define OFF_CFG 10u

static settings_t cur;
static bool valid, usable;
static uint32_t seq;
static unsigned cursor, limit;

static uint16_t crc16(const uint8_t *p, unsigned n) {
    uint16_t c = 0xffff;
    while (n--) {
        c ^= (uint16_t)(*p++ << 8);
        for (int i = 0; i < 8; ++i) c = (uint16_t)((c & 0x8000) ? (c << 1) ^ 0x1021 : c << 1);
    }
    return c;
}
static uint32_t get32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static void put32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }

void esp_config_defaults(esp_config_t *c) {
    memset(c, 0, sizeof *c);
    c->always_on = 1;       /* the ESP default turns the radio off after 120 s idle */
    c->radio_off_s = 120;
    c->ip_auto = c->dns_auto = 1;
}

void settings_defaults(settings_t *s) {
    memset(s, 0, sizeof *s);
    esp_config_defaults(&s->esp);
    s->uart_base = 0x80;
}

static bool sane(const settings_t *s) {
    return memchr(s->ssid, 0, sizeof s->ssid) && memchr(s->password, 0, sizeof s->password) &&
           (s->uart_base == 0x80 || s->uart_base == 0x20) && s->esp.auto_clock <= 3 &&
           s->esp.gmt >= -12 && s->esp.gmt <= 12 && s->esp.radio_off_s <= 600;
}

static bool decode(const uint8_t *p, settings_t *out, uint32_t *sq) {
    if (memcmp(p, MAGIC, 4)) return false;
    if ((uint16_t)(p[254] | p[255] << 8) != crc16(p, 254)) return false;
    if ((uint16_t)(p[8] | p[9] << 8) != sizeof(esp_config_t)) return false;
    settings_t s;
    unsigned o = OFF_CFG;
    memcpy(&s.esp, p + o, sizeof s.esp); o += sizeof s.esp;
    memcpy(s.ssid, p + o, sizeof s.ssid); o += sizeof s.ssid;
    memcpy(s.password, p + o, sizeof s.password); o += sizeof s.password;
    s.uart_base = p[o];
    if (!sane(&s)) return false;
    *out = s; *sq = get32(p + 4);
    return true;
}

static void encode(uint8_t *p, const settings_t *s, uint32_t sq) {
    memset(p, 0xff, STORE_PAGE);
    memcpy(p, MAGIC, 4); put32(p + 4, sq);
    p[8] = (uint8_t)sizeof(esp_config_t); p[9] = (uint8_t)(sizeof(esp_config_t) >> 8);
    unsigned o = OFF_CFG;
    memcpy(p + o, &s->esp, sizeof s->esp); o += sizeof s->esp;
    memcpy(p + o, s->ssid, sizeof s->ssid); o += sizeof s->ssid;
    memcpy(p + o, s->password, sizeof s->password); o += sizeof s->password;
    p[o] = s->uart_base;
    uint16_t c = crc16(p, 254);
    p[254] = (uint8_t)c; p[255] = (uint8_t)(c >> 8);
}

_Static_assert(OFF_CFG + sizeof(esp_config_t) + 33 + 65 + 1 <= 254, "settings record too large");

static bool blank(unsigned off, unsigned n) {
    const uint8_t *f = store_flash() + off;
    for (unsigned i = 0; i < n; ++i) if (f[i] != 0xff) return false;
    return true;
}

static bool use_sector(unsigned off) {
    cursor = off; limit = off + STORE_SECTOR;
    if (blank(off, STORE_SECTOR)) return true;
    return store_erase(off) && blank(off, STORE_SECTOR);
}

bool store_init(void) {
    const uint8_t *f = store_flash();
    settings_defaults(&cur);
    valid = usable = false; seq = 0;
    if (!f) return false;
    unsigned latest = 0;
    for (unsigned o = 0; o < STORE_SIZE; o += STORE_PAGE) {
        settings_t s; uint32_t sq;
        if (decode(f + o, &s, &sq) && (!valid || (int32_t)(sq - seq) > 0)) { cur = s; seq = sq; latest = o; valid = true; }
    }
    if (!valid) { usable = use_sector(0); return usable; }
    /* Continue after the newest record if its sector has blank pages left. */
    unsigned sector = latest - latest % STORE_SECTOR, next = latest + STORE_PAGE;
    if (next < sector + STORE_SECTOR && blank(next, sector + STORE_SECTOR - next)) {
        cursor = next; limit = sector + STORE_SECTOR; usable = true;
    } else usable = use_sector(sector ? 0 : STORE_SECTOR);
    return usable;
}

const settings_t *store_get(void) { return &cur; }
uint32_t store_sequence(void) { return seq; }

bool store_save(const settings_t *s) {
    if (!sane(s)) return false;
    if (valid && !memcmp(s, &cur, sizeof *s)) return true;
    cur = *s;
    if (!usable) return false;
    if (cursor >= limit && !(usable = use_sector(limit == STORE_SECTOR ? STORE_SECTOR : 0))) return false;
    uint8_t page[STORE_PAGE];
    encode(page, s, seq + 1);
    unsigned at = cursor;
    cursor += STORE_PAGE;               /* never reuse a page that may be half written */
    if (!store_program(at, page)) return false;
    settings_t back; uint32_t sq;
    if (!decode(store_flash() + at, &back, &sq) || memcmp(page, store_flash() + at, STORE_PAGE)) return false;
    seq = sq; valid = true;
    return true;
}

const char *store_ssid(void) { return cur.ssid; }
const char *store_password(void) { return cur.password; }

void store_set_wifi(const char *ssid, const char *password) {
    settings_t s = cur;
    memset(s.ssid, 0, sizeof s.ssid); memset(s.password, 0, sizeof s.password);
    strncpy(s.ssid, ssid, sizeof s.ssid - 1);
    strncpy(s.password, password, sizeof s.password - 1);
    store_save(&s);
}

void store_set_uart_base(uint8_t base) { settings_t s = cur; s.uart_base = base; store_save(&s); }

void esp_save_config(const esp_config_t *c) { settings_t s = cur; s.esp = *c; store_save(&s); }
