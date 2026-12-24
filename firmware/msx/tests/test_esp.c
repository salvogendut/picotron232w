/* SPDX-License-Identifier: GPL-3.0-or-later
   ESP8266 UNAPI protocol tests: byte streams as the ESP UNAPI BIOS sends them,
   replies checked against ESP8266-UNAPI-Firmware 1.6 behaviour. */
#include "check.h"
#include "esp.h"
#include "flash_fake.h"
#include "net_fake.h"
#include "store.h"
#include <string.h>

static uint8_t got[16384];
static unsigned got_len, emits;

void esp_emit(const uint8_t *d, uint32_t n) { memcpy(got + got_len, d, n); got_len += n; emits++; }
static void clear(void) { got_len = 0; emits = 0; }

static void feed(const void *p, unsigned n) { const uint8_t *b = p; for (unsigned i = 0; i < n; ++i) esp_feed(b[i]); }
static void cmd(uint8_t c, const void *data, uint16_t n) {
    clear();
    uint8_t h[3] = { c, (uint8_t)(n >> 8), (uint8_t)n };
    feed(h, 3); feed(data, n);
}
static void quick(uint8_t c) { clear(); esp_feed(c); }

/* Regular reply: cmd, rc, size, data, all in one emit. */
static int at_line;
static const uint8_t *reply_at(uint8_t c, uint8_t rc, uint16_t n) {
    if (emits != 1 || got_len != 4u + n || got[0] != c || got[1] != rc || (got[2] << 8 | got[3]) != n) {
        fprintf(stderr, "line %d: reply cmd=%u rc=%u size=%u (%u bytes, %u emits), expected cmd=%u rc=%u size=%u\n",
                at_line, got[0], got[1], got_len >= 4 ? (unsigned)(got[2] << 8 | got[3]) : 0u, got_len, emits, c, rc, n);
        exit(1);
    }
    ++checks;
    return got + 4;
}
#define reply(c, rc, n) (at_line = __LINE__, reply_at((c), (rc), (n)))
#define quick_reply(c, rc) do { CHECK_EQ(got_len, 2); CHECK_EQ(got[0], (c)); CHECK_EQ(got[1], (rc)); } while (0)
#define text_is(s) do { CHECK_EQ(got_len, strlen(s)); CHECK(!memcmp(got, (s), got_len)); } while (0)

static void boot(void) {
    fake_reset(); flash_reset();
    store_init();
    clear();
    esp_init(&store_get()->esp);
}

static void test_boot_and_reset(void) {
    boot();
    CHECK(got_len > 7 && !memcmp(got + got_len - 7, "Ready\r\n", 7));
    quick('?'); text_is("OK");
    quick('W'); text_is("Ready\r\n");
    quick('V'); CHECK_EQ(got_len, 3); CHECK_EQ(got[0], 'V'); CHECK_EQ(got[1], 1); CHECK_EQ(got[2], 6);
    /* Unknown byte while idle: ignored, as the BIOS expects while it hunts for "OK". */
    quick(0x7f); CHECK_EQ(got_len, 0);
    /* 'R' answers R0, then reboots: banner and Ready after a moment. */
    quick('R'); text_is("R0");
    clear(); fake.ms += 400; esp_poll();
    CHECK(got_len > 7 && !memcmp(got + got_len - 7, "Ready\r\n", 7));
    /* No command yet after the reboot: "Ready" every 5 s, three times. */
    for (int i = 0; i < 3; ++i) { clear(); fake.ms += 5001; esp_poll(); text_is("Ready\r\n"); }
    clear(); fake.ms += 5001; esp_poll(); CHECK_EQ(got_len, 0);
}

static void test_framing(void) {
    boot();
    /* A command cut short is forgotten after 250 ms of silence. */
    clear(); esp_feed(6); esp_feed(0);
    fake.ms += 300;
    quick('?'); text_is("OK");
    /* Longer than the ESP's 2147-byte limit. */
    clear(); esp_feed(17); esp_feed(0x08); esp_feed(0x64);
    reply(17, UNAPI_INV_PARAM, 0);
    /* 'r' repeats the last reply. */
    uint8_t one = 1; cmd(1, &one, 1); reply(1, UNAPI_OK, 5);
    uint8_t keep[16]; memcpy(keep, got, 9);
    quick('r'); CHECK_EQ(got_len, 9); CHECK(!memcmp(got, keep, 9));
    /* Unimplemented function codes (HTTP) answer NOT_IMP. */
    cmd(200, "http://x/", 9); reply(200, UNAPI_NOT_IMP, 0);
}

