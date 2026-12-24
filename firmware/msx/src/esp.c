/* SPDX-License-Identifier: GPL-3.0-or-later
   ESP8266 UNAPI firmware protocol 1.6 for the PICOTRON/232/W MSX cartridge.

   The command set, framing, replies, error codes, checks and timing follow
   ESP8266-UNAPI-Firmware 1.6, Copyright (c) 2019 - 2026 Oduvaldo Pavan Junior
   (https://github.com/ducasp/ESP8266-UNAPI-Firmware), licensed under the GNU
   LGPL version 2.1 or later, so his ESP UNAPI BIOS and RAM driver run
   unmodified. This file adapts that behaviour to the Pico W network stack. As
   LGPL-2.1 section 3 permits, it is distributed under the GNU GPL version 3
   or later. Differences from the ESP firmware are listed in
   firmware/msx/README.md.

   Framing, MSX to card:  command [size MSB, size LSB, data...]
   Card to MSX, regular:  command, result, size MSB, size LSB, data...
   Card to MSX, quick:    command, result
   A few commands answer with raw text ("OK", "Ready", "R0"). */
#include "esp.h"
#include "net.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_CMD_DATA 2148
#define MAX_RCV 2048
enum { CONN_CLOSED, CONN_UDP, CONN_TCP_ACTIVE, CONN_TCP_PASSIVE };
enum { P_IDLE, P_SIZE, P_DATA };
enum { LAST_NONE, LAST_QUICK, LAST_REGULAR };

static esp_config_t cfg;
static uint8_t conn[NET_SLOTS], transient[NET_SLOTS];
static uint16_t lport[NET_SLOTS];

static uint8_t pstate, pcmd, pstep;
static uint16_t plen, pgot;
static uint32_t plast;
static uint8_t pdata[MAX_CMD_DATA + 1];

static uint8_t out[4 + MAX_RCV + 16];       /* also the last response, for 'r' */
static uint32_t out_len;
static uint8_t last_kind;
static uint8_t raw_buf[3 + 40 * 35];

static bool wifi_on, hold, skip_state_check;
static bool radio_timer;
static uint32_t radio_off_at;
static bool got_cmd;
static uint8_t ready_left;
static uint32_t ready_at, restart_at;
static bool restart_pending;

static const char BANNER[] = "TCP-IP UNAPI PICOTRON/232/W MSX v1.6\r\nReady\r\n";

/* ---- output ------------------------------------------------------------ */

static void resp(uint8_t c, uint8_t rc, uint16_t n, const uint8_t *d) {
    out[0] = c; out[1] = rc; out[2] = (uint8_t)(n >> 8); out[3] = (uint8_t)n;
    if (n && d != out + 4) memmove(out + 4, d, n);
    out_len = 4u + n; last_kind = LAST_REGULAR;
    esp_emit(out, out_len);
}
static void quick(uint8_t c, uint8_t rc) {
    out[0] = c; out[1] = rc; out_len = 2; last_kind = LAST_QUICK;
    esp_emit(out, 2);
}
static void text(const char *s) { esp_emit((const uint8_t *)s, (uint32_t)strlen(s)); }

/* ---- radio and connection bookkeeping ------------------------------------ */

