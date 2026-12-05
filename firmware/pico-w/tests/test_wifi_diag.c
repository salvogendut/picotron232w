#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/cyw43_arch.h"
#include "wifi_diag.h"

cyw43_t cyw43_state;
static uint32_t now;
static unsigned mode, deinit_calls;
static unsigned init_calls, join_calls;
static int link_status;
static bool active;
static int (*callback)(void *, const cyw43_ev_scan_result_t *);
uint32_t time_us_32(void) { return now; }
void sleep_ms(uint32_t ms) { now += ms*1000; }
int cyw43_arch_init(void) { ++init_calls; return mode == 1 || mode == 11 ? -3 : 0; }
void cyw43_arch_enable_sta_mode(void) { cyw43_state.itf_state = mode == 4 ? 0 : 1; }
void cyw43_arch_deinit(void) { ++deinit_calls; cyw43_state.itf_state = 0; active = false; }
int cyw43_wifi_scan(cyw43_t *state, cyw43_wifi_scan_options_t *options, void *env,
                   int (*cb)(void *, const cyw43_ev_scan_result_t *)) {
    (void)env; assert(state == &cyw43_state && options->scan_type == 1);
    callback = cb; active = true;
    return mode == 2 ? -4 : 0;
}
bool cyw43_wifi_scan_active(cyw43_t *state) { (void)state; return active; }
void cyw43_arch_poll(void) {
    if (mode >= 5) return;
    if (mode == 3) return; /* exercise 12-second timeout */
    cyw43_ev_scan_result_t ap = {.rssi = -42, .channel = 6, .ssid_len = 6};
    memcpy(ap.ssid, "A\033[31m", 6); callback(NULL, &ap);
    /* Update the same BSSID rather than allocate a duplicate. */
    ap.rssi = -41; callback(NULL, &ap);
    for (unsigned i = 1; i < 65; ++i) {
        ap.bssid[5] = i; ap.rssi = -50 - (int)i;
        ap.ssid_len = 255; memset(ap.ssid, 255, sizeof ap.ssid);
        callback(NULL, &ap);
    }
    active = false;
}
int cyw43_tcpip_link_status(cyw43_t *state, int interface) {
    assert(state == &cyw43_state && interface == CYW43_ITF_STA);
    return link_status;
}
int cyw43_arch_wifi_connect_async(const char *ssid, const char *password, uint32_t auth) {
    ++join_calls;
    assert(!strcmp(ssid, "Test \"AP\""));
    if (auth == CYW43_AUTH_OPEN) assert(password == NULL);
    else { assert(auth == CYW43_AUTH_WPA2_AES_PSK); assert(!strcmp(password, "secret\\pass")); }
    cyw43_state.netif[0].ip = (ip4_addr_t){{192,0,2,42}};
    cyw43_state.netif[0].mask = (ip4_addr_t){{255,255,255,0}};
    cyw43_state.netif[0].gw = (ip4_addr_t){{192,0,2,1}};
    return mode == 8 ? -4 : 0;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    mode = (unsigned)strtoul(argv[1], NULL, 10);
    now = UINT32_MAX - 100000; /* timeout case also crosses timer wrap */
    if (mode == 12) {
        wifi_diag_quiet(true);
        assert(!wifi_diag_join("Test \"AP\"", "secret\\pass"));
        assert(!strcmp(wifi_diag_ssid(),"Test \"AP\""));
        link_status=CYW43_LINK_UP;wifi_diag_poll();
        assert(!strcmp(wifi_diag_ssid(),"Test \"AP\""));
        link_status=-1;wifi_diag_poll();
        assert(!wifi_diag_radio());
        assert(!wifi_diag_ssid()[0]);
        assert(!wifi_diag_join("Test \"AP\"", "secret\\pass"));
        link_status=0;now+=30000001;wifi_diag_poll();
        assert(!wifi_diag_radio());
        wifi_diag_quiet(false);puts("quiet poll PASS");return 0;
    }
    if (mode >= 5) {
        /* Invalid or truncated input must not initialize the radio or expose a secret. */
        const char *bad[] = {"wifi join", "wifi join a b", "wifi join \"AP\" \"short\"",
            "wifi join \"\" \"secretpass\"", "wifi join \"AP\" \"secretpass\" trailing",
            "wifi join \"AP\"\"secretpass\"", "wifi join \"AP\" \"unterminated",
            "wifi join-open \"123456789012345678901234567890123\"",
            "wifi join-open \"bad\\q\"", "wifi join-open \"bad\\", "wifi join \"AP\" \"secretpass\"\033"};
        for (unsigned i = 0; i < sizeof bad / sizeof *bad; ++i) wifi_diag_command(bad[i], false, true);
        const char *join = "wifi join \"Test \\\"AP\\\"\" \"secret\\\\pass\"";
        wifi_diag_command(join, false, false);
        assert(!init_calls && !wifi_diag_busy);
        wifi_diag_command(join, false, true); /* bus armed: joining is allowed */
        if (mode == 8 || mode == 11) {
            assert(!wifi_diag_busy && deinit_calls == (mode == 8 ? 1u : 0u));
        } else {
            assert(wifi_diag_busy && init_calls == 1 && join_calls == 1);
            wifi_diag_command(join, false, true); /* does not replace active connection */
            wifi_diag_command("wifi scan", true, true); /* active radio cannot scan */
            assert(init_calls == 1 && join_calls == 1);
            link_status = mode == 7 ? -3 : mode == 6 ? 2 : CYW43_LINK_UP;
            if (mode == 6) now += 30000001; /* DHCP deadline across uint32 wrap */
            wifi_diag_poll();
            if (mode == 5 || mode == 9 || mode == 10) {
                assert(wifi_diag_busy);
                wifi_diag_status();
                if (mode == 9) { link_status = -1; wifi_diag_poll(); assert(!wifi_diag_busy); }
                if (mode == 10) {
                    link_status = 0; wifi_diag_poll();
                    now += 30000001; wifi_diag_poll(); assert(!wifi_diag_busy);
                }
            } else assert(!wifi_diag_busy);
            wifi_diag_command("wifi off", false, false);
            assert(!wifi_diag_busy && deinit_calls == 1);
            /* Explicit open-network join, cancellation, then repeat with WPA2. */
            wifi_diag_command("wifi join-open \"Test \\\"AP\\\"\"", false, true);
            assert(wifi_diag_busy && join_calls == 2);
            wifi_diag_command("wifi off", false, true);
            wifi_diag_command(join, false, true);
            assert(wifi_diag_busy && join_calls == 3);
            wifi_diag_command("wifi off", false, true);
            assert(!wifi_diag_busy && deinit_calls == 3);
        }
        char secret[] = "secret"; wifi_diag_erase(secret, sizeof secret);
        for (unsigned i = 0; i < sizeof secret; ++i) assert(!secret[i]);
        wifi_diag_status(); puts("join test PASS"); return 0;
    }
    wifi_diag_status();
    wifi_diag_scan();
    assert(!wifi_diag_busy && !active);
    assert(deinit_calls == (mode == 1 ? 0u : 1u));
    wifi_diag_status();
    return 0;
}