static void test_capabilities(void) {
    boot();
    uint8_t p = 1; cmd(1, &p, 1);
    const uint8_t *d = reply(1, UNAPI_OK, 5);
    CHECK_EQ(d[0], 0x2c); CHECK_EQ(d[1], 0x44); CHECK_EQ(d[2], 0x96); CHECK_EQ(d[3], 0x0c); CHECK_EQ(d[4], 4);
    p = 2; cmd(1, &p, 1); d = reply(1, UNAPI_OK, 6);
    CHECK_EQ(d[0], 4); CHECK_EQ(d[1], 4); CHECK_EQ(d[2], 4); CHECK_EQ(d[3], 4);
    p = 3; cmd(1, &p, 1); d = reply(1, UNAPI_OK, 4);
    CHECK_EQ(d[0] | d[1] << 8, 1500); CHECK_EQ(d[2] | d[3] << 8, 2048);
    p = 4; cmd(1, &p, 1); d = reply(1, UNAPI_OK, 5); CHECK_EQ(d[0], 0xf7); CHECK_EQ(d[1], 0);
    p = 5; cmd(1, &p, 1); reply(1, UNAPI_INV_PARAM, 0);
    cmd(3, NULL, 0); d = reply(3, UNAPI_OK, 1); CHECK_EQ(d[0], 2);
    for (uint8_t i = 1; i <= 6; ++i) {
        cmd(2, &i, 1); d = reply(2, UNAPI_OK, 4);
        if (i == 1) { CHECK_EQ(d[0], 192); CHECK_EQ(d[3], 50); }
        if (i == 2) CHECK_EQ(d[0] | d[1] | d[2] | d[3], 0);
    }
    uint8_t seven = 7; cmd(2, &seven, 1); reply(2, UNAPI_INV_PARAM, 0);
}

static void test_dns(void) {
    boot();
    cmd(6, "example.com", 12);
    const uint8_t *d = reply(6, UNAPI_OK, 4);
    CHECK_EQ(d[0], 93); CHECK_EQ(d[3], 34);
    cmd(6, "nowhere.invalid", 16); reply(6, UNAPI_DNS, 0);
    cmd(6, "zero.test", 10); reply(6, UNAPI_DNS, 0);
    uint8_t q[32] = { 0 }; memcpy(q + 1, "10.1.2.3", 8);
    cmd(206, q, 9); d = reply(206, UNAPI_OK, 4); CHECK_EQ(d[0], 10); CHECK_EQ(d[3], 3);
    q[0] = 2; memcpy(q + 1, "example.com", 11);
    cmd(206, q, 12); reply(206, UNAPI_INV_IP, 0);
    q[0] = 0x08; cmd(206, q, 12); reply(206, UNAPI_INV_PARAM, 0);
}

static uint8_t tcp_open(const uint8_t ip[4], uint16_t rport, uint16_t lport, uint8_t flags, uint8_t rc) {
    uint8_t p[11] = { ip[0], ip[1], ip[2], ip[3], (uint8_t)rport, (uint8_t)(rport >> 8),
                      (uint8_t)lport, (uint8_t)(lport >> 8), 0, 0, flags };
    cmd(13, p, 11);
    if (rc != UNAPI_OK) { CHECK_EQ(got[0], 13); CHECK_EQ(got[1], rc); return 0; }
    return reply(13, UNAPI_OK, 1)[0];
}

