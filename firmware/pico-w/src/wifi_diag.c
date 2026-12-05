#include <stdio.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/cyw43_arch.h"
#include "lwip/dns.h"
#include "lwip/ip4_addr.h"
#include "wifi_diag.h"

#define MAX_APS 64
typedef struct {
    uint8_t bssid[6], ssid[32], ssid_len;
    int16_t rssi;
    uint16_t channel;
} access_point;
static access_point aps[MAX_APS];
static unsigned count, omitted, scans;
static int last_error;
static uint32_t last_ms;
volatile bool wifi_diag_busy;
volatile uint32_t wifi_diag_deadline;
static bool radio_on, joining;
static uint32_t join_started;
static int join_error, link_state;
static char station_ssid[33];
static bool quiet;
void wifi_diag_quiet(bool value) { quiet=value; }

void wifi_diag_erase(void *buffer, unsigned size) {
    volatile unsigned char *p = buffer;
    while (size--) *p++ = 0;
}

__attribute__((weak)) void wifi_network_closing(void) { }
bool wifi_diag_radio(void) { return radio_on; }
int wifi_diag_link(void) { return radio_on ? link_state : join_error < 0 ? join_error : CYW43_LINK_DOWN; }
const char *wifi_diag_ssid(void) { return station_ssid; }
static void radio_off(void) {
    wifi_diag_deadline = time_us_32() + 15000000;
    wifi_diag_busy = true;
    if (radio_on) { wifi_network_closing(); cyw43_arch_deinit(); }
    radio_on = joining = false;
    memset(station_ssid,0,sizeof station_ssid);
    link_state = CYW43_LINK_DOWN;
    wifi_diag_busy = false;
}

void wifi_diag_disconnect(void) { radio_off(); }
int wifi_diag_join(const char *ssid, const char *password) {
    if (!ssid || !ssid[0] || strlen(ssid)>32) return -1;
    radio_off();
    wifi_diag_deadline = time_us_32() + 15000000;
    wifi_diag_busy = true;
    join_started = time_us_32();
    join_error = cyw43_arch_init();
    if (!join_error) {
        radio_on = true;
        cyw43_arch_enable_sta_mode();
        if (!(cyw43_state.itf_state & (1u << CYW43_ITF_STA))) join_error = -1;
        if (!join_error) join_error = cyw43_arch_wifi_connect_async(ssid, password && *password ? password : NULL,
                                    password && *password ? CYW43_AUTH_WPA2_AES_PSK : CYW43_AUTH_OPEN);
    }
    if (join_error) radio_off();
    else { joining = true; link_state = CYW43_LINK_DOWN;strcpy(station_ssid,ssid); }
    return join_error;
}

static void print_connection(void) {
    if (quiet) return;
    printf("WIFI state=%s link=%d join_error=%d radio=%s\n",
           !radio_on ? "off" : joining ? "joining" : "connected",
           link_state, join_error, radio_on ? "on" : "off");
    if (!radio_on || link_state != CYW43_LINK_UP) return;
    const struct netif *net = &cyw43_state.netif[CYW43_ITF_STA];
    char ip[16], mask[16], gateway[16], dns[16];
    ip4addr_ntoa_r(netif_ip4_addr(net), ip, sizeof ip);
    ip4addr_ntoa_r(netif_ip4_netmask(net), mask, sizeof mask);
    ip4addr_ntoa_r(netif_ip4_gw(net), gateway, sizeof gateway);
    ip4addr_ntoa_r(ip_2_ip4(dns_getserver(0)), dns, sizeof dns);
    printf("WIFI ip=%s mask=%s gateway=%s dns=%s\n", ip, mask, gateway, dns);
    printf("WIFI mac=%02X:%02X:%02X:%02X:%02X:%02X DHCP=1\n",
           net->hwaddr[0], net->hwaddr[1], net->hwaddr[2],
           net->hwaddr[3], net->hwaddr[4], net->hwaddr[5]);
}

void wifi_diag_poll(void) {
    if (!radio_on) return;
    /* A non-returning poll eventually stops watchdog feeds even if core 1
       remains healthy. No lwIP calls are made from core 1 or the timer ISR. */
    cyw43_arch_poll();
    wifi_diag_deadline = time_us_32() + 5000000;
    int link = cyw43_tcpip_link_status(&cyw43_state, CYW43_ITF_STA);
    if (link < 0) {
        join_error = link;
        if (!quiet) puts("WIFI connection failed/lost; check AP/password, then retry join");
        radio_off(); print_connection(); return;
    }
    if (link == CYW43_LINK_UP) {
        bool changed = joining || link_state != link;
        joining = false; link_state = link; join_error = 0;
        if (changed) print_connection();
        return;
    }
    if (!joining) { joining = true; join_started = time_us_32(); }
    link_state = link;
    if ((uint32_t)(time_us_32() - join_started) >= 30000000) {
        join_error = -100;
        if (!quiet) puts("WIFI timeout: association/DHCP did not complete within 30 seconds");
        radio_off(); print_connection();
    }
}

/* Quoted strings only. Accept escaped quote/backslash, reject truncation and
   trailing arguments. Parsing happens before touching an existing connection. */
static bool quoted(const char **cursor, char *out, size_t cap) {
    const char *p = *cursor;
    while (*p == ' ') ++p;
    if (*p++ != '"') return false;
    size_t n = 0;
    while (*p && *p != '"') {
        unsigned char ch = (unsigned char)*p++;
        if (ch == '\\') {
            ch = (unsigned char)*p++;
            if (ch != '\\' && ch != '"') return false;
        }
        if (ch < 32 || ch > 126 || n + 1 >= cap) return false;
        out[n++] = (char)ch;
    }
    if (*p != '"') return false;
    out[n] = 0; *cursor = p + 1; return true;
}

