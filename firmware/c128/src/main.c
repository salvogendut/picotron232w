/* SPDX-License-Identifier: GPL-3.0-or-later
   PICOTRON/232/W C128 cartridge firmware.

   Core 1 (bus.c) answers the C128 I/O bus: a SwiftLink/Turbo232-compatible
   6551 at $DE00 (or $DF00) whose line goes to the DB9 or, on Pico W / Pico 2 W,
   to a Hayes-style Wi-Fi modem. Core 0 (this file) runs the Wi-Fi stack, the
   modem (modem.c), the UART line settings, the white Wi-Fi LED, the settings
   store and a USB console. */
#include "bus.h"
#include "pins.h"
#include "store.h"
#include "version.h"
#include "hardware/gpio.h"
#include "hardware/watchdog.h"
#include "pico/bootrom.h"
#include "pico/stdio.h"
#include "pico/stdlib.h"
#include <stdio.h>
#include <string.h>
#if C128_WIFI
#include "modem.h"
#include "net.h"
#include "pico/cyw43_arch.h"
#endif

#if C128_WIFI
static bool wifi_ok;
static bool bridge;                 /* USB console replaces the C128 as the modem's terminal */
static uint32_t led_off_until, last_resets;
#endif
static bool in_console;
static char line[160];
static unsigned line_len;

#if PICO_RP2350
#define CHIP "RP2350"
#else
#define CHIP "RP2040"
#endif

/* ---- modem glue ------------------------------------------------------------ */
#if C128_WIFI
int modem_io_getc(void) {
    int c = bridge ? getchar_timeout_us(0) : bus_modem_getc();
    if (c < 0) return -1;
    led_off_until = net_ms() + 30;
    return c;
}
uint32_t modem_io_space(void) { return bridge ? 512 : bus_modem_space(); }
bool modem_io_write(const uint8_t *d, uint32_t n) {
    led_off_until = net_ms() + 30;
    if (!bridge) return bus_modem_write(d, n);
    for (uint32_t i = 0; i < n; ++i) putchar_raw(d[i]);
    return true;
}
bool modem_io_dtr(void) { return bridge || bus_dtr(); }
uint32_t modem_io_baud(void) { return bridge ? 115200 : bus_baud(); }
bool modem_io_active(void) { return bridge || bus_link() == LINK_MODEM; }
bool modem_io_save(const modem_cfg_t *c) { return store_set_modem(c); }
void modem_io_load(modem_cfg_t *c) { *c = store_get()->modem; }

static void modem_service(void) {
    const bus_stats_t *st = bus_stats();
    if (st->c128_resets != last_resets) { last_resets = st->c128_resets; modem_reset(); }
    modem_poll();
    bus_set_modem_state(net_link_up(), modem_online(), modem_dcd());
}

static void led_service(void) {
    bool on = net_link_up() && (int32_t)(net_ms() - led_off_until) >= 0;
    gpio_put(PIN_WIFI_LED, on);
}
#endif

/* ---- USB console ------------------------------------------------------------ */

static void print_status(void) {
    const bus_stats_t *st = bus_stats();
    uint32_t snap = bus_reg_snapshot();
    printf("PICOTRON/232/W C128 %s (%s, %s)\n", C128_FW_VERSION, PICO_BOARD, CHIP);
    printf("6551 link=%s cts_flow=%s cmd=%02lX ctrl=%02lX status=%02lX %lu bps, C128 %s\n",
           bus_link() ? "modem" : "db9", bus_cts_flow() ? "on" : "off", (unsigned long)(snap >> 16) & 0xff,
           (unsigned long)(snap >> 8) & 0xff, (unsigned long)snap & 0xff, (unsigned long)bus_baud(),
           bus_c128_in_reset() ? "in reset" : "running");
    printf("BUS reads=%lu writes=%lu resets=%lu link_changes=%lu uart_rx_drops=%lu\n", (unsigned long)st->reads,
           (unsigned long)st->writes, (unsigned long)st->c128_resets, (unsigned long)st->link_changes,
           (unsigned long)st->uart_rx_drops);
#if C128_WIFI
    if (!wifi_ok) { puts("WIFI radio failed to start"); return; }
    uint8_t ip[4];
    net_get_ip(1, ip);
    const char *ssid = store_ssid();
    printf("WIFI ssid=\"%s\" link=%s ip=%u.%u.%u.%u modem=%s%s\n", ssid[0] ? ssid : "(none)",
           net_link_up() ? "up" : "down", ip[0], ip[1], ip[2], ip[3], modem_online() ? "online" : "idle",
           modem_command_mode() ? " (command mode)" : "");
#else
    puts("Wi-Fi: not on this board (Pico / Pico 2): the 6551 always uses the DB9");
#endif
}

static void help(void) {
    puts("Commands: status | link db9 | cts on | cts off | reboot | bootsel | help");
#if C128_WIFI
    puts("          link modem | scan | join \"SSID\" \"PASSWORD\" | join-open \"SSID\" | forget");
    puts("          bridge (this port becomes the modem's terminal until reboot)");
#endif
}

#if C128_WIFI
/* Quoted argument with \" and \\ escapes. */
static bool quoted(const char **cur, char *out, size_t cap) {
    const char *p = *cur;
    while (*p == ' ') ++p;
    if (*p++ != '"') return false;
    size_t n = 0;
    while (*p && *p != '"') {
        char c = *p++;
        if (c == '\\') { c = *p++; if (c != '\\' && c != '"') return false; }
        if ((unsigned char)c < 32 || n + 1 >= cap) return false;
        out[n++] = c;
    }
    if (*p != '"') return false;
    out[n] = 0; *cur = p + 1;
    return true;
}