static void test_tcp(void) {
    boot();
    const uint8_t host[4] = { 93, 184, 216, 34 }, zero[4] = { 0 };
    uint8_t c = tcp_open(host, 23, 0xffff, 0, UNAPI_OK);
    CHECK_EQ(c, 1);
    /* State: ESTABLISHED, nothing to read, remote address and ports. */
    cmd(16, &c, 1);
    const uint8_t *d = reply(16, UNAPI_OK, 16);
    CHECK_EQ(d[1], 4); CHECK_EQ(d[2] | d[3] << 8, 0);
    CHECK_EQ(d[6] | d[7] << 8, 2048);
    CHECK(!memcmp(d + 8, host, 4));
    CHECK_EQ(d[12] | d[13] << 8, 23);
    unsigned lport = d[14] | d[15] << 8;
    CHECK(lport >= 16384 && lport < 32767);
    /* Send; the fake peer echoes it back. */
    uint8_t s[7] = { c, 0, 'h', 'e', 'l', 'l', 'o' };
    cmd(17, s, 7); reply(17, UNAPI_OK, 0);
    s[1] = 4; cmd(17, s, 7); reply(17, UNAPI_INV_PARAM, 0);
    cmd(16, &c, 1); d = reply(16, UNAPI_OK, 16); CHECK_EQ(d[2] | d[3] << 8, 5); CHECK_EQ(d[1], 4);
    /* Receive at most 3, then the rest: two urgent-data bytes lead each reply. */
    uint8_t r[3] = { c, 3, 0 };
    cmd(18, r, 3); d = reply(18, UNAPI_OK, 5); CHECK_EQ(d[0] | d[1], 0); CHECK(!memcmp(d + 2, "hel", 3));
    r[1] = 0; r[2] = 8;          /* 2048 */
    cmd(18, r, 3); d = reply(18, UNAPI_OK, 4); CHECK(!memcmp(d + 2, "lo", 2));
    cmd(18, r, 3); reply(18, UNAPI_OK, 0);
    /* Peer closes: CLOSE-WAIT, but ESTABLISHED while data remains. */
    fake_peer_send(0, (const uint8_t *)"bye", 3); fake_peer_close(0);
    cmd(16, &c, 1); d = reply(16, UNAPI_OK, 16); CHECK_EQ(d[1], 4);
    cmd(18, r, 3); reply(18, UNAPI_OK, 5);
    cmd(16, &c, 1); d = reply(16, UNAPI_OK, 16); CHECK_EQ(d[1], 7);
    s[1] = 0; cmd(17, s, 7); reply(17, UNAPI_CONN_STATE, 0);
    /* Close, then everything on that number answers NO_CONN. */
    cmd(14, &c, 1); reply(14, UNAPI_OK, 0);
    cmd(16, &c, 1); reply(16, UNAPI_NO_CONN, 0);
    cmd(14, &c, 1); reply(14, UNAPI_NO_CONN, 0);
    cmd(18, r, 3); reply(18, UNAPI_NO_CONN, 0);
    /* Parameter checks, in the ESP firmware's order. */
    tcp_open(zero, 23, 0xffff, 0, UNAPI_INV_PARAM);         /* active needs an address */
    tcp_open(host, 23, 0, 0, UNAPI_INV_PARAM);              /* local port 0 */
    tcp_open(host, 23, 0xffff, 0x10, UNAPI_INV_PARAM);      /* unknown flag */
    tcp_open(host, 23, 0xffff, 0x08, UNAPI_INV_PARAM);      /* verify without TLS */
    tcp_open(host, 443, 0xffff, 0x04, UNAPI_INV_PARAM);     /* TLS: not on this card */
    const uint8_t far[4] = { 10, 0, 0, 1 };
    tcp_open(far, 23, 0xffff, 0, UNAPI_NO_CONN);
    CHECK_EQ(got_len, 5); CHECK_EQ(got[4], 0);              /* reason byte: unknown */
    fake.link = false;
    tcp_open(host, 23, 0xffff, 0, UNAPI_NO_NETWORK);
    fake.link = true;
    /* Pool of four, shared with UDP; the same local port twice is refused. */
    for (int i = 0; i < 4; ++i) CHECK_EQ(tcp_open(host, 23, (uint16_t)(2000 + i), 0, UNAPI_OK), i + 1);
    tcp_open(host, 23, 3000, 0, UNAPI_NO_FREE_CONN);
    uint8_t all = 0; cmd(14, &all, 1); reply(14, UNAPI_OK, 0);     /* 0 = all transient */
    CHECK_EQ(tcp_open(host, 23, 2000, 2, UNAPI_OK), 1);            /* resident */
    tcp_open(host, 23, 2000, 0, UNAPI_CONN_EXISTS);
    cmd(14, &all, 1); reply(14, UNAPI_OK, 0);
    c = 1; cmd(16, &c, 1); reply(16, UNAPI_OK, 16);                 /* resident survived */
    /* Passive: LISTEN until a client arrives. */
    c = tcp_open(zero, 0, 23, 1, UNAPI_OK);
    CHECK_EQ(c, 2);
    cmd(16, &c, 1); d = reply(16, UNAPI_OK, 16); CHECK_EQ(d[1], 1); CHECK_EQ(d[14] | d[15] << 8, 23);
    const uint8_t client[4] = { 192, 168, 1, 9 };
    fake_accept(1, client, 40000);
    cmd(16, &c, 1); d = reply(16, UNAPI_OK, 16); CHECK_EQ(d[1], 4); CHECK(!memcmp(d + 8, client, 4));
    tcp_open(host, 23, 0xffff, 1, UNAPI_INV_PARAM);                 /* passive with an address */
    /* Warm boot closes everything. */
    quick('W');
    c = 1; cmd(16, &c, 1); reply(16, UNAPI_NO_CONN, 0);
}