static int open_conns(void) {
    int n = 0;
    for (int i = 0; i < NET_SLOTS; ++i) if (conn[i] != CONN_CLOSED) ++n;
    return n;
}
static void schedule_radio_off(void) {
    radio_timer = true;
    radio_off_at = net_ms() + (uint32_t)cfg.radio_off_s * 1000u;
}
static void radio_on(void) {
    if (wifi_on) return;
    wifi_on = true; net_radio(true);
    if (!cfg.always_on) schedule_radio_off();
}
static void disable_radio(void) {
    if (!open_conns() && !hold && (pstate == P_IDLE || skip_state_check)) {
        if (wifi_on) { wifi_on = false; net_radio(false); }
    } else if (!cfg.always_on && cfg.auto_clock != 3) schedule_radio_off();
}
static void close_slot(int s, bool abort) {
    if (conn[s] == CONN_UDP) net_udp_close(s);
    else if (conn[s] != CONN_CLOSED) net_tcp_close(s, abort);
    conn[s] = CONN_CLOSED; lport[s] = 0; transient[s] = 0;
}
static void warm_boot(void) {
    for (int s = 0; s < NET_SLOTS; ++s) close_slot(s, false);
    if (!wifi_on && cfg.auto_clock != 3) radio_on();
}
static void apply_ip(void) {
    net_set_static(cfg.ip_auto, cfg.dns_auto, cfg.ip, cfg.mask, cfg.gw, cfg.dns1, cfg.dns2);
}
/* Mirrors the ESP firmware's CheckActiveLocalPort: 0xFFFF picks a free random port. */
static bool local_port_free(uint16_t *port) {
    if (*port == 0xffff) {
        for (;;) {
            uint16_t p = (uint16_t)(16384 + rand() % 16383);
            bool used = false;
            for (int i = 0; i < NET_SLOTS; ++i) if (lport[i] == p) used = true;
            if (!used) { *port = p; return true; }
        }
    }
    for (int i = 0; i < NET_SLOTS; ++i) if (lport[i] == *port) return false;
    return true;
}
static int free_slot(void) {
    for (int i = 0; i < NET_SLOTS; ++i) if (conn[i] == CONN_CLOSED) return i;
    return -1;
}
static bool is_zero(const uint8_t ip[4]) { return !(ip[0] | ip[1] | ip[2] | ip[3]); }
static uint8_t gmt_byte(void) { return cfg.gmt >= 0 ? (uint8_t)cfg.gmt : (uint8_t)((-cfg.gmt) | 0x80); }

/* ---- commands without data ----------------------------------------------- */

static void ap_status(void) {
    uint8_t d[34];
    const char *ssid = net_ssid();
    size_t n = strlen(ssid);
    if (n > 32) n = 32;
    d[0] = (uint8_t)net_station_status();
    memcpy(d + 1, ssid, n); d[1 + n] = 0;
    resp('g', UNAPI_OK, (uint16_t)(2 + n), d);
}

static void scan_results(void) {
    net_ap_t ap[40];
    int n = net_scan_results(ap, 40);
    uint32_t k = 0;
    raw_buf[k++] = 's';
    if (n >= 0) {
        raw_buf[k++] = 0; raw_buf[k++] = (uint8_t)n;
        for (int i = 0; i < n; ++i) {
            size_t l = strlen(ap[i].ssid);    /* net_ap_t holds at most 32 + NUL */
            memcpy(raw_buf + k, ap[i].ssid, l); k += (uint32_t)l;
            raw_buf[k++] = 0;
            raw_buf[k++] = ap[i].open ? 'O' : 'E';
        }
    } else raw_buf[k++] = n == -1 ? UNAPI_NO_DATA : UNAPI_NO_NETWORK;
    esp_emit(raw_buf, k);
}

static void get_time(void) {
    uint32_t t;
    if (!net_time(&t, 0)) {
        if (!net_wait_link(6500)) { quick('G', UNAPI_NO_NETWORK); return; }
        if (!net_time(&t, 4000)) { quick('G', UNAPI_NO_NETWORK); return; }
    }
    int64_t local = (int64_t)t + (int64_t)cfg.gmt * 3600;
    int64_t days = local / 86400, sec = local % 86400;
    /* Days since 1970-01-01 to a civil date (Howard Hinnant's algorithm). */
    int64_t z = days + 719468, era = z / 146097;
    unsigned doe = (unsigned)(z - era * 146097);
    unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    unsigned mday = doy - (153 * mp + 2) / 5 + 1, mon = mp < 10 ? mp + 3 : mp - 9;
    unsigned year = (unsigned)(yoe + era * 400) + (mon <= 2);
    uint8_t d[7] = { (uint8_t)(sec % 60), (uint8_t)(sec / 60 % 60), (uint8_t)(sec / 3600), (uint8_t)mday,
                     (uint8_t)mon, (uint8_t)year, (uint8_t)(year >> 8) };
    resp('G', UNAPI_OK, 7, d);
}