static void console_scan(void) {
    net_ap_t ap[40];
    if (!net_scan_start()) { puts("SCAN failed to start"); return; }
    uint32_t t0 = net_ms();
    int n;
    while ((n = net_scan_results(ap, 40)) == -1 && net_ms() - t0 < 15000) net_service();
    if (n < 0) { puts("SCAN failed"); return; }
    for (int i = 0; i < n; ++i) printf("AP %2d rssi=%4d %s \"%s\"\n", i + 1, ap[i].rssi, ap[i].open ? "open" : "wpa ", ap[i].ssid);
    printf("SCAN %d networks\n", n);
}
#endif

static void set_link(uint8_t link, bool cts) {
    bus_set_link(link, cts);
    store_set_link(link, cts);
    printf("6551 link %s, DB9 CTS flow %s (saved as the power-on setting)\n", link ? "modem" : "db9", cts ? "on" : "off");
}

static void command(char *s) {
    while (*s == ' ') ++s;
    size_t n = strlen(s);
    while (n && s[n - 1] == ' ') s[--n] = 0;
    if (!n) return;
    const settings_t *cfg = store_get();
    if (!strcmp(s, "status")) print_status();
    else if (!strcmp(s, "help")) help();
    else if (!strcmp(s, "link db9")) set_link(LINK_DB9, cfg->cts_flow);
    else if (!strcmp(s, "cts on") || !strcmp(s, "cts off")) set_link(cfg->link, s[5] == 'n');
    else if (!strcmp(s, "reboot")) { puts("rebooting"); stdio_flush(); watchdog_reboot(0, 0, 50); for (;;) tight_loop_contents(); }
    else if (!strcmp(s, "bootsel")) { puts("USB boot mode"); stdio_flush(); sleep_ms(50); reset_usb_boot(0, 0); }
#if C128_WIFI
    else if (!strcmp(s, "link modem")) set_link(LINK_MODEM, cfg->cts_flow);
    else if (!wifi_ok) puts("Wi-Fi radio failed to start");
    else if (!strcmp(s, "scan")) console_scan();
    else if (!strcmp(s, "forget")) { net_forget(); puts("WIFI credentials erased"); }
    else if (!strcmp(s, "bridge")) {
        puts("Bridge: this port is now the modem's terminal (try AT, ATI, ATDT host:port). Reset the Pico to leave.");
        stdio_flush();
        bridge = true;
        modem_reset();
    }
    else if (!strncmp(s, "join ", 5) || !strncmp(s, "join-open ", 10)) {
        bool open = s[4] == '-';
        char ssid[33], pw[65] = "";
        const char *p = s + (open ? 10 : 5);
        bool ok = quoted(&p, ssid, sizeof ssid) && ssid[0];
        if (ok && !open) ok = quoted(&p, pw, sizeof pw) && strlen(pw) >= 8;
        while (*p == ' ') ++p;
        if (!ok || *p) { puts("Use join \"SSID\" \"PASSWORD\" (8-63 characters) or join-open \"SSID\""); return; }
        printf("WIFI joining \"%s\"...\n", ssid);
        int r = net_join(ssid, pw, 20000);
        memset(pw, 0, sizeof pw);
        puts(r ? "WIFI join failed (saved anyway; it keeps retrying)" : "WIFI connected (saved)");
        if (!r) print_status();
    }
#endif
    else { printf("Unknown command: %s\n", s); help(); }
}

static void console_service(void) {
#if C128_WIFI
    if (bridge) return;
#endif
    if (in_console) return;
    in_console = true;
    for (int budget = 64; budget; --budget) {
        int c = getchar_timeout_us(0);
        if (c < 0) break;
        if (c == '\r' || c == '\n') {
            putchar('\n');
            line[line_len] = 0; line_len = 0;
            command(line);
            fputs("> ", stdout);
        } else if ((c == 8 || c == 127) && line_len) { --line_len; fputs("\b \b", stdout); }
        else if (c >= 32 && c < 127 && line_len + 1 < sizeof line) { line[line_len++] = (char)c; putchar(c); }
    }
    stdio_flush();
    in_console = false;
}

/* Everything core 0 does between steps. Blocking waits call this. */
void net_service(void) {
    watchdog_update();
    bus_core0_poll();
    int save = bus_take_save_request();
    if (save >= 0) store_set_link(save & LINK_BIT_MODEM, (save & LINK_BIT_CTS) ? 1 : 0);
#if C128_WIFI
    if (wifi_ok) { net_poll(); modem_service(); }
    led_service();
#endif
    console_service();
}

int main(void) {
    stdio_init_all();
    bool stored = store_init();
    const settings_t *cfg = store_get();
#if C128_WIFI
    bus_init(true, cfg->link, cfg->cts_flow);   /* claims PIO0 first; CYW43 then takes another PIO */
    bus_start();
    wifi_ok = cyw43_arch_init() == 0;
    if (wifi_ok) net_init();
    modem_init(&cfg->modem);
    last_resets = bus_stats()->c128_resets;
#else
    bus_init(false, LINK_DB9, cfg->cts_flow);
    bus_start();
#endif
    watchdog_enable(8000, true);
    if (!stored) puts("Settings flash not usable: defaults in use");
    for (;;) net_service();
}
