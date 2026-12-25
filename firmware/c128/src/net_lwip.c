/* SPDX-License-Identifier: GPL-3.0-or-later
   net.h on the Pico W / Pico 2 W: CYW43 Wi-Fi and lwIP (NO_SYS, polled from
   core 0 only). Core 1 never touches the network stack. */
#include "net.h"
#include "store.h"
#include "pico/cyw43_arch.h"
#include "pico/stdlib.h"
#include "lwip/apps/sntp.h"
#include "lwip/dhcp.h"
#include "lwip/dns.h"
#include "lwip/pbuf.h"
#include "lwip/tcp.h"
#include "lwip/udp.h"
#include <string.h>

#define UDP_QUEUE 8
#define JOIN_RETRY_MS 15000u
#define SCAN_MAX 40

typedef struct {
    struct udp_pcb *pcb;
    struct pbuf *q[UDP_QUEUE];
    ip_addr_t from[UDP_QUEUE];
    uint16_t port[UDP_QUEUE];
    uint8_t head, count;
} udp_slot_t;

typedef struct {
    struct tcp_pcb *pcb, *listen;
    struct pbuf *rx;
    bool attached;              /* a connection exists (or existed and was not yet closed by its user) */
    bool connecting, connect_failed;
    uint8_t rip[4];
    uint16_t rport, lport;
} tcp_slot_t;

static udp_slot_t udps[NET_SLOTS];
static tcp_slot_t tcps[NET_SLOTS];
static bool nodelay = true;
static bool radio_want, pm_set;
static char cur_ssid[33];
static int last_fail;               /* last CYW43 join failure, kept for 'g' */
static uint32_t retry_at;
static bool ip_auto = true, dns_auto = true;
static ip4_addr_t st_ip, st_mask, st_gw, st_dns1, st_dns2;
static bool sntp_running, time_valid;
static uint32_t time_base, time_ms;

static net_ap_t scan_aps[SCAN_MAX];
static int scan_count;
static bool scan_running, scan_ok, scan_done;

static struct netif *sta(void) { return &cyw43_state.netif[CYW43_ITF_STA]; }
uint32_t net_ms(void) { return to_ms_since_boot(get_absolute_time()); }

void net_sntp_set(unsigned long sec) { time_base = (uint32_t)sec; time_ms = net_ms(); time_valid = true; }

/* ---- Wi-Fi ---------------------------------------------------------------- */

static void apply_static(void) {
    struct netif *n = sta();
    if (!ip_auto) {
        dhcp_stop(n);
        netif_set_addr(n, &st_ip, &st_mask, &st_gw);
    } else if (!netif_dhcp_data(n) || !dhcp_supplied_address(n)) {
        dhcp_start(n);
    }
    if (!dns_auto) {
        ip_addr_t a;
        ip_addr_copy_from_ip4(a, st_dns1); dns_setserver(0, &a);
        ip_addr_copy_from_ip4(a, st_dns2); dns_setserver(1, &a);
    }
}

static void start_join(void) {
    const char *ssid = store_ssid(), *pw = store_password();
    retry_at = net_ms() + JOIN_RETRY_MS;
    if (!ssid[0]) return;
    strncpy(cur_ssid, ssid, 32); cur_ssid[32] = 0;
    if (!ip_auto) apply_static();
    else dhcp_start(sta());
    pm_set = false;
    cyw43_arch_wifi_connect_async(ssid, pw[0] ? pw : NULL, pw[0] ? CYW43_AUTH_WPA2_MIXED_PSK : CYW43_AUTH_OPEN);
}

static void stop_sntp(void) { if (sntp_running) { sntp_stop(); sntp_running = false; } }

static void close_all(void) {
    for (int s = 0; s < NET_SLOTS; ++s) { net_tcp_close(s, true); net_udp_close(s); }
}

bool net_link_up(void) {
    return radio_want && cyw43_tcpip_link_status(&cyw43_state, CYW43_ITF_STA) == CYW43_LINK_UP;
}

int net_station_status(void) {
    if (!radio_want) return 0;
    int l = cyw43_tcpip_link_status(&cyw43_state, CYW43_ITF_STA);
    switch (l) {
    case CYW43_LINK_UP: return 5;
    case CYW43_LINK_JOIN: case CYW43_LINK_NOIP: return 1;
    case CYW43_LINK_BADAUTH: return 2;
    case CYW43_LINK_NONET: return 3;
    case CYW43_LINK_FAIL: return 4;
    default:
        if (last_fail == CYW43_LINK_BADAUTH) return 2;
        if (last_fail == CYW43_LINK_NONET) return 3;
        if (last_fail == CYW43_LINK_FAIL) return 4;
        return store_ssid()[0] ? 1 : 0;
    }
}

