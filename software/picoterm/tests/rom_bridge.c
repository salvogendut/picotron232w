/* 1984 test backend for PICOTERM.
 *
 * The board side is the production register and PerryNet framing code
 * (firmware/pico-w/src/protocol.c and perrynet.c). Around it:
 *   - a scripted network (pn_net_command) and serial peer, both serving the
 *     bytes appended to $PT_FEED and logging what the CPC sends to $PT_SENT;
 *   - a screen decoder that follows the CRTC start address and matches each
 *     cell against PICOTERM's own glyph planes in CPC RAM, written to
 *     $PT_SCREEN whenever the screen changes;
 *   - keyboard-matrix injection for keys the PTY paste cannot type, driven
 *     by lines appended to $PT_CMDS ("key SHIFT+UP", "close", ...).
 * No PIO timing, RF or live TCP/IP is simulated.
 */
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cpc.h"
#include "protocol.h"
#include "perrynet.h"

static protocol board;
static network_bridge bridge;
static uint32_t epoch, ms;
static const char *scenario = "connected";
static const char *feed_path, *sent_path, *screen_path, *cmd_path;
static bool linked, opened, close_pending, closed_sent, joining, join_failed;
static uint32_t join_at;
/* Core 0 busy in the radio driver: the real firmware answers nothing until
   it returns (cyw43 start-up, or its own retry of the saved network). */
static bool stalled, stall_done;
static uint32_t stall_until;
static uint8_t stall_seq, stall_ch, stall_out[28];
static unsigned recvs, opens;
static uint32_t baud_started, first_data_ms, last_data_ms;
static unsigned long bytes_served, uart_overruns;
static bool uart_ready;

/* Server output: bytes appended to the feed file plus peer echo. */
static uint8_t srv[1 << 20];
static size_t srv_head, srv_tail;
static long feed_offset;

static void srv_put(const uint8_t *p, size_t n) {
    for (size_t i = 0; i < n && srv_head - srv_tail < sizeof srv; ++i)
        srv[srv_head++ & (sizeof srv - 1)] = p[i];
}
static void feed_poll(void) {
    if (!feed_path) return;
    FILE *f = fopen(feed_path, "rb");
    if (!f) return;
    if (fseek(f, feed_offset, SEEK_SET) == 0) {
        uint8_t buf[4096];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0) { srv_put(buf, n); feed_offset += (long)n; }
    }
    fclose(f);
}
static size_t srv_take(uint8_t *out, size_t max) {
    size_t n = 0;
    while (n < max && srv_tail != srv_head) out[n++] = srv[srv_tail++ & (sizeof srv - 1)];
    return n;
}
static void sent(const uint8_t *p, size_t n) {
    if (!sent_path || !n) return;
    FILE *f = fopen(sent_path, "ab");
    if (f) { fwrite(p, 1, n, f); fclose(f); }
}

/* ------------------------------------------------------------- keyboard */
static struct { const char *name; int row, bit; } keys[] = {
    {"UP", 0, 0}, {"RIGHT", 0, 1}, {"DOWN", 0, 2}, {"LEFT", 1, 0}, {"COPY", 1, 1},
    {"CLR", 2, 0}, {"RETURN", 2, 2}, {"SHIFT", 2, 5}, {"CTRL", 2, 7}, {"ESC", 8, 2},
    {"TAB", 8, 4}, {"DEL", 9, 7}, {"D", 7, 5}, {"E", 7, 2}, {"M", 4, 6}, {"N", 5, 6},
    {"B", 6, 6}, {"SPACE", 5, 7},
};
static uint8_t held[10];
static uint32_t key_until, key_gap_until;
static char key_queue[64][32];
static unsigned kq_head, kq_tail;

