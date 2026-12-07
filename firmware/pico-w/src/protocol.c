#include "protocol.h"
#include "version.h"
#include <stdio.h>
#include <string.h>

_Static_assert((QUEUE_SIZE & (QUEUE_SIZE - 1)) == 0, "power-of-two queue");
size_t queue_count(const byte_queue *q) { return (uint32_t)(q->head - q->tail); }
bool queue_put(byte_queue *q, uint8_t value) {
    if (queue_count(q) == QUEUE_SIZE) return false;
    q->bytes[q->head++ & (QUEUE_SIZE - 1)] = value;
    return true;
}
bool queue_get(byte_queue *q, uint8_t *value) {
    if (!queue_count(q)) return false;
    *value = q->bytes[q->tail++ & (QUEUE_SIZE - 1)];
    return true;
}
uint8_t queue_peek(const byte_queue *q) {
    return queue_count(q) ? q->bytes[q->tail & (QUEUE_SIZE - 1)] : 0;
}
static void clear(byte_queue *q) { q->head = q->tail = 0; }
static void reply(protocol *p, const char *text) {
    size_t n = strlen(text);
    /* Whole replies or none: never inject a truncated control message. */
    if (n > QUEUE_SIZE - queue_count(&p->rx)) { ++p->reply_dropped; return; }
    while (*text) queue_put(&p->rx, (uint8_t)*text++);
}
static void speed_reply(protocol *p) {
    char text[32];
    snprintf(text, sizeof text, "\r\nSPEED:%lu\r\n", (unsigned long)p->baud);
    reply(p, text);
}
void protocol_init(protocol *p) {
    memset(p, 0, sizeof *p);
    p->baud = p->actual_baud = 115200;
}
void protocol_select(protocol *p, bool wifi) {
    clear(&p->rx); clear(&p->tx);
    p->wifi = wifi; ++p->route_epoch; p->baud_reply = false;
}
void protocol_reset(protocol *p) {
    protocol_select(p, false);
    p->pending_baud = 115200;
    p->baud_reply = false;
}
uint8_t protocol_read(const protocol *p, bool control) {
    return control ? (queue_count(&p->rx) ? 0xff : 1) : queue_peek(&p->rx);
}
void protocol_read_commit(protocol *p, bool control) {
    uint8_t discarded;
    if (!control) queue_get(&p->rx, &discarded);
}
bool protocol_baud_supported(uint32_t baud) {
    static const uint32_t rates[] = {300,2400,9600,19200,38400,57600,115200,31250};
    for (size_t i = 0; i < sizeof rates / sizeof rates[0]; ++i)
        if (baud == rates[i]) return true;
    return false;
}
void protocol_set_baud(protocol *p, uint32_t baud, bool with_reply) {
    if (!protocol_baud_supported(baud)) {
        ++p->unsupported; reply(p, "\r\nERROR:BAUD\r\n"); return;
    }
    /* Mode changes discard buffered traffic; caller must change speed at idle. */
    clear(&p->rx); clear(&p->tx);
    p->pending_baud = baud; p->baud_reply = with_reply;
}
void protocol_baud_applied(protocol *p, uint32_t requested, uint32_t actual) {
    p->baud = requested; p->actual_baud = actual;
    if (p->pending_baud == requested) {
        p->pending_baud = 0;
        if (p->baud_reply) speed_reply(p);
        p->baud_reply = false;
    }
}
void protocol_write(protocol *p, bool control, uint8_t value) {
    static const uint32_t rates[] = {300,2400,9600,19200,38400,57600,115200};
    if (!control) {
        if (!queue_put(&p->tx, value)) ++p->tx_dropped;
    } else if (value == 0) protocol_reset(p);
    else if (value == 1) clear(&p->rx);
    else if (value == 3) { /* Normal byte mode is always active. */ }
    else if (value >= 10 && value <= 16) protocol_set_baud(p, rates[value-10], true);
    else if (value == 20) protocol_set_baud(p, 31250, true);
    else if (value == 30) speed_reply(p);
    else if (value == 31) reply(p, "\r\nREV:D;FW:" REV_D_VERSION ";IMAGE:" REV_D_IMAGE
                               ";DATA:FBD0;CTRL:FBD1\r\n");
    else if (value == 32 || value == 33) protocol_select(p, value == 33);
    else if (value == 34) reply(p, p->wifi ? (PICOTRON_RS232_ONLY ? "\r\nMODE:LOCAL;PROTO:PERRYNET:1\r\n" : "\r\nMODE:WIFI;PROTO:PERRYNET:1\r\n") : "\r\nMODE:RS232\r\n");
    else {
        ++p->unsupported;
        reply(p, value == 2 ? "\r\nERROR:BURST\r\n" :
            value >= 17 && value <= 19 ? "\r\nERROR:BAUD\r\n" : "\r\nERROR:COMMAND\r\n");
    }
}
void protocol_receive(protocol *p, uint8_t value) {
    if (!queue_put(&p->rx, value)) ++p->rx_dropped;
}