static bool takes_data(uint8_t c) {
    switch (c) {
    case 1: case 2: case 3: case 6: case 8: case 9: case 10: case 11: case 12: case 13:
    case 14: case 15: case 16: case 17: case 18: case 25: case 26:
    case 200: case 201: case 202: case 206: case 210:
    case 'A': case 'U': case 'u': case 'Z': case 'Y': case 'z': case 'T': case 'C':
        return true;
    default:
        return false;
    }
}

static void start_command(uint8_t c) {
    got_cmd = true;
    if (c != 'h' && c != 'R' && c != '?' && !wifi_on && cfg.auto_clock != 3) radio_on();
    switch (c) {
    case 'I': quick(c, UNAPI_NO_DATA); break;           /* no TLS certificate store */
    case 'r':
        if (last_kind != LAST_NONE) esp_emit(out, out_len);
        break;
    case 'W': warm_boot(); text("Ready\r\n"); break;
    case 'E': quick(c, UNAPI_INV_PARAM); break;          /* no firmware update in progress */
    case 'R':
        text("R0");
        restart_pending = true; restart_at = net_ms() + 300;
        break;
    case 'g': ap_status(); break;
    case '?': text("OK"); break;
    case 'G': get_time(); break;
    case 'H': hold = true; radio_on(); quick(c, UNAPI_OK); break;
    case 'h':
        hold = false;
        if (cfg.auto_clock == 3) { wifi_on = false; net_radio(false); }
        quick(c, UNAPI_OK);
        break;
    case 'c': { uint8_t d[2] = { cfg.auto_clock, gmt_byte() }; resp(c, UNAPI_OK, 2, d); break; }
    case 'Q': {
        char s[16];
        int n = snprintf(s, sizeof s, "%s:%u", cfg.nagle ? "ON" : "OFF", (unsigned)cfg.radio_off_s);
        resp(c, UNAPI_OK, (uint16_t)n, (const uint8_t *)s);
        break;
    }
    case 'V': { const uint8_t v[3] = { 'V', 1, 6 }; esp_emit(v, 3); break; }
    case 'S': net_scan_start(); quick('S', UNAPI_OK); break;
    case 's': scan_results(); break;
    case 'O': skip_state_check = true; disable_radio(); skip_state_check = false; quick(c, UNAPI_OK); break;
    case 'o': quick(c, UNAPI_OK); break;                /* "RS232 off" would end all contact: ignored */
    case 'a': net_forget(); quick(c, UNAPI_OK); break;
    case 'N': cfg.nagle = 0; esp_save_config(&cfg); net_set_nodelay(true); quick(c, UNAPI_OK); break;
    case 'D': cfg.nagle = 1; esp_save_config(&cfg); net_set_nodelay(false); quick(c, UNAPI_OK); break;
    default:
        if (takes_data(c)) { pcmd = c; pstep = 0; pstate = P_SIZE; }
        break;                                          /* anything else is ignored, as by the ESP */
    }
}

/* ---- commands with data --------------------------------------------------- */

static void get_capab(const uint8_t *d, uint16_t n) {
    if (n != 1 || !d[0] || d[0] > 4) { resp(1, UNAPI_INV_PARAM, 0, NULL); return; }
    uint8_t free_conns = (uint8_t)(NET_SLOTS - open_conns());
    switch (d[0]) {
    case 1: {   /* the ESP's flags without TLS and certificate checks; link level 4 (Wi-Fi) */
        static const uint8_t c1[5] = { 0x2c, 0x44, 0x96, 0x0c, 4 };
        resp(1, UNAPI_OK, 5, c1);
        break;
    }
    case 2: { uint8_t c2[6] = { 4, 4, free_conns, free_conns, 0, 0 }; resp(1, UNAPI_OK, 6, c2); break; }
    case 3: { static const uint8_t c3[4] = { 1500 & 0xff, 1500 >> 8, 2048 & 0xff, 2048 >> 8 }; resp(1, UNAPI_OK, 4, c3); break; }
    default: { static const uint8_t c4[5] = { 0xf7, 0, 0, 0, 0 }; resp(1, UNAPI_OK, 5, c4); break; }
    }
}