bool net_wait_link(uint32_t ms) {
    uint32_t t0 = net_ms();
    while (!net_link_up()) {
        if (!radio_want || !store_ssid()[0] || net_ms() - t0 >= ms) return false;
        net_service();
    }
    return true;
}

void net_radio(bool on) {
    if (on == radio_want) return;
    radio_want = on;
    if (on) start_join();
    else {
        close_all(); stop_sntp();
        cyw43_wifi_leave(&cyw43_state, CYW43_ITF_STA);
    }
}

int net_join(const char *ssid, const char *password, uint32_t ms) {
    close_all(); stop_sntp();
    cyw43_wifi_leave(&cyw43_state, CYW43_ITF_STA);
    store_set_wifi(ssid, password);
    radio_want = true; last_fail = 0;
    start_join();
    uint32_t t0 = net_ms();
    for (;;) {
        int l = cyw43_tcpip_link_status(&cyw43_state, CYW43_ITF_STA);
        if (l == CYW43_LINK_UP) return 0;
        if (l < 0 || net_ms() - t0 >= ms) { if (l < 0) last_fail = l; return 2; }
        net_service();
    }
}

void net_forget(void) {
    store_set_wifi("", "");
    cyw43_wifi_leave(&cyw43_state, CYW43_ITF_STA);
    cur_ssid[0] = 0; last_fail = 0;
}

const char *net_ssid(void) { return net_link_up() ? cur_ssid : store_ssid(); }

static int scan_cb(void *arg, const cyw43_ev_scan_result_t *r) {
    (void)arg;
    if (!r || !r->ssid_len) return 0;
    char name[33];
    unsigned n = r->ssid_len > 32 ? 32 : r->ssid_len;
    memcpy(name, r->ssid, n); name[n] = 0;
    for (int i = 0; i < scan_count; ++i)
        if (!strcmp(scan_aps[i].ssid, name)) {
            if (r->rssi > scan_aps[i].rssi) scan_aps[i].rssi = r->rssi;
            return 0;
        }
    if (scan_count == SCAN_MAX) return 0;
    net_ap_t *a = &scan_aps[scan_count++];
    memcpy(a->ssid, name, n + 1);
    a->open = r->auth_mode == 0;
    a->rssi = r->rssi;
    return 0;
}

bool net_scan_start(void) {
    if (scan_running) return true;
    cyw43_wifi_scan_options_t opt = { 0 };
    scan_count = 0; scan_done = false;
    scan_ok = cyw43_wifi_scan(&cyw43_state, &opt, NULL, scan_cb) == 0;
    scan_running = scan_ok;
    if (!scan_ok) scan_done = true;
    return scan_ok;
}

int net_scan_results(net_ap_t *out, int max) {
    if (scan_running) return -1;
    if (!scan_done || !scan_ok) return -2;
    int n = scan_count < max ? scan_count : max;
    /* strongest first */
    for (int i = 0; i < scan_count; ++i)
        for (int j = i + 1; j < scan_count; ++j)
            if (scan_aps[j].rssi > scan_aps[i].rssi) { net_ap_t t = scan_aps[i]; scan_aps[i] = scan_aps[j]; scan_aps[j] = t; }
    memcpy(out, scan_aps, (size_t)n * sizeof *out);
    return n;
}

/* ---- addresses, DNS, time ----------------------------------------------------- */

void net_get_ip(int which, uint8_t ip[4]) {
    const ip4_addr_t *a = NULL;
    struct netif *n = sta();
    switch (which) {
    case 1: a = netif_ip4_addr(n); break;
    case 3: a = netif_ip4_netmask(n); break;
    case 4: a = netif_ip4_gw(n); break;
    case 5: a = ip_2_ip4(dns_getserver(0)); break;
    case 6: a = ip_2_ip4(dns_getserver(1)); break;
    default: break;
    }
    uint32_t v = a ? ip4_addr_get_u32(a) : 0;
    memcpy(ip, &v, 4);      /* network order in memory */
}

static void ip4_from(ip4_addr_t *a, const uint8_t b[4]) { IP4_ADDR(a, b[0], b[1], b[2], b[3]); }

void net_set_static(bool ipa, bool dnsa, const uint8_t ip[4], const uint8_t mask[4],
                    const uint8_t gw[4], const uint8_t d1[4], const uint8_t d2[4]) {
    bool was_auto = ip_auto;
    ip_auto = ipa; dns_auto = dnsa;
    ip4_from(&st_ip, ip); ip4_from(&st_mask, mask); ip4_from(&st_gw, gw);
    ip4_from(&st_dns1, d1); ip4_from(&st_dns2, d2);
    if (!ip_auto || !dns_auto || was_auto != ip_auto) apply_static();
}

