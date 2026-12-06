/* Test-only 1984 USIfAC backend using the project's real host-built protocol.
   Models completed UART/port operations, NOT RP2040/PIO/electrical timing. */
#include <stdlib.h>
#include <string.h>
#include "usifac.h"
#include "protocol.h"
#ifdef REV_D_NET_TEST
#include "perrynet.h"
extern void test_link_state(int), test_join_outcome(int);
extern void test_boot(void), test_mode(int), test_poll(unsigned);
extern void test_feed(const uint8_t *, unsigned);
extern unsigned test_read(uint8_t *, unsigned);
static uint32_t route_epoch;
static int reply_bytes_left; /* -1 delivers the complete reply. */
#endif
static protocol board;
static const char *scenario;
static bool is(const char *s) { return !strcmp(scenario, s); }
void usifac_init(USIfAC *u, bool enable, const char *backend, int port, const char *link) {
    (void)backend; (void)port; (void)link;
    memset(u, 0, sizeof *u); u->present = enable;
    u->pty_master = u->tcp_listen = u->tcp_client = -1;
    scenario = getenv("REV_D_SCENARIO"); if (!scenario) scenario = "working";
    protocol_init(&board);
#ifdef REV_D_NET_TEST
    test_boot(); route_epoch=0;reply_bytes_left=-1;
    if (!strncmp(scenario,"network-",8)) {
        strcpy(pn_config.ssid,"test-ap");strcpy(pn_config.password,"test-key");
        (void)pn_settings_save(&pn_config);
        test_join_outcome(-1);pn_net_init();test_poll(0); /* failed startup */
        if (is("network-retry")) test_join_outcome(3);
        if (is("network-timeout")) test_join_outcome(1);
        if (is("network-connected")) test_link_state(3);
    }
#endif
    const char *rate = getenv("REV_D_INITIAL_BAUD");
    if (rate) board.baud = board.actual_baud = (uint32_t)strtoul(rate, NULL, 10);
}
void usifac_attach_perryfi(USIfAC *u, struct Perryfi *p) { (void)u; (void)p; }
void usifac_shutdown(USIfAC *u) { (void)u; }
void usifac_poll(USIfAC *u) {
    if (!u->present || is("absent") || is("silent")) return;
    if (board.pending_baud) {
        uint32_t b = board.pending_baud;
        protocol_baud_applied(&board, b, b);
        if (is("restore-failure") && b == 115200) protocol_write(&board, true, 1);
        if (is("wrong-reply")) protocol_receive(&board, '!');
    }
#ifdef REV_D_NET_TEST
    if (route_epoch != board.route_epoch) {
        route_epoch = board.route_epoch; test_mode(board.wifi);
    }
    if (board.wifi) {
        uint8_t byte;
        while (queue_get(&board.tx,&byte)) {
            /* The binary PING is the first request with a DB DC escape. */
            if (byte==0xdc && is("network-lost-escape")) continue;
            if (byte==0xdc && is("network-silent-ping")) reply_bytes_left=0;
            if (byte==0x70 && is("network-partial-ping")) reply_bytes_left=12;
            test_feed(&byte,1);
        }
        test_poll(0);
        while (queue_count(&board.rx)<QUEUE_SIZE && test_read(&byte,1)) {
            if (reply_bytes_left==0) continue;
            protocol_receive(&board,byte);
            if (reply_bytes_left>0) --reply_bytes_left;
        }
        return;
    }
#endif
    uint8_t v;
    while (queue_get(&board.tx, &v)) {
        if (is("rx-timeout")) continue;
        protocol_receive(&board, (is("mismatch") && v == 85) ? 84 : v);
        if (is("extra") && v == 255) protocol_receive(&board, 0);
    }
}
u8 usifac_read(USIfAC *u, u8 lo) {
    if (!u->present || is("absent")) return 255;
    if (is("silent")) return lo & 1 ? 1 : 0;
    uint8_t v = protocol_read(&board, lo & 1);
    protocol_read_commit(&board, lo & 1); return v;
}
void usifac_write(USIfAC *u, u8 lo, u8 val) {
    if (!u->present || is("absent") || is("silent")) return;
    if ((lo & 1) && val >= 31 && val <= 34 && is("old-firmware")) val = 255;
    protocol_write(&board, lo & 1, val);
}
