/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "modem.h"
#include "net.h"
#include "store.h"
#include "version.h"
#include <ctype.h>
#include <stdio.h>
#include <string.h>

#define SLOT 0
#define GUARD_MS 1000
enum { R_OK = 0, R_CONNECT = 1, R_RING = 2, R_NO_CARRIER = 3, R_ERROR = 4, R_NO_DIALTONE = 6,
       R_BUSY = 7, R_NO_ANSWER = 8, R_NONE = -1 };
static const char *const words[] = { "OK", "CONNECT", "RING", "NO CARRIER", "ERROR", "", "NO DIALTONE",
                                     "BUSY", "NO ANSWER" };

enum { IAC = 255, DONT = 254, DO = 253, WONT = 252, WILL = 251, SB = 250, SE = 240,
       OPT_ECHO = 1, OPT_SGA = 3 };
enum { TN_DATA, TN_IAC, TN_OPT, TN_SB, TN_SB_IAC, TN_CR };

static modem_cfg_t cfg;
static bool connected, online, in_modem, dtr_prev;
static char line[128], last[128];
static unsigned line_len;
static uint32_t last_in_ms, plus_ms;
static int plus;
static uint8_t tn_state, tn_cmd;
static uint8_t him_on[32], us_on[32], dont_sent[32], wont_sent[32];   /* option bitmaps, 256 options */
static char staged_ssid[33], staged_pass[65];

const modem_cfg_t *modem_cfg(void) { return &cfg; }
bool modem_online(void) { return connected; }
bool modem_dcd(void) { return cfg.dcd_mode ? connected : true; }
bool modem_command_mode(void) { return !online; }

/* ---- output to the C128 ------------------------------------------------------ */

/* ASCII case-insensitive prefix and whole-string tests (no strcasecmp in strict C11). */
static bool prefix(const char *s, const char *p) {
    for (; *p; ++s, ++p) if (toupper((unsigned char)*s) != *p) return false;
    return true;
}
static bool same(const char *s, const char *p) { return prefix(s, p) && !s[strlen(p)]; }

static void say(const char *s) { (void)modem_io_write((const uint8_t *)s, (uint32_t)strlen(s)); }

static void result(int code) {
    if (code == R_NONE || cfg.quiet) return;
    char buf[48];
    if (!cfg.verbose) snprintf(buf, sizeof buf, "%d\r", code);
    else if (code == R_CONNECT) snprintf(buf, sizeof buf, "\r\nCONNECT %lu\r\n", (unsigned long)modem_io_baud());
    else snprintf(buf, sizeof buf, "\r\n%s\r\n", words[code]);
    say(buf);
}

static void info(const char *s) { say("\r\n"); say(s); }

/* ---- connection ---------------------------------------------------------------- */

static void tn_reset(void) {
    tn_state = TN_DATA;
    memset(him_on, 0, sizeof him_on); memset(us_on, 0, sizeof us_on);
    memset(dont_sent, 0, sizeof dont_sent); memset(wont_sent, 0, sizeof wont_sent);
}

static void hang_up(void) {
    if (connected) net_tcp_close(SLOT, false);
    connected = online = false;
    plus = 0;
}

static bool parse_ip(const char *s, uint8_t ip[4]) {
    unsigned v[4], n = 0;
    for (int i = 0; i < 4; ++i) {
        if (!isdigit((unsigned char)*s)) return false;
        v[i] = 0;
        while (isdigit((unsigned char)*s)) { v[i] = v[i] * 10 + (unsigned)(*s++ - '0'); if (v[i] > 255) return false; }
        if (i < 3 && *s++ != '.') return false;
        ++n;
    }
    if (*s) return false;
    for (int i = 0; i < 4; ++i) ip[i] = (uint8_t)v[i];
    return n == 4;
}