typedef struct { volatile bool done; volatile bool ok; ip_addr_t addr; } dns_wait_t;
static void dns_cb(const char *name, const ip_addr_t *addr, void *arg) {
    (void)name;
    dns_wait_t *w = arg;
    if (addr) { w->addr = *addr; w->ok = true; }
    w->done = true;
}

int net_dns(const char *name, uint8_t ip[4]) {
    dns_wait_t w = { 0 };
    if (!net_link_up()) return UNAPI_NO_NETWORK;
    err_t e = dns_gethostbyname(name, &w.addr, dns_cb, &w);
    if (e == ERR_OK) w.ok = w.done = true;
    else if (e != ERR_INPROGRESS) return UNAPI_DNS;
    uint32_t t0 = net_ms();
    while (!w.done) {
        if (net_ms() - t0 > 12000) return UNAPI_DNS;     /* lwIP times out itself before this */
        net_service();
    }
    if (!w.ok) return UNAPI_DNS;
    uint32_t v = ip4_addr_get_u32(ip_2_ip4(&w.addr));
    memcpy(ip, &v, 4);
    return 0;
}

bool net_time(uint32_t *unix_seconds, uint32_t wait_ms) {
    if (!time_valid && net_link_up() && !sntp_running) {
        sntp_setoperatingmode(SNTP_OPMODE_POLL);
        sntp_setservername(0, "pool.ntp.org");
        sntp_init(); sntp_running = true;
    }
    uint32_t t0 = net_ms();
    while (!time_valid && net_ms() - t0 < wait_ms) net_service();
    if (!time_valid) return false;
    *unix_seconds = time_base + (net_ms() - time_ms) / 1000u;
    return true;
}

void net_set_nodelay(bool on) {
    nodelay = on;
    for (int s = 0; s < NET_SLOTS; ++s)
        if (tcps[s].pcb) { if (on) tcp_nagle_disable(tcps[s].pcb); else tcp_nagle_enable(tcps[s].pcb); }
}

/* ---- UDP ---------------------------------------------------------------------- */

static void udp_rx(void *arg, struct udp_pcb *pcb, struct pbuf *p, const ip_addr_t *addr, u16_t port) {
    (void)pcb;
    udp_slot_t *u = arg;
    if (u->count == UDP_QUEUE) { pbuf_free(p); return; }
    unsigned i = (u->head + u->count) % UDP_QUEUE;
    u->q[i] = p; u->from[i] = *addr; u->port[i] = port; u->count++;
}

int net_udp_open(int s, uint16_t port) {
    udp_slot_t *u = &udps[s];
    net_udp_close(s);
    u->pcb = udp_new_ip_type(IPADDR_TYPE_V4);
    if (!u->pcb) return UNAPI_NO_FREE_CONN;
    if (udp_bind(u->pcb, IP_ANY_TYPE, port) != ERR_OK) { udp_remove(u->pcb); u->pcb = NULL; return UNAPI_CONN_EXISTS; }
    udp_recv(u->pcb, udp_rx, u);
    return 0;
}

void net_udp_close(int s) {
    udp_slot_t *u = &udps[s];
    if (u->pcb) { udp_remove(u->pcb); u->pcb = NULL; }
    while (u->count) { pbuf_free(u->q[u->head]); u->head = (uint8_t)((u->head + 1) % UDP_QUEUE); u->count--; }
    u->head = 0;
}

bool net_udp_send(int s, const uint8_t ip[4], uint16_t port, const uint8_t *d, uint16_t n) {
    udp_slot_t *u = &udps[s];
    if (!u->pcb) return false;
    struct pbuf *p = pbuf_alloc(PBUF_TRANSPORT, n, PBUF_RAM);
    if (!p) return false;
    memcpy(p->payload, d, n);
    ip_addr_t a;
    IP_ADDR4(&a, ip[0], ip[1], ip[2], ip[3]);
    err_t e = udp_sendto(u->pcb, p, &a, port);
    pbuf_free(p);
    return e == ERR_OK;
}

bool net_udp_peek(int s, uint16_t *len, uint8_t ip[4], uint16_t *port) {
    udp_slot_t *u = &udps[s];
    if (!u->count) return false;
    *len = u->q[u->head]->tot_len;
    uint32_t v = ip4_addr_get_u32(ip_2_ip4(&u->from[u->head]));
    memcpy(ip, &v, 4);
    *port = u->port[u->head];
    return true;
}