/* The ESP firmware's test for a dotted IPv4 literal, kept as is. */
static bool parse_ip(const char *s, uint16_t len, uint8_t ip[4]) {
    if (len >= 16) return false;
    int points = 0;
    for (uint16_t i = 0; i < len; ++i) {
        if (s[i] == '.') { if (++points > 3) return false; }
        else if (s[i] < '0' || s[i] > '9') return false;
    }
    if (points != 3) return false;
    const char *p = s;
    for (int i = 0; i < 4; ++i) {
        int v = atoi(p);
        if (v >= 0x100) return false;
        ip[i] = (uint8_t)v;
        if (i < 3) { p = strchr(p, '.'); if (!p) return false; ++p; }
    }
    return true;
}

static void dns_query(uint8_t c, const uint8_t *d, uint16_t n) {
    uint8_t ip[4];
    const char *name;
    uint16_t len;
    bool literal = false;
    if (c == 206) {
        if (n < 2 || (d[0] & 0xf8)) { resp(c, UNAPI_INV_PARAM, 0, NULL); return; }
        name = (const char *)d + 1; len = (uint16_t)(n - 1);
        literal = parse_ip(name, len, ip);
        if ((d[0] & 2) && !literal) { resp(c, UNAPI_INV_IP, 0, NULL); return; }
    } else {
        if (n < 1) { resp(c, UNAPI_INV_PARAM, 0, NULL); return; }
        name = (const char *)d; len = n;
    }
    net_wait_link(10000);
    if (literal) { resp(c, UNAPI_OK, 4, ip); return; }
    if (net_dns(name, ip) || is_zero(ip) || (ip[0] & ip[1] & ip[2] & ip[3]) == 0xff) resp(c, UNAPI_DNS, 0, NULL);
    else resp(c, UNAPI_OK, 4, ip);
}

static void tcp_open(const uint8_t *d, uint16_t n) {
    const uint8_t *ip = d;
    uint16_t rport = (uint16_t)(d[4] | d[5] << 8), lp = (uint16_t)(d[6] | d[7] << 8);
    uint8_t flags = d[10];
    bool passive = flags & 1, zero = is_zero(ip);
    net_wait_link(10000);
    if (n < 11 || !lp || (flags & 0xf0) || ((flags & 4) && n < 12) || ((flags & 1) && (flags & 4)) ||
        (!(flags & 1) && !(flags & 4) && (flags & 8)) || (!passive && zero) || (passive && !zero)) {
        resp(13, UNAPI_INV_PARAM, 0, NULL); return;
    }
    if (!net_link_up()) { resp(13, UNAPI_NO_NETWORK, 0, NULL); return; }
    if (flags & 4) { resp(13, UNAPI_INV_PARAM, 0, NULL); return; }     /* TLS: not on this card */
    uint8_t t = (flags & 2) ? 0 : 1;
    int s;
    if (passive) {
        if ((s = free_slot()) < 0) { resp(13, UNAPI_NO_FREE_CONN, 0, NULL); return; }
        if (lp == 0xffff) lp = (uint16_t)(16384 + rand() % 16383);
        if (!net_tcp_listen(s, lp)) { resp(13, UNAPI_NO_FREE_CONN, 0, NULL); return; }
        conn[s] = CONN_TCP_PASSIVE; lport[s] = lp; transient[s] = t;
    } else {
        if (!local_port_free(&lp)) { resp(13, UNAPI_CONN_EXISTS, 0, NULL); return; }
        if ((s = free_slot()) < 0) { resp(13, UNAPI_NO_FREE_CONN, 0, NULL); return; }
        uint16_t bound;
        if (!net_tcp_connect(s, ip, rport, lp, &bound)) {
            uint8_t why = 0;
            resp(13, UNAPI_NO_CONN, 1, &why); return;
        }
        conn[s] = CONN_TCP_ACTIVE; lport[s] = bound; transient[s] = t;
    }
    uint8_t num = (uint8_t)(s + 1);
    resp(13, UNAPI_OK, 1, &num);
}