extern u8 __real_kbd_read_row(void *keyboard, u8 row);
u8 __wrap_kbd_read_row(void *keyboard, u8 row) {
    u8 value = __real_kbd_read_row(keyboard, row);
    if (row < 10) value &= (u8)~held[row];
    return value;
}
static void key_press(const char *combo) {
    char buf[32];
    snprintf(buf, sizeof buf, "%s", combo);
    memset(held, 0, sizeof held);
    for (char *t = strtok(buf, "+"); t; t = strtok(NULL, "+")) {
        size_t i;
        for (i = 0; i < sizeof keys / sizeof *keys; ++i)
            if (!strcmp(keys[i].name, t)) { held[keys[i].row] |= (u8)(1u << keys[i].bit); break; }
        if (i == sizeof keys / sizeof *keys) fprintf(stderr, "PT_TEST UNKNOWN_KEY %s\n", t);
    }
    fprintf(stderr, "PT_TEST KEY %s\n", combo);
}
static void keys_tick(void) {
    if (key_until && ms >= key_until) { memset(held, 0, sizeof held); key_until = 0; key_gap_until = ms + 100; }
    if (!key_until && ms >= key_gap_until && kq_tail != kq_head) {
        key_press(key_queue[kq_tail++ % 64]);
        key_until = ms + 100;
    }
}

/* ------------------------------------------------------------- commands */
static long cmd_offset;
static void cmds_poll(void) {
    if (!cmd_path) return;
    FILE *f = fopen(cmd_path, "r");
    if (!f) return;
    char line[128];
    if (fseek(f, cmd_offset, SEEK_SET) == 0) {
        while (fgets(line, sizeof line, f)) {
            size_t n = strlen(line);
            if (!n || line[n - 1] != '\n') break;  /* wait for whole lines */
            cmd_offset += (long)n;
            line[n - 1] = 0;
            if (!strncmp(line, "key ", 4)) snprintf(key_queue[kq_head++ % 64], 32, "%.31s", line + 4);
            else if (!strcmp(line, "close")) close_pending = true;
            else if (!strcmp(line, "linkdown")) { linked = false; pn_event(0, 3, NULL, 0); }
            fprintf(stderr, "PT_TEST CMD %s\n", line);
        }
    }
    fclose(f);
}

/* --------------------------------------------------------------- screen */
#define HSIZE 8192
static struct { uint64_t key; uint16_t code; char attr; bool used; } glyphs[HSIZE];
static void glyph_add(uint64_t key, uint16_t code, char attr) {
    unsigned h = (unsigned)((key * 0x9E3779B97F4A7C15ull) >> 51);
    while (glyphs[h].used) { if (glyphs[h].key == key) return; h = (h + 1) & (HSIZE - 1); }
    glyphs[h].used = true; glyphs[h].key = key; glyphs[h].code = code; glyphs[h].attr = attr;
}
static bool glyph_find(uint64_t key, uint16_t *code, char *attr) {
    unsigned h = (unsigned)((key * 0x9E3779B97F4A7C15ull) >> 51);
    while (glyphs[h].used) {
        if (glyphs[h].key == key) { *code = glyphs[h].code; *attr = glyphs[h].attr; return true; }
        h = (h + 1) & (HSIZE - 1);
    }
    return false;
}
static char last_screen[2 * 25 * 81 + 64];
static void screen_poll(CPC *cpc) {
    static const int plane_of_scan[8] = {0, 1, 3, 2, 7, 6, 4, 5};
    if (!screen_path) return;
    if (mem_read_video(&cpc->mem, 0x4003) != 'P' || mem_read_video(&cpc->mem, 0x4004) != 'T') return;
    static bool checked;
    if (!checked) {     /* struct layout sanity: standard CRTC set-up */
        checked = true;
        if (cpc->crtc.reg[1] != 40 || cpc->crtc.reg[6] != 25) {
            fprintf(stderr, "PT_TEST LAYOUT_MISMATCH R1=%u R6=%u\n", cpc->crtc.reg[1], cpc->crtc.reg[6]);
            abort();
        }
    }
    memset(glyphs, 0, sizeof glyphs);
    /* Order decides ambiguous cells: ASCII before CP437, so a reversed
       space reads as a space and not as a full block. */
    static const struct { int lo, hi; } ranges[] = {{32, 126}, {128, 255}};
    for (int r = 0; r < 2; ++r)
        for (int pass = 0; pass < 4; ++pass)
            for (int g = ranges[r].lo; g <= ranges[r].hi; ++g) {
                uint64_t key = 0;
                for (int s = 0; s < 8; ++s) {
                    uint8_t b = mem_read_video(&cpc->mem, (u16)(0x8100 + plane_of_scan[s] * 256 + g));
                    if ((pass & 2) && s == 7) b = 0xFF;
                    if (pass & 1) b = (uint8_t)~b;
                    key = key << 8 | b;
                }
                glyph_add(key, (uint16_t)g, "nrui"[pass]);
            }
    unsigned r12 = cpc->crtc.reg[12], r13 = cpc->crtc.reg[13];
    unsigned base = (r12 & 0x30) << 10, off = ((((r12 & 3) << 8) | r13) * 2) & 0x7FF;
    char text[25][81], attr[25][81];
    for (int row = 0; row < 25; ++row) {
        for (int col = 0; col < 80; ++col) {
            uint64_t key = 0;
            for (int k = 0; k < 8; ++k)
                key = key << 8 | mem_read_video(&cpc->mem, (u16)(base + k * 0x800 + ((off + row * 80 + col) & 0x7FF)));
            uint16_t code; char a;
            if (!glyph_find(key, &code, &a)) { code = '?'; a = 'x'; }
            text[row][col] = (char)code; attr[row][col] = a;
        }
        text[row][80] = attr[row][80] = '\n';
    }
    char out[sizeof last_screen];
    int n = snprintf(out, 64, "offset %u inks %u %u %u\n", off,      /* hardware colours */
                     cpc->ga.ink[0] & 31, cpc->ga.ink[1] & 31, cpc->ga.ink[16] & 31);
    for (int row = 0; row < 25; ++row) { memcpy(out + n, text[row], 81); n += 81; }
    for (int row = 0; row < 25; ++row) { memcpy(out + n, attr[row], 81); n += 81; }
    if (!memcmp(out, last_screen, (size_t)n)) return;
    memcpy(last_screen, out, (size_t)n);
    char tmp[512];
    snprintf(tmp, sizeof tmp, "%s.tmp", screen_path);
    FILE *f = fopen(tmp, "wb");
    if (!f) return;
    fwrite(out, 1, (size_t)n, f);
    fclose(f);
    rename(tmp, screen_path);
}