static int dial(const char *p) {
    while (*p == ' ') ++p;
    if (toupper((unsigned char)*p) == 'T' || toupper((unsigned char)*p) == 'P') ++p;
    while (*p == ' ' || *p == '"') ++p;
    char host[96]; unsigned n = 0;
    while (*p && *p != ':' && *p != ' ' && *p != '"' && n + 1 < sizeof host) host[n++] = *p++;
    host[n] = 0;
    while (*p == '"') ++p;
    unsigned long port = 23;
    if (*p == ':' || *p == ' ') {
        ++p;
        while (*p == ' ') ++p;
        if (!isdigit((unsigned char)*p)) return R_ERROR;
        port = 0;
        while (isdigit((unsigned char)*p)) { port = port * 10 + (unsigned long)(*p++ - '0'); if (port > 65535) return R_ERROR; }
    }
    while (*p == ' ' || *p == '"') ++p;
    if (!host[0] || *p || !port) return R_ERROR;
    hang_up();
    if (!net_link_up()) return R_NO_DIALTONE;
    uint8_t ip[4];
    if (!parse_ip(host, ip) && net_dns(host, ip) != 0) return R_NO_ANSWER;
    uint16_t bound;
    if (!net_tcp_connect(SLOT, ip, (uint16_t)port, 0, &bound)) return R_BUSY;
    net_set_nodelay(true);
    connected = online = true;
    tn_reset();
    plus = 0; last_in_ms = net_ms();
    return R_CONNECT;
}

/* ---- AT commands ------------------------------------------------------------------ */

static unsigned number(const char **p) {
    unsigned v = 0;
    while (isdigit((unsigned char)**p)) v = v * 10 + (unsigned)(*(*p)++ - '0');
    return v;
}

static void show_wifi(void) {
    char buf[96];
    uint8_t ip[4];
    net_get_ip(1, ip);
    const char *ssid = net_ssid();
    snprintf(buf, sizeof buf, "WIFI %s \"%s\" IP %u.%u.%u.%u", net_link_up() ? "UP" : "DOWN",
             ssid && ssid[0] ? ssid : "", ip[0], ip[1], ip[2], ip[3]);
    info(buf);
}

static void show_settings(void) {
    char buf[96];
    snprintf(buf, sizeof buf, "E%u V%u Q%u NET%u &C%u &D%u", cfg.echo, cfg.verbose, cfg.quiet, cfg.telnet,
             cfg.dcd_mode, cfg.dtr_mode);
    info(buf);
    show_wifi();
}

static int scan(void) {
    net_ap_t ap[24];
    if (!net_scan_start()) return R_ERROR;
    uint32_t t0 = net_ms();
    int n;
    while ((n = net_scan_results(ap, 24)) == -1 && net_ms() - t0 < 15000) net_service();
    if (n < 0) return R_ERROR;
    for (int i = 0; i < n; ++i) {
        char buf[80];
        snprintf(buf, sizeof buf, "%4d %s %.32s", ap[i].rssi, ap[i].open ? "OPEN" : "WPA ", ap[i].ssid);
        info(buf);
    }
    return R_OK;
}

/* $ commands take the rest of the line, case kept. */
static int dollar(const char *p) {
    if (prefix(p, "SSID=")) { snprintf(staged_ssid, sizeof staged_ssid, "%s", p + 5); return R_OK; }
    if (prefix(p, "PASS=")) { snprintf(staged_pass, sizeof staged_pass, "%s", p + 5); return R_OK; }
    if (same(p, "SSID?") || same(p, "SSID")) { show_wifi(); return R_OK; }
    if (same(p, "SCAN")) return scan();
    if (same(p, "JOIN")) {
        const char *ssid = staged_ssid[0] ? staged_ssid : store_ssid();
        const char *pass = staged_ssid[0] ? staged_pass : store_password();
        if (!ssid[0] || (pass[0] && strlen(pass) < 8)) return R_ERROR;
        char ssid_copy[33], pass_copy[65];
        snprintf(ssid_copy, sizeof ssid_copy, "%s", ssid); snprintf(pass_copy, sizeof pass_copy, "%s", pass);
        int r = net_join(ssid_copy, pass_copy, 20000);
        memset(pass_copy, 0, sizeof pass_copy); memset(staged_pass, 0, sizeof staged_pass);
        if (r) return R_ERROR;
        show_wifi();
        return R_OK;
    }
    return R_ERROR;
}