static void udp_open(const uint8_t *d, uint16_t n) {
    uint16_t lp = (uint16_t)(d[0] | d[1] << 8);
    if (n != 3 || !lp || (lp >= 0xfff0 && lp != 0xffff) || d[2] > 1) { resp(8, UNAPI_INV_PARAM, 0, NULL); return; }
    if (!net_link_up()) { resp(8, UNAPI_NO_NETWORK, 0, NULL); return; }
    if (!local_port_free(&lp)) { resp(8, UNAPI_CONN_EXISTS, 0, NULL); return; }
    int s = free_slot();
    if (s < 0) { resp(8, UNAPI_NO_FREE_CONN, 0, NULL); return; }
    if (net_udp_open(s, lp)) { resp(8, UNAPI_CONN_EXISTS, 0, NULL); return; }
    conn[s] = CONN_UDP; lport[s] = lp; transient[s] = d[2];
    uint8_t num = (uint8_t)(s + 1);
    resp(8, UNAPI_OK, 1, &num);
}

static void close_cmd(uint8_t c, const uint8_t *d, uint16_t n) {
    bool udp = c == 9;
    if (n != 1) { resp(c, UNAPI_INV_PARAM, 0, NULL); return; }
    if (d[0] > NET_SLOTS) { resp(c, UNAPI_NO_CONN, 0, NULL); return; }
    if (d[0]) {
        int s = d[0] - 1;
        bool match = udp ? conn[s] == CONN_UDP : (conn[s] == CONN_TCP_ACTIVE || conn[s] == CONN_TCP_PASSIVE);
        if (!match) { resp(c, UNAPI_NO_CONN, 0, NULL); return; }
        close_slot(s, c == 15);
    } else {
        for (int s = 0; s < NET_SLOTS; ++s) {
            bool match = udp ? conn[s] == CONN_UDP : (conn[s] == CONN_TCP_ACTIVE || conn[s] == CONN_TCP_PASSIVE);
            if (match && transient[s]) close_slot(s, c == 15);
        }
    }
    resp(c, UNAPI_OK, 0, NULL);
}

static void tcp_state(int s) {
    uint8_t r[16] = { 0 };
    net_tcp_info_t i;
    bool tcp = conn[s] == CONN_TCP_ACTIVE || conn[s] == CONN_TCP_PASSIVE;
    if (tcp && net_tcp_info(s, &i) && i.has_client) {
        uint16_t tx = i.tx_free > 2048 ? 2048 : i.tx_free;
        r[1] = i.rx_avail ? 4 : (i.state ? i.state : 7);   /* gone = CLOSE-WAIT, as on the ESP */
        r[2] = (uint8_t)i.rx_avail; r[3] = (uint8_t)(i.rx_avail >> 8);
        r[6] = (uint8_t)tx; r[7] = (uint8_t)(tx >> 8);
        memcpy(r + 8, i.rip, 4);
        r[12] = (uint8_t)i.rport; r[13] = (uint8_t)(i.rport >> 8);
        r[14] = (uint8_t)lport[s]; r[15] = (uint8_t)(lport[s] >> 8);
        resp(16, UNAPI_OK, 16, r);
    } else if (conn[s] == CONN_TCP_PASSIVE) {
        r[1] = 1;                                           /* LISTEN */
        r[14] = (uint8_t)lport[s]; r[15] = (uint8_t)(lport[s] >> 8);
        resp(16, UNAPI_OK, 16, r);
    } else resp(16, UNAPI_NO_CONN, 0, NULL);
}

static void udp_state(uint8_t c, int s) {
    uint8_t r[9] = { 0 }, ip[4] = { 0 };
    uint16_t len = 0, port = 0;
    bool any = net_udp_peek(s, &len, ip, &port);
    if (!any) { len = 0; port = 0; memset(ip, 0, 4); }
    if (c == 10) {
        r[0] = (uint8_t)lport[s]; r[1] = (uint8_t)(lport[s] >> 8);
        r[2] = any ? 1 : 0; r[3] = (uint8_t)len; r[4] = (uint8_t)(len >> 8);
        resp(c, UNAPI_OK, 5, r);
    } else {
        r[0] = any ? 1 : 0; r[1] = (uint8_t)len; r[2] = (uint8_t)(len >> 8);
        memcpy(r + 3, ip, 4); r[7] = (uint8_t)port; r[8] = (uint8_t)(port >> 8);
        resp(c, UNAPI_OK, 9, r);
    }
}