void wifi_diag_command(const char *line, bool scan_allowed, bool healthy) {
    if (!strcmp(line, "wifi status")) { wifi_diag_status(); return; }
    if (!strcmp(line, "wifi off")) { radio_off(); print_connection(); return; }
    if (!strcmp(line, "wifi scan")) {
        if (!scan_allowed || radio_on) puts("WIFI scan refused: use disarm and wifi off; check status/fault");
        else wifi_diag_scan();
        return;
    }
    bool open = !strncmp(line, "wifi join-open ", 15);
    if (!open && strncmp(line, "wifi join ", 10)) {
        puts("Use wifi status | scan | off | join \"SSID\" \"PASSWORD\" | join-open \"SSID\""); return;
    }
    char ssid[33] = {0}, password[64] = {0};
    const char *p = line + (open ? 15 : 10);
    bool valid = quoted(&p, ssid, sizeof ssid) && ssid[0];
    if (valid && !open) valid = *p == ' ' && quoted(&p, password, sizeof password) && strlen(password) >= 8;
    while (*p == ' ') ++p;
    valid = valid && !*p;
    if (!valid) puts("WIFI invalid credentials syntax: quoted SSID 1-32 bytes; WPA2 password 8-63 bytes");
    else if (!healthy) puts("WIFI join refused: firmware fault; inspect status first");
    else if (radio_on) puts("WIFI already active: use wifi off before joining another network");
    else {
        if (wifi_diag_join(ssid, open ? NULL : password)) print_connection();
        else puts("WIFI joining: 2.4GHz, DHCP; use wifi status (credentials not saved)");
    }
    wifi_diag_erase(ssid, sizeof ssid);
    wifi_diag_erase(password, sizeof password);
}

static int found_ap(void *unused, const cyw43_ev_scan_result_t *result) {
    (void)unused;
    if (!result) return 0;
    unsigned index;
    for (index = 0; index < count; ++index)
        if (!memcmp(aps[index].bssid, result->bssid, 6)) break;
    if (index == count) {
        if (count == MAX_APS) { ++omitted; return 0; }
        ++count;
    }
    access_point *ap = &aps[index];
    memcpy(ap->bssid, result->bssid, 6);
    ap->ssid_len = result->ssid_len <= 32 ? result->ssid_len : 32;
    memcpy(ap->ssid, result->ssid, ap->ssid_len);
    ap->rssi = result->rssi;
    ap->channel = result->channel;
    return 0;
}

static void print_aps(void) {
    /* Sort strongest first; never write raw network-supplied control characters
       into a terminal. SSIDs are byte strings, not NUL-terminated trusted text. */
    for (unsigned i = 0; i < count; ++i) {
        unsigned best = i;
        for (unsigned j = i + 1; j < count; ++j)
            if (aps[j].rssi > aps[best].rssi) best = j;
        access_point tmp = aps[i]; aps[i] = aps[best]; aps[best] = tmp;
        char name[32*4 + 1]; size_t n = 0;
        for (unsigned j = 0; j < aps[i].ssid_len; ++j) {
            uint8_t ch = aps[i].ssid[j];
            if (ch >= 32 && ch <= 126 && ch != '"' && ch != '\\') name[n++] = (char)ch;
            else n += (size_t)snprintf(name + n, sizeof name - n, "\\x%02X", ch);
        }
        name[n] = 0;
        printf("AP %u channel=%u rssi=%d ssid=\"%s\"\n", i+1, aps[i].channel, aps[i].rssi, name);
    }
}

void wifi_diag_scan(void) {
    uint32_t started = time_us_32();
    wifi_diag_deadline = started + 15000000;
    wifi_diag_busy = true;
    ++scans; count = omitted = 0; last_error = 0;
    memset(aps, 0, sizeof aps);
    puts("WIFI scan starting: passive 2.4GHz; CPC bus disabled; allow up to 15 seconds");
    last_error = cyw43_arch_init(); /* SDK default worldwide country settings */
    if (!last_error) {
        cyw43_arch_enable_sta_mode();
        if (!(cyw43_state.itf_state & (1u << CYW43_ITF_STA))) last_error = -1;
        if (!last_error) {
            cyw43_wifi_scan_options_t options = {0};
            options.scan_type = 1; /* listen for beacons; no active scan probes */
            last_error = cyw43_wifi_scan(&cyw43_state, &options, NULL, found_ap);
            while (!last_error && cyw43_wifi_scan_active(&cyw43_state)) {
                cyw43_arch_poll();
                if ((uint32_t)(time_us_32()-started) >= 12000000) last_error = -2;
                sleep_ms(1);
            }
        }
        cyw43_arch_deinit(); /* remove IRQ/DMA/PIO resources and power WLAN off */
    }
    last_ms = (time_us_32()-started)/1000;
    print_aps();
    printf("WIFI scan %s: aps=%u omitted=%u error=%d elapsed_ms=%lu radio=off\n",
           last_error ? "failed" : "complete", count, omitted, last_error, (unsigned long)last_ms);
    wifi_diag_busy = false;
}

void wifi_diag_status(void) {
    printf("WIFI scans=%u last=%s aps=%u omitted=%u error=%d elapsed_ms=%lu radio=%s\n",
           scans, !scans ? "not-run" : last_error ? "failed" : "complete",
           count, omitted, last_error, (unsigned long)last_ms, radio_on ? "on" : "off");
    print_connection();
}