static int execute(const char *s) {
    while (*s == ' ') ++s;
    if (toupper((unsigned char)s[0]) != 'A' || toupper((unsigned char)s[1]) != 'T') return R_NONE;
    const char *p = s + 2;
    int r = R_OK;
    while (*p) {
        char c = (char)toupper((unsigned char)*p++);
        switch (c) {
        case ' ': break;
        case 'D': return dial(p);
        case 'E': cfg.echo = number(&p) ? 1 : 0; break;
        case 'V': cfg.verbose = number(&p) ? 1 : 0; break;
        case 'Q': cfg.quiet = number(&p) ? 1 : 0; break;
        case 'H': (void)number(&p); hang_up(); break;
        case 'O': (void)number(&p);
            if (!connected) return R_NO_CARRIER;
            online = true; plus = 0; last_in_ms = net_ms();
            return R_CONNECT;
        case 'Z': (void)number(&p); hang_up(); modem_io_load(&cfg); break;
        case 'I': {
            unsigned n = number(&p);
            if (n == 0) info("PICOTRON/232/W C128 MODEM " C128_FW_VERSION);
            else if (n == 1) show_wifi();
            else if (n == 2) {
                info("ATDT HOST:PORT  ATH  ATO  +++  ATZ  AT&F  AT&W  AT&V");
                info("ATE ATV ATQ AT&C AT&D ATNET0/1  AT$SSID=  AT$PASS=  AT$JOIN  AT$SCAN");
            } else return R_ERROR;
            break;
        }
        case 'X': case 'M': case 'L': case 'B': (void)number(&p); break;
        case 'S':
            (void)number(&p);
            if (*p == '=') { ++p; (void)number(&p); }
            else if (*p == '?') { ++p; info("000"); }
            break;
        case '&': {
            char k = (char)toupper((unsigned char)*p++);
            unsigned n = number(&p);
            if (k == 'F') modem_cfg_defaults(&cfg);
            else if (k == 'W') { if (!modem_io_save(&cfg)) r = R_ERROR; }
            else if (k == 'C') { if (n > 1) return R_ERROR; cfg.dcd_mode = (uint8_t)n; }
            else if (k == 'D') { if (n > 3) return R_ERROR; cfg.dtr_mode = (uint8_t)(n >= 2 ? 2 : 0); }
            else if (k == 'V') show_settings();
            else if (k == 'K') ;
            else return R_ERROR;
            break;
        }
        case 'N':
            if (!prefix(p, "ET")) return R_ERROR;
            p += 2;
            if (*p == '?') { ++p; info(cfg.telnet ? "NET1" : "NET0"); }
            else cfg.telnet = number(&p) ? 1 : 0;
            break;
        case '$': return dollar(p);
        default: return R_ERROR;
        }
    }
    return r;
}

static void command_byte(uint8_t b) {
    if (b == '\n') return;
    if (b == '\r') {
        if (cfg.echo) say("\r");
        line[line_len] = 0;
        if (line_len >= 2) snprintf(last, sizeof last, "%s", line);
        line_len = 0;
        result(execute(line));
        return;
    }
    if (b == 8 || b == 127 || b == 20) {        /* 20: Commodore DEL in PETSCII terminals */
        if (line_len) { --line_len; if (cfg.echo) say("\b \b"); }
        return;
    }
    if (b < 32 || line_len + 1 >= sizeof line) return;
    if (cfg.echo) (void)modem_io_write(&b, 1);
    line[line_len++] = (char)b;
    if (line_len == 2 && toupper((unsigned char)line[0]) == 'A' && line[1] == '/') {
        line_len = 0;
        if (cfg.echo) say("\r");
        result(last[0] ? execute(last) : R_ERROR);
    }
}

/* ---- online data ---------------------------------------------------------------- */

static void tn_reply(uint8_t cmd, uint8_t opt) {
    uint8_t m[3] = { IAC, cmd, opt };
    (void)net_tcp_send(SLOT, m, 3);
}
static bool bit(const uint8_t *map, uint8_t o) { return map[o >> 3] & (1u << (o & 7)); }
static void set_bit(uint8_t *map, uint8_t o, bool v) { if (v) map[o >> 3] |= (uint8_t)(1u << (o & 7)); else map[o >> 3] &= (uint8_t)~(1u << (o & 7)); }

static void tn_option(uint8_t cmd, uint8_t o) {
    switch (cmd) {
    case WILL:      /* the server offers: accept its echo and suppress-go-ahead */
        if (o == OPT_ECHO || o == OPT_SGA) { if (!bit(him_on, o)) { set_bit(him_on, o, true); tn_reply(DO, o); } }
        else if (!bit(dont_sent, o)) { set_bit(dont_sent, o, true); tn_reply(DONT, o); }
        break;
    case WONT:
        if (bit(him_on, o)) { set_bit(him_on, o, false); tn_reply(DONT, o); }
        break;
    case DO:        /* the server asks us: only suppress-go-ahead */
        if (o == OPT_SGA) { if (!bit(us_on, o)) { set_bit(us_on, o, true); tn_reply(WILL, o); } }
        else if (!bit(wont_sent, o)) { set_bit(wont_sent, o, true); tn_reply(WONT, o); }
        break;
    case DONT:
        if (bit(us_on, o)) { set_bit(us_on, o, false); tn_reply(WONT, o); }
        break;
    default: break;
    }
}