static void config_autoip(const uint8_t *d, uint16_t n) {
    if (n != 2 || d[0] > 1 || (d[0] == 1 && (d[1] > 3 || d[1] == 2))) { resp(25, UNAPI_INV_PARAM, 0, NULL); return; }
    if (d[0]) {
        bool ipa = d[1] & 1, dnsa = (d[1] & 2) != 0;
        if (ipa != (bool)cfg.ip_auto) {
            if (ipa) { memset(cfg.ip, 0, 4); memset(cfg.mask, 0, 4); memset(cfg.gw, 0, 4); }
            else {     /* automatic -> manual: the current addresses become the manual ones */
                if (is_zero(cfg.ip)) net_get_ip(1, cfg.ip);
                if (is_zero(cfg.gw)) net_get_ip(4, cfg.gw);
                if (is_zero(cfg.mask)) net_get_ip(3, cfg.mask);
            }
        }
        if (dnsa != (bool)cfg.dns_auto) {
            if (!dnsa) {
                if (is_zero(cfg.dns1)) net_get_ip(5, cfg.dns1);
                if (is_zero(cfg.dns2)) net_get_ip(6, cfg.dns2);
            } else { memset(cfg.dns1, 0, 4); memset(cfg.dns2, 0, 4); }
        }
        cfg.ip_auto = ipa; cfg.dns_auto = dnsa;
        esp_save_config(&cfg);
        apply_ip();
    }
    uint8_t v = (uint8_t)((cfg.ip_auto ? 1 : 0) | (cfg.dns_auto ? 2 : 0));
    resp(25, UNAPI_OK, 1, &v);
}

static void config_ip(const uint8_t *d, uint16_t n) {
    if (n != 5 || !d[0] || d[0] == 2 || d[0] > 6) { resp(26, UNAPI_INV_PARAM, 0, NULL); return; }
    uint8_t *dst = d[0] == 1 ? cfg.ip : d[0] == 3 ? cfg.mask : d[0] == 4 ? cfg.gw : d[0] == 5 ? cfg.dns1 : cfg.dns2;
    memcpy(dst, d + 1, 4);
    if ((d[0] <= 4 && !cfg.ip_auto) || (d[0] >= 5 && !cfg.dns_auto)) apply_ip();
    esp_save_config(&cfg);
    resp(26, UNAPI_OK, 0, NULL);
}

static void connect_ap(const uint8_t *d, uint16_t n) {
    char ssid[33], pwd[65];
    if (n < 3) { quick('A', UNAPI_INV_PARAM); return; }
    uint16_t i;
    bool ok = false;
    for (i = 0; i < 33 && i < n; ++i) {
        ssid[i] = (char)d[i];
        if (!d[i]) { ok = true; ++i; break; }
    }
    if (!ok) { quick('A', UNAPI_INV_PARAM); return; }
    uint16_t k = 0;
    while (i < n && k < 64) pwd[k++] = (char)d[i++];
    pwd[k] = 0;
    quick('A', net_join(ssid, pwd, 10000) ? UNAPI_NO_NETWORK : UNAPI_OK);
}

