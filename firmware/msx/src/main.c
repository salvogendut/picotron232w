/* SPDX-License-Identifier: GPL-3.0-or-later
   PICOTRON/232/W MSX cartridge firmware.

   Core 1 (bus.c) answers the MSX I/O bus: a 16550 UART for the DB9 at 80h
   (or 20h) and, on Pico W / Pico 2 W, the ESP8266 UNAPI ports 06h/07h.
   Core 0 (this file) runs the Wi-Fi stack, the UNAPI protocol (esp.c), the
   16550 line settings, the white Wi-Fi LED, the settings store and a USB
   console. */
#include "bus.h"
#include "pins.h"
#include "store.h"
#include "version.h"
#include "hardware/gpio.h"
#include "hardware/watchdog.h"
#include "pico/bootrom.h"
#include "pico/stdio.h"
#include "pico/stdio_usb.h"
#include "pico/stdlib.h"
#include <stdio.h>
#include <string.h>
#if MSX_WIFI
#include "esp.h"
#include "net.h"
#include "pico/cyw43_arch.h"
#include "lwip/ip4_addr.h"
#endif

#if MSX_WIFI
static bool wifi_ok, in_esp, bridge;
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

/* ---- ESP channel ---------------------------------------------------------- */
#if MSX_WIFI
void esp_emit(const uint8_t *d, uint32_t n) {
    if (bridge) {
        for (uint32_t i = 0; i < n; ++i) putchar_raw(d[i]);
        stdio_flush();
        return;
    }
    uint32_t t0 = net_ms();
    /* The MSX normally reads a reply long before the 8 KB ring fills. */
    while (!bus_esp_send(d, n)) {
        if (net_ms() - t0 > 2000 || bus_msx_in_reset()) return;
        net_service();
    }
    led_off_until = net_ms() + 30;
}

static void esp_service(void) {
    const bus_stats_t *st = bus_stats();
    if (st->msx_resets != last_resets) { last_resets = st->msx_resets; esp_msx_reset(); }
    if (in_esp) return;
    in_esp = true;
    for (int budget = 256; budget; --budget) {
        int b = bridge ? getchar_timeout_us(0) : bus_esp_getc();
        if (b < 0) break;
        esp_feed((uint8_t)b);
    }
    esp_poll();
    in_esp = false;
}

static void led_service(void) {
    bool on = net_link_up() && (int32_t)(net_ms() - led_off_until) >= 0;
    gpio_put(PIN_WIFI_LED, on);
}
#endif

/* ---- USB console ------------------------------------------------------------ */

static void print_status(void) {
    const bus_stats_t *st = bus_stats();
    printf("PICOTRON/232/W MSX %s (%s, %s)\n", MSX_FW_VERSION, PICO_BOARD, CHIP);
    printf("UART 16550 at %02Xh, %lu bps, MSX %s\n", bus_uart_base(), (unsigned long)bus_uart_baud(),
           bus_msx_in_reset() ? "in reset" : "running");
    printf("BUS reads=%lu writes=%lu resets=%lu uart_rx_drops=%lu\n", (unsigned long)st->reads,
           (unsigned long)st->writes, (unsigned long)st->msx_resets, (unsigned long)st->uart_rx_drops);
#if MSX_WIFI
    printf("ESP UNAPI ports 06h/07h: %s, underruns=%lu rx_drops=%lu\n", wifi_ok ? "on" : "radio failed",
           (unsigned long)st->esp_underruns, (unsigned long)st->esp_rx_drops);
    if (!wifi_ok) return;
    uint8_t ip[4], gw[4], dns[4];
    net_get_ip(1, ip); net_get_ip(4, gw); net_get_ip(5, dns);
    const char *ssid = store_ssid();
    printf("WIFI ssid=\"%s\" status=%d link=%s ip=%u.%u.%u.%u gw=%u.%u.%u.%u dns=%u.%u.%u.%u\n",
           ssid[0] ? ssid : "(none)", net_station_status(), net_link_up() ? "up" : "down",
           ip[0], ip[1], ip[2], ip[3], gw[0], gw[1], gw[2], gw[3], dns[0], dns[1], dns[2], dns[3]);
#else
    puts("Wi-Fi: not on this board (Pico / Pico 2): ports 06h/07h are left free");
#endif
}

static void help(void) {
    puts("Commands: status | uart 80 | uart 20 | reboot | bootsel | help");
#if MSX_WIFI
    puts("          scan | join \"SSID\" \"PASSWORD\" | join-open \"SSID\" | forget | bridge");
#endif
}

#if MSX_WIFI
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

static void command(char *s) {
    while (*s == ' ') ++s;
    size_t n = strlen(s);
    while (n && s[n - 1] == ' ') s[--n] = 0;
    if (!n) return;
    if (!strcmp(s, "status")) print_status();
    else if (!strcmp(s, "help")) help();
    else if (!strcmp(s, "uart 80") || !strcmp(s, "uart 20")) {
        uint8_t base = s[5] == '8' ? 0x80 : 0x20;
        store_set_uart_base(base); bus_set_uart_base(base);
        printf("UART moved to %02Xh (saved)\n", base);
    } else if (!strcmp(s, "reboot")) { puts("rebooting"); stdio_flush(); watchdog_reboot(0, 0, 50); for (;;) tight_loop_contents(); }
    else if (!strcmp(s, "bootsel")) { puts("USB boot mode"); stdio_flush(); sleep_ms(50); reset_usb_boot(0, 0); }
#if MSX_WIFI
    else if (!wifi_ok) puts("Wi-Fi radio failed to start");
    else if (!strcmp(s, "scan")) console_scan();
    else if (!strcmp(s, "forget")) { net_forget(); puts("WIFI credentials erased"); }
    else if (!strcmp(s, "bridge")) {
        puts("BRIDGE: this USB port now speaks the ESP UNAPI protocol; reboot to leave");
        stdio_flush();
        stdio_set_translate_crlf(&stdio_usb, false);
        bridge = true;
        esp_init(&store_get()->esp);
    } else if (!strncmp(s, "join ", 5) || !strncmp(s, "join-open ", 10)) {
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
#if MSX_WIFI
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

/* Everything core 0 does between protocol steps. Blocking waits call this. */
void net_service(void) {
    watchdog_update();
    bus_core0_poll();
#if MSX_WIFI
    if (wifi_ok) net_poll();
    esp_service();
    led_service();
#endif
    console_service();
}

int main(void) {
    stdio_init_all();
    bool stored = store_init();
    const settings_t *cfg = store_get();
#if MSX_WIFI
    bus_init(true, cfg->uart_base);     /* claims PIO0 first; CYW43 then takes another PIO */
    bus_start();
    wifi_ok = cyw43_arch_init() == 0;
    if (wifi_ok) net_init();
    esp_init(&cfg->esp);
    last_resets = bus_stats()->msx_resets;
#else
    bus_init(false, cfg->uart_base);
    bus_start();
#endif
    watchdog_enable(8000, true);
    if (!stored) puts("Settings flash not usable: defaults in use");
    for (;;) net_service();
}