static void test_udp(void) {
    boot();
    uint8_t o[3] = { 0xff, 0xff, 1 };
    cmd(8, o, 3);
    uint8_t c = reply(8, UNAPI_OK, 1)[0];
    CHECK_EQ(c, 1);
    uint8_t st[1] = { c };
    cmd(10, st, 1); const uint8_t *d = reply(10, UNAPI_OK, 5);
    unsigned port = d[0] | d[1] << 8; CHECK(port >= 16384); CHECK_EQ(d[2], 0);
    uint8_t s[12] = { c, 192, 168, 1, 7, 0x35, 0x00, 'p', 'i', 'n', 'g', '!' };
    cmd(11, s, 12); reply(11, UNAPI_OK, 0);
    cmd(10, st, 1); d = reply(10, UNAPI_OK, 5); CHECK_EQ(d[2], 1); CHECK_EQ(d[3], 5);
    cmd(210, st, 1); d = reply(210, UNAPI_OK, 9); CHECK_EQ(d[0], 1); CHECK_EQ(d[1], 5); CHECK_EQ(d[3], 192); CHECK_EQ(d[7], 0x35);
    uint8_t r[3] = { c, 4, 0 };
    cmd(12, r, 3); d = reply(12, UNAPI_OK, 10);
    CHECK_EQ(d[0], 192); CHECK_EQ(d[3], 7); CHECK_EQ(d[4] | d[5] << 8, 0x35); CHECK(!memcmp(d + 6, "ping", 4));
    cmd(12, r, 3); reply(12, UNAPI_NO_DATA, 0);
    cmd(11, s, 7); reply(11, UNAPI_INV_PARAM, 0);
    o[0] = 0xf0; o[1] = 0xff; cmd(8, o, 3); reply(8, UNAPI_INV_PARAM, 0);
    o[0] = 0; o[1] = 0; cmd(8, o, 3); reply(8, UNAPI_INV_PARAM, 0);
    o[0] = (uint8_t)port; o[1] = (uint8_t)(port >> 8); cmd(8, o, 3); reply(8, UNAPI_CONN_EXISTS, 0);
    /* A UDP number is not a TCP connection, and vice versa. */
    cmd(16, st, 1); reply(16, UNAPI_NO_CONN, 0);
    cmd(9, st, 1); reply(9, UNAPI_OK, 0);
    cmd(10, st, 1); reply(10, UNAPI_NO_CONN, 0);
}