static void process(void) {
    const uint8_t c = pcmd, *d = pdata;
    const uint16_t n = plen;
    uint8_t num = n ? d[0] : 0;
    int s = num - 1;
    bool valid = num >= 1 && num <= NET_SLOTS;
    pdata[n] = 0;
    switch (c) {
    case 'Z': case 'Y': case 'z': quick(c, UNAPI_INV_PARAM); break;    /* no serial firmware update */
    case 'U': case 'u': quick(c, n < 4 ? UNAPI_INV_PARAM : UNAPI_NO_DATA); break;   /* no OTA update */
    case 'C':
        if (n != 2 || d[0] > 3 || (d[1] > 12 && (d[1] < 129 || d[1] > 140))) { quick(c, UNAPI_INV_PARAM); break; }
        if (cfg.auto_clock == 3 && d[0] != 3) { cfg.auto_clock = d[0]; radio_on(); }
        cfg.auto_clock = d[0];
        cfg.gmt = (int8_t)(d[1] > 12 ? -(d[1] & 0x7f) : d[1]);
        esp_save_config(&cfg);
        if (cfg.auto_clock == 3) { skip_state_check = true; disable_radio(); skip_state_check = false; }
        quick(c, UNAPI_OK);
        break;
    case 'T': {
        if (n != 2) { quick(c, UNAPI_INV_PARAM); break; }
        unsigned v = (unsigned)d[0] * 256u + d[1];
        if (v > 600) v = 600;
        if (v && v < 30) v = 30;
        cfg.radio_off_s = (uint16_t)v; cfg.always_on = v ? 0 : 1;
        if (cfg.always_on) radio_timer = false;
        esp_save_config(&cfg);
        quick(c, UNAPI_OK);
        break;
    }
    case 25: config_autoip(d, n); break;
    case 26: config_ip(d, n); break;
    case 'A': connect_ap(d, n); break;
    case 1: get_capab(d, n); break;
    case 2: {
        if (n != 1 || !d[0] || d[0] > 6) { resp(c, UNAPI_INV_PARAM, 0, NULL); break; }
        uint8_t ip[4] = { 0 };
        net_wait_link(10000);
        if (d[0] != 2) net_get_ip(d[0], ip);
        resp(c, UNAPI_OK, 4, ip);
        break;
    }
    case 3: {
        if (n) { resp(c, UNAPI_INV_PARAM, 0, NULL); break; }
        int st = net_station_status();
        uint8_t v = st == 5 ? 2 : st == 1 ? 1 : 0;
        resp(c, UNAPI_OK, 1, &v);
        break;
    }
    case 6: case 206: dns_query(c, d, n); break;
    case 13: tcp_open(d, n); break;
    case 8: udp_open(d, n); break;
    case 9: case 14: case 15: close_cmd(c, d, n); break;
    case 16:
        if (n != 1) resp(c, UNAPI_INV_PARAM, 0, NULL);
        else if (!valid) resp(c, UNAPI_NO_CONN, 0, NULL);
        else tcp_state(s);
        break;
    case 10: case 210:
        if (n != 1) resp(c, UNAPI_INV_PARAM, 0, NULL);
        else if (!valid || conn[s] != CONN_UDP) resp(c, UNAPI_NO_CONN, 0, NULL);
        else udp_state(c, s);
        break;
    case 17:
        if (n < 3 || (d[1] & 0xfc)) resp(c, UNAPI_INV_PARAM, 0, NULL);
        else if (!net_link_up()) resp(c, UNAPI_NO_NETWORK, 0, NULL);
        else if (!valid) resp(c, UNAPI_NO_CONN, 0, NULL);
        else if (conn[s] != CONN_TCP_ACTIVE && conn[s] != CONN_TCP_PASSIVE) resp(c, UNAPI_NO_CONN, 0, NULL);
        else resp(c, (uint8_t)net_tcp_send(s, d + 2, (uint16_t)(n - 2)), 0, NULL);
        break;
    case 11: {
        if (n < 8) { resp(c, UNAPI_INV_PARAM, 0, NULL); break; }
        if (!valid) { resp(c, UNAPI_NO_CONN, 0, NULL); break; }
        if (conn[s] != CONN_UDP) { resp(c, UNAPI_NO_NETWORK, 0, NULL); break; }    /* as the ESP replies */
        if (!net_link_up()) { resp(c, UNAPI_NO_CONN, 0, NULL); break; }
        net_udp_send(s, d + 1, (uint16_t)(d[5] | d[6] << 8), d + 7, (uint16_t)(n - 7));
        resp(c, UNAPI_OK, 0, NULL);
        break;
    }
    case 18: {
        if (n != 3) { resp(c, UNAPI_INV_PARAM, 0, NULL); break; }
        if (!valid) { resp(c, UNAPI_NO_CONN, 0, NULL); break; }
        uint16_t max = (uint16_t)(d[1] | d[2] << 8);
        if (max > MAX_RCV) max = MAX_RCV;
        net_tcp_info_t i;
        bool tcp = conn[s] == CONN_TCP_ACTIVE || conn[s] == CONN_TCP_PASSIVE;
        if (!tcp || !net_tcp_info(s, &i) || !i.has_client) { resp(c, UNAPI_NO_CONN, 0, NULL); break; }
        out[4] = out[5] = 0;                                /* no urgent data */
        uint16_t got = net_tcp_recv(s, out + 6, max);
        resp(c, UNAPI_OK, got ? (uint16_t)(got + 2) : 0, out + 4);
        break;
    }
    case 12: {
        if (n != 3) { resp(c, UNAPI_INV_PARAM, 0, NULL); break; }
        if (!valid) { resp(c, UNAPI_NO_CONN, 0, NULL); break; }
        if (conn[s] != CONN_UDP) { resp(c, UNAPI_NO_CONN, 0, NULL); break; }
        uint16_t max = (uint16_t)(d[1] | d[2] << 8), port = 0;
        if (max > MAX_RCV) max = MAX_RCV;
        uint8_t *r = out + 4;
        int got = net_udp_recv(s, r + 6, max, r, &port);
        if (!got) { resp(c, UNAPI_NO_DATA, 0, NULL); break; }
        r[4] = (uint8_t)port; r[5] = (uint8_t)(port >> 8);
        resp(c, UNAPI_OK, (uint16_t)(got + 6), r);
        break;
    }
    default:
        resp(c, UNAPI_NOT_IMP, 0, NULL);    /* HTTP 200-202 and anything unknown */
        break;
    }
}