/* ------------------------------------------------------- PerryNet stubs */
uint32_t pn_millis(void) { return ms; }
bool pn_settings_load(pn_settings *s) { strcpy(s->ssid, "test-ap"); return true; }
uint8_t pn_settings_save(const pn_settings *s) { (void)s; return PN_OK; }
void pn_net_init(void) { linked = strncmp(scenario, "offline", 7) != 0; }
void pn_net_reset(void) { opened = false; close_pending = false; }
void pn_net_poll(bool active) { (void)active; }
void pn_net_command(const pn_frame *f) {
    uint8_t out[600] = {0};
    size_t n = 0;
    uint8_t status = PN_OK;
    switch (f->opcode) {
    case 0x14:
        if (joining && ms - join_at >= 3000) {
            joining = false;
            join_failed = strstr(scenario, "nonet") != NULL;
            linked = !join_failed;
            fprintf(stderr, "PT_TEST WIFI_%s\n", linked ? "UP" : "NONET");
        }
        if (joining) fprintf(stderr, "PT_TEST WIFI_STATUS joining\n");
        out[0] = linked ? 3 : joining ? 0 : join_failed ? 1 : 6; out[1] = linked;
        if (strstr(scenario, "stall") && joining && !stall_done && ms - join_at >= 1000) {
            stall_done = stalled = true; stall_until = ms + 2500;
            stall_seq = f->seq; stall_ch = f->channel; memcpy(stall_out, out, 28);
            fprintf(stderr, "PT_TEST CORE0_STALL\n");
            return;
        }
        if (linked) {
            pn_put32(out + 2, (uint32_t)-55);
            out[6] = 192; out[7] = 0; out[8] = 2; out[9] = 20;
            out[10] = 192; out[11] = 0; out[12] = 2; out[13] = 1;
            out[14] = 255; out[15] = 255; out[16] = 255;
            out[18] = 192; out[19] = 0; out[20] = 2; out[21] = 1;
        }
        n = 28; break;
    case 0x12:      /* as the firmware: answered at once, joined later */
        linked = join_failed = false; joining = true; join_at = ms;
        fprintf(stderr, "PT_TEST WIFI_JOIN\n"); break;
    case 0x30: {
        assert(f->length == f->payload[0] + 4u);
        unsigned port = pn_u16(f->payload + 1 + f->payload[0]);
        fprintf(stderr, "PT_TEST OPEN %.*s %u flags %u\n", f->payload[0], (const char *)f->payload + 1,
                port, f->payload[f->length - 1]);
        if (!linked) status = PN_WIFI_DOWN;
        else if (!strcmp(scenario, "connect-fail")) status = PN_CONNECT_FAILED;
        else {
            opened = true; closed_sent = false; ++opens;
            out[0] = 1; out[1] = 192; out[3] = 2; out[4] = 20; pn_put16(out + 5, 49152); n = 7;
        }
        break;
    }
    case 0x35: {
        if (!opened || f->channel != 1) { status = PN_BAD_CHANNEL; break; }
        unsigned max = f->length == 2 ? pn_u16(f->payload) : 511;
        if (max > 511) max = 511;
        if (!recvs++) fprintf(stderr, "PT_TEST RECV_MAX %u\n", max);
        n = srv_take(out, max);
        if (n) {
            if (!first_data_ms) first_data_ms = ms;
            last_data_ms = ms;
            bytes_served += n;
        }
        if (!pn_ack(f->seq, f->channel, PN_OK, out, n)) abort();
        if (close_pending && srv_tail == srv_head && !closed_sent) {
            pn_event(1, 0x11, NULL, 0);
            opened = false; closed_sent = true; close_pending = false;
            fprintf(stderr, "PT_TEST REMOTE_CLOSE served=%lu first=%u last=%u\n",
                    bytes_served, (unsigned)first_data_ms, (unsigned)last_data_ms);
        }
        return;
    }
    case 0x32:
        if (!opened || f->channel != 1) { status = PN_IO_ERROR; pn_put16(out, 0); n = 2; break; }
        sent(f->payload, f->length);
        fprintf(stderr, "PT_TEST SEND %u\n", f->length);
        if (strstr(scenario, "echo")) srv_put(f->payload, f->length);
        pn_put16(out, f->length); n = 2; break;
    case 0x31:
        if (!opened || f->channel != 1) { status = PN_BAD_CHANNEL; break; }
        opened = false; fprintf(stderr, "PT_TEST CLOSE\n"); break;
    default:
        status = PN_BAD_OPCODE;
    }
    pn_ack(f->seq, f->channel, status, out, n);
}