static void test_wifi_and_settings(void) {
    boot();
    quick('g');
    const uint8_t *d = reply('g', UNAPI_OK, 2 + 7);
    CHECK_EQ(d[0], 5); CHECK(!memcmp(d + 1, "HomeNet", 8));
    quick('S'); quick_reply('S', UNAPI_OK);
    quick('s');
    CHECK_EQ(got[0], 's'); CHECK_EQ(got[1], 0); CHECK_EQ(got[2], 2);
    CHECK(!memcmp(got + 3, "HomeNet\0E", 9)); CHECK(!memcmp(got + 12, "Cafe\0O", 6));
    /* Join: saved to flash even when it fails, like the ESP's persistent mode. */
    cmd('A', "Lab\0bad-password", 16); quick_reply('A', UNAPI_NO_NETWORK);
    cmd('A', "Lab\0good-password", 17); quick_reply('A', UNAPI_OK);
    CHECK(!strcmp(store_ssid(), "Lab")); CHECK(!strcmp(store_password(), "good-password"));
    cmd('A', "Lab", 3); quick_reply('A', UNAPI_INV_PARAM);
    quick('a'); quick_reply('a', UNAPI_OK); CHECK(fake.forgot);
    /* Clock: auto-clock mode and GMT, negative zones as |gmt| | 0x80. */
    quick('c'); d = reply('c', UNAPI_OK, 2); CHECK_EQ(d[0], 0); CHECK_EQ(d[1], 0);
    uint8_t ck[2] = { 1, 0x83 };
    cmd('C', ck, 2); quick_reply('C', UNAPI_OK);
    quick('c'); d = reply('c', UNAPI_OK, 2); CHECK_EQ(d[0], 1); CHECK_EQ(d[1], 0x83);
    CHECK_EQ(store_get()->esp.gmt, -3);
    ck[1] = 13; cmd('C', ck, 2); quick_reply('C', UNAPI_INV_PARAM);
    ck[0] = 4; ck[1] = 0; cmd('C', ck, 2); quick_reply('C', UNAPI_INV_PARAM);
    /* Time: local = UTC + GMT. 2026-12-21 12:00:00 UTC at GMT-3 is 09:00. */
    quick('G'); quick_reply('G', UNAPI_NO_NETWORK);
    fake.time_ok = true;
    quick('G'); d = reply('G', UNAPI_OK, 7);
    CHECK_EQ(d[0], 0); CHECK_EQ(d[1], 0); CHECK_EQ(d[2], 9); CHECK_EQ(d[3], 21); CHECK_EQ(d[4], 12);
    CHECK_EQ(d[5] | d[6] << 8, 2026);
    /* Radio timer: clamped to 30..600 s, 0 = always on; Q reports it. */
    uint8_t t[2] = { 0, 5 };
    cmd('T', t, 2); quick_reply('T', UNAPI_OK);
    quick('Q'); d = reply('Q', UNAPI_OK, 6); CHECK(!memcmp(d, "OFF:30", 6));
    t[0] = 0x10; cmd('T', t, 2); quick('D'); quick_reply('D', UNAPI_OK);
    quick('Q'); d = reply('Q', UNAPI_OK, 6); CHECK(!memcmp(d, "ON:600", 6));
    CHECK(!fake.nodelay);
    quick('N'); quick_reply('N', UNAPI_OK); CHECK(fake.nodelay);
    /* With a timer, the radio goes off when idle and comes back on the next command. */
    fake.radio_changes = 0;
    fake.ms += 601000; esp_poll();
    CHECK(!fake.radio);
    quick('?'); CHECK(!fake.radio);           /* '?' does not wake it, as on the ESP */
    uint8_t one = 1; cmd(3, &one, 0); CHECK(fake.radio);
    t[0] = 0; t[1] = 0; cmd('T', t, 2); CHECK_EQ(store_get()->esp.always_on, 1);
    /* Auto IP: get, set manual (current addresses become the manual ones), back to auto. */
    uint8_t ai[2] = { 0, 0 };
    cmd(25, ai, 2); d = reply(25, UNAPI_OK, 1); CHECK_EQ(d[0], 3);
    ai[0] = 1; ai[1] = 0; cmd(25, ai, 2); d = reply(25, UNAPI_OK, 1); CHECK_EQ(d[0], 0);
    CHECK_EQ(store_get()->esp.ip[0], 192); CHECK_EQ(store_get()->esp.dns2[0], 8);
    CHECK(!fake.ip_auto);
    uint8_t ip[5] = { 1, 192, 168, 1, 77 };
    cmd(26, ip, 5); reply(26, UNAPI_OK, 0); CHECK_EQ(store_get()->esp.ip[3], 77); CHECK_EQ(fake.static_ip[3], 77);
    ip[0] = 2; cmd(26, ip, 5); reply(26, UNAPI_INV_PARAM, 0);
    ai[1] = 2; cmd(25, ai, 2); reply(25, UNAPI_INV_PARAM, 0);
    ai[1] = 3; cmd(25, ai, 2); d = reply(25, UNAPI_OK, 1); CHECK_EQ(d[0], 3); CHECK(fake.ip_auto);
    /* Settings survive a reboot. */
    store_init();
    CHECK_EQ(store_get()->esp.gmt, -3); CHECK_EQ(store_get()->esp.auto_clock, 1); CHECK_EQ(store_get()->esp.nagle, 0);
}

static void test_updates_refused(void) {
    boot();
    cmd('U', "http://x", 8); quick_reply('U', UNAPI_NO_DATA);
    cmd('Z', "\0\0\0\1", 4); quick_reply('Z', UNAPI_INV_PARAM);
    quick('E'); quick_reply('E', UNAPI_INV_PARAM);
    quick('I'); quick_reply('I', UNAPI_NO_DATA);
}

int main(void) {
    test_boot_and_reset();
    test_framing();
    test_capabilities();
    test_dns();
    test_tcp();
    test_udp();
    test_wifi_and_settings();
    test_updates_refused();
    printf("test_esp: %d checks passed\n", checks);
    return 0;
}
