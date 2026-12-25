/* SPDX-License-Identifier: GPL-3.0-or-later
   Hayes modem: commands, results, dialling, online data, Telnet, +++ and DTR. */
#include "check.h"
#include "flash_fake.h"
#include "modem.h"
#include "net_fake.h"
#include "ring.h"
#include "store.h"
#include <string.h>

static uint8_t inb[4096], outb[16384];
static ring_t in, out;              /* in: C128 -> modem, out: modem -> C128 */
static bool dtr = true, active = true;
static char got[16384];

int modem_io_getc(void) { return ring_get(&in); }
uint32_t modem_io_space(void) { return ring_space(&out); }
bool modem_io_write(const uint8_t *d, uint32_t n) { return ring_write(&out, d, n); }
bool modem_io_dtr(void) { return dtr; }
uint32_t modem_io_baud(void) { return 38400; }
bool modem_io_active(void) { return active; }
bool modem_io_save(const modem_cfg_t *c) { return store_set_modem(c); }
void modem_io_load(modem_cfg_t *c) { *c = store_get()->modem; }

static void setup(void) {
    fake_reset();
    flash_reset();
    store_init();
    ring_init(&in, inb, sizeof inb); ring_init(&out, outb, sizeof outb);
    dtr = active = true;
    modem_init(&store_get()->modem);
}

static void poll(int n) { while (n--) { modem_poll(); fake.ms++; } }

static const char *take(void) {
    unsigned n = 0;
    int c;
    while ((c = ring_get(&out)) >= 0 && n + 1 < sizeof got) got[n++] = (char)c;
    got[n] = 0;
    return got;
}

static const char *cmd(const char *s) {
    ring_write(&in, (const uint8_t *)s, (uint32_t)strlen(s));
    ring_put(&in, '\r');
    poll(4);
    return take();
}

static bool has(const char *hay, const char *needle) { return strstr(hay, needle) != NULL; }

/* +++ with the guard times: back to command mode, the call stays up. */
static void escape(void) {
    fake.ms += 1500;
    ring_write(&in, (const uint8_t *)"+++", 3);
    poll(1);
    fake.ms += 1100;
    poll(1);
    take();
}

static void test_basic_commands(void) {
    setup();
    CHECK(!strcmp(cmd("AT"), "AT\r\r\nOK\r\n"));                /* echo, then the result */
    CHECK(!strcmp(cmd("ATE0"), "ATE0\r\r\nOK\r\n"));
    CHECK(!strcmp(cmd("AT"), "\r\nOK\r\n"));
    CHECK(!strcmp(cmd("ATV0"), "0\r"));
    CHECK(!strcmp(cmd("ATFOO"), "4\r"));
    CHECK(!strcmp(cmd("ATV1Q1"), ""));
    CHECK(!strcmp(cmd("AT"), ""));
    CHECK(!strcmp(cmd("ATQ0"), "\r\nOK\r\n"));
    CHECK(has(cmd("ATI"), "PICOTRON/232/W C128 MODEM"));
    CHECK(has(cmd("ATI1"), "WIFI UP \"HomeNet\" IP 192.168.1.50"));
    CHECK(has(cmd("AT&V"), "E0 V1 Q0 NET1 &C1 &D2"));
    CHECK(!strcmp(cmd("hello"), ""));                          /* not a command: ignored */
    CHECK(!strcmp(cmd("at s0=1 x4 m0"), "\r\nOK\r\n"));        /* lower case, accepted no-ops */
    /* Backspace edits the line; A/ repeats the last command. */
    CHECK(!strcmp(cmd("ATE1"), "\r\nOK\r\n"));              /* echo starts after this line */
    CHECK(!strcmp(cmd("ATQ\bE1"), "ATQ\b \bE1\r\r\nOK\r\n"));
    ring_write(&in, (const uint8_t *)"A/", 2);
    poll(2);
    CHECK(!strcmp(take(), "A/\r\r\nOK\r\n"));
}