int net_udp_recv(int s, uint8_t *d, uint16_t max, uint8_t ip[4], uint16_t *port) {
    udp_slot_t *u = &udps[s];
    uint16_t len;
    if (!net_udp_peek(s, &len, ip, port)) return 0;
    struct pbuf *p = u->q[u->head];
    uint16_t n = pbuf_copy_partial(p, d, len < max ? len : max, 0);
    pbuf_free(p);                       /* the rest of a long datagram is dropped, as on the ESP */
    u->head = (uint8_t)((u->head + 1) % UDP_QUEUE); u->count--;
    return n;
}

/* ---- TCP ---------------------------------------------------------------------- */

static void tcp_detach(tcp_slot_t *t) {
    if (!t->pcb) return;
    tcp_arg(t->pcb, NULL); tcp_recv(t->pcb, NULL); tcp_err(t->pcb, NULL); tcp_sent(t->pcb, NULL);
    t->pcb = NULL;
}

static err_t tcp_on_recv(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err) {
    (void)pcb; (void)err;
    tcp_slot_t *t = arg;
    if (!p) return ERR_OK;              /* remote closed: lwIP is now in CLOSE-WAIT */
    if (t->rx) pbuf_cat(t->rx, p); else t->rx = p;
    return ERR_OK;                      /* the window reopens as the reader drains it (tcp_recved) */
}

static void tcp_on_error(void *arg, err_t err) {
    (void)err;
    tcp_slot_t *t = arg;
    if (!t) return;
    t->pcb = NULL;                      /* lwIP has freed it */
    if (t->connecting) { t->connecting = false; t->connect_failed = true; }
}

static void tcp_attach(tcp_slot_t *t, struct tcp_pcb *pcb) {
    t->pcb = pcb; t->attached = true;
    tcp_arg(pcb, t); tcp_recv(pcb, tcp_on_recv); tcp_err(pcb, tcp_on_error);
    if (nodelay) tcp_nagle_disable(pcb);
    uint32_t v = ip4_addr_get_u32(ip_2_ip4(&pcb->remote_ip));
    memcpy(t->rip, &v, 4);
    t->rport = pcb->remote_port; t->lport = pcb->local_port;
}

static err_t tcp_on_connect(void *arg, struct tcp_pcb *pcb, err_t err) {
    tcp_slot_t *t = arg;
    t->connecting = false;
    if (err != ERR_OK) { t->connect_failed = true; return err; }
    tcp_attach(t, pcb);
    return ERR_OK;
}

static err_t tcp_on_accept(void *arg, struct tcp_pcb *pcb, err_t err) {
    tcp_slot_t *t = arg;
    if (err != ERR_OK || !pcb) return ERR_VAL;
    if (!t || t->attached) { tcp_abort(pcb); return ERR_ABRT; }   /* one client per slot */
    tcp_attach(t, pcb);
    return ERR_OK;
}

bool net_tcp_connect(int s, const uint8_t ip[4], uint16_t rport, uint16_t lport, uint16_t *bound) {
    tcp_slot_t *t = &tcps[s];
    net_tcp_close(s, true);
    struct tcp_pcb *pcb = tcp_new_ip_type(IPADDR_TYPE_V4);
    if (!pcb) return false;
    if (lport && tcp_bind(pcb, IP_ANY_TYPE, lport) != ERR_OK) { tcp_abort(pcb); return false; }
    ip_addr_t a;
    IP_ADDR4(&a, ip[0], ip[1], ip[2], ip[3]);
    t->connecting = true; t->connect_failed = false;
    tcp_arg(pcb, t); tcp_err(pcb, tcp_on_error);
    t->pcb = pcb;
    if (tcp_connect(pcb, &a, rport, tcp_on_connect) != ERR_OK) { t->connecting = false; tcp_detach(t); tcp_abort(pcb); return false; }
    uint32_t t0 = net_ms();
    while (t->connecting && !t->connect_failed) {
        if (net_ms() - t0 > 10000) { struct tcp_pcb *q = t->pcb; t->connecting = false; tcp_detach(t); if (q) tcp_abort(q); return false; }
        net_service();
    }
    if (t->connect_failed || !t->pcb) { tcp_detach(t); t->attached = false; return false; }
    *bound = t->lport;
    return true;
}

bool net_tcp_listen(int s, uint16_t lport) {
    tcp_slot_t *t = &tcps[s];
    net_tcp_close(s, true);
    struct tcp_pcb *pcb = tcp_new_ip_type(IPADDR_TYPE_V4);
    if (!pcb) return false;
    if (tcp_bind(pcb, IP_ANY_TYPE, lport) != ERR_OK) { tcp_abort(pcb); return false; }
    struct tcp_pcb *l = tcp_listen_with_backlog(pcb, 1);
    if (!l) { tcp_abort(pcb); return false; }
    t->listen = l; t->lport = lport;
    tcp_arg(l, t); tcp_accept(l, tcp_on_accept);
    return true;
}