/* ---- public ---------------------------------------------------------------- */

void esp_init(const esp_config_t *saved) {
    cfg = *saved;
    if (!cfg.ip_auto && cfg.dns_auto) { cfg.ip_auto = cfg.dns_auto = 1; esp_save_config(&cfg); }
    memset(conn, 0, sizeof conn); memset(lport, 0, sizeof lport); memset(transient, 0, sizeof transient);
    pstate = P_IDLE; last_kind = LAST_NONE; hold = false; radio_timer = false;
    srand(net_ms() ^ 0x55aa);
    wifi_on = cfg.auto_clock != 3;
    net_set_nodelay(!cfg.nagle);
    apply_ip();
    net_radio(wifi_on);
    if (wifi_on && !cfg.always_on) schedule_radio_off();
    text(BANNER);
    got_cmd = false; ready_left = 3; ready_at = net_ms() + 5000;
    restart_pending = false;
}

void esp_feed(uint8_t b) {
    uint32_t now = net_ms();
    if (pstate != P_IDLE && now - plast > 250) pstate = P_IDLE;    /* stale half command */
    plast = now;
    switch (pstate) {
    case P_IDLE:
        start_command(b);
        break;
    case P_SIZE:
        if (!pstep) { plen = (uint16_t)(b << 8); pstep = 1; break; }
        plen |= b; pstep = 0;
        if (plen > MAX_CMD_DATA - 1) { resp(pcmd, UNAPI_INV_PARAM, 0, NULL); pstate = P_IDLE; }
        else if (plen) { pgot = 0; pstate = P_DATA; }
        else { pstate = P_IDLE; process(); }
        break;
    default:
        pdata[pgot++] = b;
        if (pgot == plen) { pstate = P_IDLE; process(); }
        break;
    }
    if (!cfg.always_on) schedule_radio_off();
}

void esp_poll(void) {
    uint32_t now = net_ms();
    if (restart_pending && (int32_t)(now - restart_at) >= 0) {
        restart_pending = false;
        warm_boot(); hold = false; pstate = P_IDLE;
        text(BANNER);
        got_cmd = false; ready_left = 3; ready_at = now + 5000;
    }
    if (!got_cmd && ready_left && (int32_t)(now - ready_at) >= 0) {
        text("Ready\r\n"); --ready_left; ready_at = now + 5000;
    }
    if (radio_timer && (int32_t)(now - radio_off_at) >= 0) { radio_timer = false; disable_radio(); }
}

void esp_msx_reset(void) { pstate = P_IDLE; }
const esp_config_t *esp_config(void) { return &cfg; }
bool esp_busy(void) { return pstate != P_IDLE; }