static void test_store_and_reset(void) {
    setup();
    cmd("ATE0V0&C0");
    CHECK(!strcmp(cmd("AT&W"), "0\r"));
    CHECK_EQ(store_get()->modem.echo, 0);
    CHECK_EQ(store_get()->modem.dcd_mode, 0);
    CHECK_EQ(store_get()->link, LINK_DB9);                     /* AT&W leaves the power-on link alone */
    cmd("ATE1V1");
    CHECK(!strcmp(cmd("ATZ"), "ATZ\r0\r"));                    /* E1 echoes ATZ, which restores E0 V0 */
    CHECK_EQ(modem_cfg()->verbose, 0);
    cmd("AT&F");
    CHECK_EQ(modem_cfg()->echo, 1);
    CHECK_EQ(modem_cfg()->dcd_mode, 1);
    modem_reset();
    CHECK_EQ(modem_cfg()->echo, 0);                            /* C128 reset: stored settings again */
    CHECK(modem_dcd());                                        /* &C0: DCD always on */
}

static void test_dial_and_data(void) {
    setup();
    cmd("ATE0");
    CHECK(!modem_dcd());
    CHECK(!strcmp(cmd("ATDT example.com:6400"), "\r\nCONNECT 38400\r\n"));
    CHECK(modem_online() && modem_dcd() && !modem_command_mode());
    CHECK(fake.nodelay);
    /* Online: the peer echoes everything back. */
    ring_write(&in, (const uint8_t *)"hello\r", 6);
    poll(3);
    CHECK(!strcmp(take(), "hello\r"));
    /* Peer closes: NO CARRIER, back in command mode. */
    fake_peer_close(0);
    poll(2);
    CHECK(!strcmp(take(), "\r\nNO CARRIER\r\n"));
    CHECK(!modem_online() && modem_command_mode());
    /* Dial forms and failures. */
    CHECK(!strcmp(cmd("ATD\"example.com\" 23"), "\r\nCONNECT 38400\r\n"));
    escape();
    CHECK(!strcmp(cmd("ATDT10.1.2.3"), "\r\nBUSY\r\n"));
    CHECK(!strcmp(cmd("ATDTnowhere.test"), "\r\nNO ANSWER\r\n"));
    CHECK(!strcmp(cmd("ATDT example.com:99999"), "\r\nERROR\r\n"));
    CHECK(!strcmp(cmd("ATDT"), "\r\nERROR\r\n"));
    fake.link = false;
    CHECK(!strcmp(cmd("ATDT example.com"), "\r\nNO DIALTONE\r\n"));
    fake.link = true;
    CHECK(!strcmp(cmd("ATDT 192.168.1.7"), "\r\nCONNECT 38400\r\n"));
    CHECK(!strcmp(cmd("ATO"), "ATO\r"));                        /* online: it is data now, echoed by the peer */
}

static void test_escape_and_hangup(void) {
    setup();
    cmd("ATE0");
    cmd("ATDT example.com");
    fake.no_echo = true;
    /* +++ needs a second of silence before and after. */
    fake.ms += 1500;
    ring_write(&in, (const uint8_t *)"+++", 3);
    poll(1);
    CHECK(!modem_command_mode());
    fake.ms += 1100;
    poll(1);
    CHECK(modem_command_mode() && modem_online());
    CHECK(!strcmp(take(), "\r\nOK\r\n"));
    CHECK_EQ(fake.sent_len, 3);                                /* the plus signs went to the peer too */
    /* Data while in command mode stays queued at the peer. */
    fake_peer_send(0, (const uint8_t *)"late", 4);
    poll(2);
    CHECK(!strcmp(take(), ""));
    CHECK(!strcmp(cmd("ATO"), "\r\nCONNECT 38400\r\nlate"));
    /* +++ inside other data does nothing. */
    fake.ms += 10;
    ring_write(&in, (const uint8_t *)"a+++", 4);
    poll(1);
    fake.ms += 2000;
    poll(1);
    CHECK(!modem_command_mode());
    /* DTR off hangs up (&D2). */
    dtr = false;
    poll(1);
    CHECK(!modem_online());
    CHECK(!strcmp(take(), "\r\nNO CARRIER\r\n"));
    dtr = true;
    poll(1);
    /* &D0: DTR is ignored. */
    cmd("AT&D0");
    cmd("ATDT example.com");
    dtr = false;
    poll(2);
    CHECK(modem_online());
    dtr = true;
    escape();
    CHECK(!strcmp(cmd("ATH"), "\r\nOK\r\n"));
    CHECK(!modem_online());
    CHECK(!strcmp(cmd("ATO"), "\r\nNO CARRIER\r\n"));
}