/* --------------------------------------------------------- USIfAC hooks */
/* Serial peer: honours XON/XOFF in "flow" scenarios, with 16 bytes of
   skid as a UART FIFO would give. */
static bool peer_paused, idle_logged;
static unsigned peer_skid;

/* Wi-Fi route: CPC writes to the network side and replies back, at once.
   The real board turns a request round in well under a millisecond; doing
   it per emulated frame would add 20 ms to every PerryNet exchange. */
static bool core0_busy(void) {
    if (!stalled) return false;
    if (ms < stall_until) return true;
    stalled = false;
    if (!pn_ack(stall_seq, stall_ch, PN_OK, stall_out, 28)) abort();
    return false;
}
static void pump(void) {
    uint8_t b;
    if (!board.wifi || bridge_load(&bridge.acknowledge) != bridge_load(&bridge.request)) return;
    while (queue_get(&board.tx, &b)) { assert(bridge_write(&bridge.to_net, &b, 1)); }
    if (!core0_busy()) pn_poll();
    while (queue_count(&board.rx) < QUEUE_SIZE && bridge_read(&bridge.from_net, &b)) protocol_receive(&board, b);
}

void usifac_init(USIfAC *u, bool enable, const char *backend, int port, const char *path) {
    (void)backend; (void)port; (void)path;
    memset(u, 0, sizeof *u);
    u->present = enable;
    u->pty_master = u->tcp_listen = u->tcp_client = -1;
    if (getenv("PT_SCENARIO")) scenario = getenv("PT_SCENARIO");
    feed_path = getenv("PT_FEED"); sent_path = getenv("PT_SENT");
    screen_path = getenv("PT_SCREEN"); cmd_path = getenv("PT_CMDS");
    protocol_init(&board);
    pn_init(&bridge);
}
void usifac_shutdown(USIfAC *u) {
    (void)u;
    fprintf(stderr, "PT_TEST END served=%lu recvs=%u overruns=%lu\n", bytes_served, recvs, uart_overruns);
}
void usifac_attach_perryfi(USIfAC *u, struct Perryfi *p) { (void)u; (void)p; }
void usifac_poll(USIfAC *u) {
    CPC *cpc = (CPC *)((char *)u - offsetof(CPC, usifac));
    screen_poll(cpc);
    if (!u->present || !strcmp(scenario, "absent")) return;
    ms += 20;
    feed_poll();
    cmds_poll();
    keys_tick();
    if (epoch != board.route_epoch) {
        epoch = board.route_epoch;
        bridge_store(&bridge.request, (epoch << 1) | board.wifi);
        uart_ready = false; peer_paused = false;
    }
    if (!core0_busy()) pn_poll();
    uint8_t b;
    if (!board.wifi) {
        if (board.pending_baud) {
            if (!baud_started) baud_started = ms;
            if (ms - baud_started >= 60) {
                uint32_t baud = board.pending_baud;
                if (!strcmp(scenario, "serial-mute")) board.baud_reply = false;
                protocol_baud_applied(&board, baud, baud);
                baud_started = 0; uart_ready = true;
                fprintf(stderr, "PT_TEST UART_BAUD %u\n", (unsigned)baud);
            }
            return;
        }
        while (queue_get(&board.tx, &b)) {
            sent(&b, 1);
            fprintf(stderr, "PT_TEST UART_TX %02X\n", b);
            if (strstr(scenario, "echo")) srv_put(&b, 1);
            if (strstr(scenario, "flow") && (b == 0x13 || b == 0x11)) {
                if (b == 0x13 && !peer_paused) peer_skid = 16;
                peer_paused = b == 0x13;
                fprintf(stderr, "PT_TEST UART_%s\n", peer_paused ? "XOFF" : "XON");
            }
        }
        if (uart_ready) {
            /* One frame of line time: baud/10 bytes per second. */
            unsigned budget = board.baud / 500;
            if (peer_paused) { if (budget > peer_skid) budget = peer_skid; peer_skid -= budget; }
            uint8_t chunk[512];
            size_t got = srv_take(chunk, budget < sizeof chunk ? budget : sizeof chunk);
            for (size_t i = 0; i < got; ++i)
                if (queue_count(&board.rx) < QUEUE_SIZE) protocol_receive(&board, chunk[i]);
                else if (!uart_overruns++) fprintf(stderr, "PT_TEST UART_OVERRUN\n");
            if (got) {
                if (!first_data_ms) first_data_ms = ms;
                last_data_ms = ms; bytes_served += got; idle_logged = false;
            } else if (bytes_served && !idle_logged && srv_tail == srv_head && !queue_count(&board.rx)) {
                idle_logged = true;     /* the CPC has taken everything */
                fprintf(stderr, "PT_TEST UART_IDLE served=%lu first=%u now=%u overruns=%lu\n",
                        bytes_served, (unsigned)first_data_ms, (unsigned)ms, uart_overruns);
            }
        }
        return;
    }
    pump();
}
u8 usifac_read(USIfAC *u, u8 lo) {
    if (!u->present || !strcmp(scenario, "absent")) return 255;
    uint8_t b = protocol_read(&board, lo & 1);
    protocol_read_commit(&board, lo & 1);
    return b;
}
void usifac_write(USIfAC *u, u8 lo, u8 value) {
    if (!u->present || !strcmp(scenario, "absent")) return;
    if (lo & 1) fprintf(stderr, "PT_TEST CONTROL %u\n", value);
    protocol_write(&board, lo & 1, value);
    if (!(lo & 1) && value == 0xC0) pump();     /* frame delimiter */
    if (lo & 1 && epoch != board.route_epoch) {
        epoch = board.route_epoch;
        bridge_store(&bridge.request, (epoch << 1) | board.wifi);
        uart_ready = false; peer_paused = false;
        if (!core0_busy()) pn_poll();
        pump();
    }
}