/* Telnet filter, server -> C128. Returns the bytes kept. */
static uint32_t tn_filter(uint8_t *d, uint32_t n) {
    uint32_t o = 0;
    for (uint32_t i = 0; i < n; ++i) {
        uint8_t b = d[i];
        switch (tn_state) {
        case TN_CR:
            tn_state = TN_DATA;
            if (b == 0) break;              /* CR NUL is a bare CR */
            /* fall through */
        case TN_DATA:
            if (b == IAC) tn_state = TN_IAC;
            else { d[o++] = b; if (b == '\r') tn_state = TN_CR; }
            break;
        case TN_IAC:
            if (b == IAC) { d[o++] = IAC; tn_state = TN_DATA; }
            else if (b >= WILL && b <= DONT) { tn_cmd = b; tn_state = TN_OPT; }
            else if (b == SB) tn_state = TN_SB;
            else tn_state = TN_DATA;        /* NOP, GA, AYT ...: nothing to show */
            break;
        case TN_OPT: tn_option(tn_cmd, b); tn_state = TN_DATA; break;
        case TN_SB: if (b == IAC) tn_state = TN_SB_IAC; break;
        case TN_SB_IAC: tn_state = b == SE ? TN_DATA : TN_SB; break;
        }
    }
    return o;
}

static void online_input(void) {
    net_tcp_info_t ti;
    if (!net_tcp_info(SLOT, &ti) || ti.tx_free < 2) return;
    uint8_t buf[512];
    uint32_t n = 0, now = net_ms();
    while (n + 2 <= sizeof buf && n + 2 <= ti.tx_free) {
        int c = modem_io_getc();
        if (c < 0) break;
        if (c == '+' && plus < 3 && (plus ? now - plus_ms < GUARD_MS : now - last_in_ms >= GUARD_MS)) { ++plus; plus_ms = now; }
        else plus = 0;
        last_in_ms = now;
        buf[n++] = (uint8_t)c;
        if (c == IAC && cfg.telnet) buf[n++] = IAC;
    }
    if (n) (void)net_tcp_send(SLOT, buf, (uint16_t)n);
}

static void online_output(void) {
    uint32_t space = modem_io_space();
    if (space < 16) return;
    uint8_t buf[512];
    uint16_t want = (uint16_t)(space < sizeof buf ? space : sizeof buf);
    uint16_t n = net_tcp_recv(SLOT, buf, want);
    if (!n) return;
    uint32_t keep = cfg.telnet ? tn_filter(buf, n) : n;
    if (keep) (void)modem_io_write(buf, keep);
}

/* ---- top level ---------------------------------------------------------------------- */

void modem_init(const modem_cfg_t *c) {
    cfg = *c;
    connected = online = false;
    line_len = 0; last[0] = 0; plus = 0;
    dtr_prev = false;
    tn_reset();
}

void modem_reset(void) {
    hang_up();
    while (modem_io_getc() >= 0) {}         /* whatever the C128 sent before its reset */
    modem_io_load(&cfg);
    line_len = 0; plus = 0;
    memset(staged_pass, 0, sizeof staged_pass); staged_ssid[0] = 0;
}

void modem_poll(void) {
    if (in_modem) return;               /* dialling and Wi-Fi joins call net_service() */
    in_modem = true;
    bool dtr = modem_io_dtr();
    if (dtr_prev && !dtr && cfg.dtr_mode == 2 && connected && modem_io_active()) {
        hang_up();
        result(R_NO_CARRIER);
    }
    dtr_prev = dtr;
    if (connected) {
        net_tcp_info_t ti;
        bool alive = net_tcp_info(SLOT, &ti) && ti.has_client;
        if (alive && online && modem_io_active()) { online_output(); (void)net_tcp_info(SLOT, &ti); }
        if (!alive || (ti.state != 4 && ti.rx_avail == 0)) {     /* 4 = ESTABLISHED */
            hang_up();
            if (modem_io_active()) result(R_NO_CARRIER);
        }
    }
    if (modem_io_active()) {
        if (online) {
            online_input();
            if (plus == 3 && net_ms() - plus_ms >= GUARD_MS) { plus = 0; online = false; result(R_OK); }
        } else {
            for (int budget = 128; budget; --budget) {
                int c = modem_io_getc();
                if (c < 0) break;
                command_byte((uint8_t)c);
                if (online) break;      /* dialled: the rest is data */
            }
        }
    }
    in_modem = false;
}