static void test_telnet(void) {
    setup();
    cmd("ATE0");
    cmd("ATDT example.com");
    fake.no_echo = true;
    /* The server asks for terminal type and offers echo and SGA. */
    static const uint8_t neg[] = { 255, 253, 24, 255, 251, 1, 255, 251, 3, 255, 253, 3, 'h', 'i',
                                   255, 250, 24, 1, 255, 240, 255, 255, '!', '\r', 0, 'x', 255, 241 };
    fake_peer_send(0, neg, sizeof neg);
    poll(3);
    uint8_t want_out[] = { 'h', 'i', 255, '!', '\r', 'x' };
    unsigned n = 0; int c;
    uint8_t seen[64];
    while ((c = ring_get(&out)) >= 0) seen[n++] = (uint8_t)c;
    CHECK_EQ(n, sizeof want_out);
    CHECK(!memcmp(seen, want_out, n));
    static const uint8_t replies[] = { 255, 252, 24, 255, 253, 1, 255, 253, 3, 255, 251, 3 };
    CHECK_EQ(fake.sent_len, sizeof replies);
    CHECK(!memcmp(fake.sent, replies, sizeof replies));
    /* Repeated requests are not answered again (no negotiation loops). */
    fake.sent_len = 0;
    fake_peer_send(0, neg, 12);
    poll(2);
    CHECK_EQ(fake.sent_len, 0);
    /* 0xFF from the C128 is doubled. */
    ring_put(&in, 0xff);
    poll(1);
    CHECK_EQ(fake.sent_len, 2);
    CHECK(fake.sent[0] == 255 && fake.sent[1] == 255);
    /* ATNET0: raw TCP, everything passes. */
    escape();
    cmd("ATNET0");
    CHECK(has(cmd("ATNET?"), "NET0"));
    cmd("ATO");
    take();
    fake.sent_len = 0;
    fake_peer_send(0, neg, 3);
    poll(2);
    n = 0;
    while ((c = ring_get(&out)) >= 0) seen[n++] = (uint8_t)c;
    CHECK_EQ(n, 3);
    CHECK(seen[0] == 255 && seen[1] == 253 && seen[2] == 24);
    ring_put(&in, 0xff);
    poll(1);
    CHECK_EQ(fake.sent_len, 1);
}

static void test_wifi_commands(void) {
    setup();
    cmd("ATE0");
    CHECK(has(cmd("AT$SCAN"), "OPEN Cafe"));
    CHECK(!strcmp(cmd("AT$SSID=Office Net"), "\r\nOK\r\n"));
    CHECK(!strcmp(cmd("AT$PASS=wrong-password"), "\r\nOK\r\n"));
    CHECK(!strcmp(cmd("AT$JOIN"), "\r\nERROR\r\n"));
    cmd("AT$SSID=Office Net");
    cmd("AT$PASS=good-password");
    CHECK(has(cmd("AT$JOIN"), "WIFI UP \"Office Net\""));
    CHECK(!strcmp(store_ssid(), "Office Net"));
    CHECK(!strcmp(store_password(), "good-password"));
    cmd("AT$PASS=short");
    CHECK(!strcmp(cmd("AT$JOIN"), "\r\nERROR\r\n"));            /* WPA needs 8 or more */
}

static void test_inactive_link(void) {
    setup();
    cmd("ATE0");
    cmd("ATDT example.com");
    active = false;                                            /* the 6551 went back to the DB9 */
    ring_write(&in, (const uint8_t *)"AT\r", 3);
    fake_peer_send(0, (const uint8_t *)"zz", 2);
    poll(3);
    CHECK(!strcmp(take(), ""));
    CHECK(modem_online());                                     /* the call stays up */
    active = true;
    poll(3);
    CHECK(has(take(), "zz"));
}

int main(void) {
    test_basic_commands();
    test_store_and_reset();
    test_dial_and_data();
    test_escape_and_hangup();
    test_telnet();
    test_wifi_commands();
    test_inactive_link();
    printf("test_modem: %d checks passed\n", checks);
    return 0;
}