void net_tcp_close(int s, bool abort) {
    tcp_slot_t *t = &tcps[s];
    if (t->pcb) {
        struct tcp_pcb *p = t->pcb;
        tcp_detach(t);
        if (abort || tcp_close(p) != ERR_OK) tcp_abort(p);
    }
    if (t->listen) { tcp_arg(t->listen, NULL); tcp_close(t->listen); t->listen = NULL; }
    if (t->rx) { pbuf_free(t->rx); t->rx = NULL; }
    t->attached = t->connecting = t->connect_failed = false;
    t->rport = t->lport = 0;
}

bool net_tcp_info(int s, net_tcp_info_t *i) {
    tcp_slot_t *t = &tcps[s];
    memset(i, 0, sizeof *i);
    i->listening = t->listen && !t->attached;
    i->has_client = t->attached;
    if (!t->attached) return t->listen != NULL;
    i->state = t->pcb ? (uint8_t)t->pcb->state : 0;
    i->rx_avail = t->rx ? t->rx->tot_len : 0;
    i->tx_free = (t->pcb && (t->pcb->state == ESTABLISHED || t->pcb->state == CLOSE_WAIT)) ? tcp_sndbuf(t->pcb) : 0;
    memcpy(i->rip, t->rip, 4);
    i->rport = t->rport; i->lport = t->lport;
    return true;
}

int net_tcp_send(int s, const uint8_t *d, uint16_t n) {
    tcp_slot_t *t = &tcps[s];
    if (!t->attached) return UNAPI_NO_CONN;
    if (!t->pcb || t->pcb->state != ESTABLISHED) return UNAPI_CONN_STATE;
    uint16_t sent = 0;
    uint32_t t0 = net_ms();
    while (sent < n) {
        if (!t->pcb || t->pcb->state != ESTABLISHED) break;
        uint16_t room = tcp_sndbuf(t->pcb), chunk = (uint16_t)(n - sent);
        if (chunk > room) chunk = room;
        if (chunk && tcp_sndqueuelen(t->pcb) < TCP_SND_QUEUELEN &&
            tcp_write(t->pcb, d + sent, chunk, TCP_WRITE_FLAG_COPY) == ERR_OK) {
            sent = (uint16_t)(sent + chunk);
            tcp_output(t->pcb);
            continue;
        }
        if (net_ms() - t0 > 5000) break;    /* WiFiClient's default write timeout */
        net_service();
    }
    return sent == n ? UNAPI_OK : UNAPI_BUFFER;
}

uint16_t net_tcp_recv(int s, uint8_t *d, uint16_t max) {
    tcp_slot_t *t = &tcps[s];
    if (!t->rx) return 0;
    uint16_t n = pbuf_copy_partial(t->rx, d, max, 0);
    t->rx = pbuf_free_header(t->rx, n);
    if (t->pcb) tcp_recved(t->pcb, n);
    return n;
}

/* ---- polling ------------------------------------------------------------------- */

void net_poll(void) {
    cyw43_arch_poll();
    if (scan_running && !cyw43_wifi_scan_active(&cyw43_state)) { scan_running = false; scan_done = true; }
    if (!radio_want) return;
    int l = cyw43_tcpip_link_status(&cyw43_state, CYW43_ITF_STA);
    if (l == CYW43_LINK_UP) {
        last_fail = 0;
        if (!pm_set) { pm_set = true; cyw43_wifi_pm(&cyw43_state, CYW43_PERFORMANCE_PM); }
        if (!dns_auto) {
            ip_addr_t a; ip_addr_copy_from_ip4(a, st_dns1);
            if (!ip_addr_cmp(dns_getserver(0), &a)) apply_static();     /* DHCP replaced them */
        }
        return;
    }
    if (l < 0) last_fail = l;
    /* Not up: keep retrying the saved network, as the ESP8266 SDK does. */
    if ((l <= CYW43_LINK_DOWN) && store_ssid()[0] && !scan_running && (int32_t)(net_ms() - retry_at) >= 0) {
        stop_sntp();
        cyw43_wifi_leave(&cyw43_state, CYW43_ITF_STA);
        start_join();
    }
}

void net_init(void) {
    cyw43_arch_enable_sta_mode();
    cyw43_wifi_pm(&cyw43_state, CYW43_PERFORMANCE_PM);
    retry_at = net_ms();
}
