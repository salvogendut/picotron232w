#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "protocol.h"
#include "version.h"

static protocol p;
static void expect(const char *text) {
    assert(queue_count(&p.rx) == strlen(text));
    while (*text) {
        assert(protocol_read(&p, true) == 0xff);
        assert(protocol_read(&p, false) == (uint8_t)*text++);
        protocol_read_commit(&p, false);
    }
    assert(protocol_read(&p, true) == 1);
}
int main(void) {
    protocol_init(&p);
    assert(p.baud == 115200 && !p.pending_baud);
    assert(protocol_read(&p, false) == 0);
    protocol_write(&p, true, 30); expect("\r\nSPEED:115200\r\n");
    protocol_write(&p, true, 31);
    expect("\r\nREV:D;FW:" REV_D_VERSION ";IMAGE:" REV_D_IMAGE ";DATA:FBD0;CTRL:FBD1\r\n");
    assert(!queue_count(&p.tx) && p.baud == 115200 && !p.pending_baud);
    for (unsigned round = 0; round < 3; ++round) {
        /* Includes binary zero, FF, full-vs-empty, overflow and wraparound. */
        for (unsigned i = 0; i < QUEUE_SIZE; ++i) protocol_receive(&p, (uint8_t)i);
        assert(queue_count(&p.rx) == QUEUE_SIZE && protocol_read(&p, true) == 0xff);
        protocol_receive(&p, 99); assert(p.rx_dropped == round + 1);
        for (unsigned i = 0; i < QUEUE_SIZE; ++i) {
            assert(protocol_read(&p, false) == (uint8_t)i);
            protocol_read_commit(&p, true); /* status reads never consume data */
            assert(protocol_read(&p, false) == (uint8_t)i);
            protocol_read_commit(&p, false);
        }
        assert(protocol_read(&p, true) == 1);
    }
    p.rx.head = p.rx.tail = UINT32_MAX - 10;
    for (unsigned i = 0; i < 256; ++i) protocol_receive(&p, (uint8_t)i);
    for (unsigned i = 0; i < 256; ++i) {
        assert(protocol_read(&p, false) == i); protocol_read_commit(&p, false);
    }
    for (unsigned i = 0; i < QUEUE_SIZE; ++i) protocol_write(&p, false, (uint8_t)i);
    protocol_write(&p, false, 42); assert(p.tx_dropped == 1);
    for (unsigned i = 0; i < QUEUE_SIZE; ++i) {
        uint8_t v; assert(queue_get(&p.tx, &v) && v == (uint8_t)i);
    }
    static const uint32_t rates[] = {300,2400,9600,19200,38400,57600,115200};
    for (unsigned i = 0; i < 7; ++i) {
        protocol_write(&p, true, i + 10);
        assert(p.pending_baud == rates[i] && queue_count(&p.rx) == 0);
        protocol_baud_applied(&p, rates[i], rates[i] + 1);
        assert(p.actual_baud == rates[i] + 1 && !p.pending_baud);
        char reply[32]; snprintf(reply, sizeof reply, "\r\nSPEED:%u\r\n", rates[i]); expect(reply);
    }
    protocol_write(&p, true, 20); protocol_baud_applied(&p, 31250, 31250);
    expect("\r\nSPEED:31250\r\n");
    for (unsigned i = 17; i <= 19; ++i) {
        protocol_write(&p, true, i); expect("\r\nERROR:BAUD\r\n"); assert(p.baud == 31250);
    }
    protocol_write(&p, true, 2); expect("\r\nERROR:BURST\r\n");
    protocol_write(&p, true, 255); expect("\r\nERROR:COMMAND\r\n");
    protocol_write(&p, true, 3); assert(!queue_count(&p.rx));
    for (unsigned i = 0; i < QUEUE_SIZE - 2; ++i) protocol_receive(&p, 0xAA);
    protocol_write(&p, true, 30);
    assert(p.reply_dropped == 1 && queue_count(&p.rx) == QUEUE_SIZE - 2);
    protocol_write(&p, true, 1); assert(!queue_count(&p.rx));
    protocol_write(&p, false, 1); protocol_receive(&p, 2);
    protocol_write(&p, true, 0);
    assert(!queue_count(&p.rx) && !queue_count(&p.tx) && p.pending_baud == 115200);
    protocol_baud_applied(&p, 115200, 115207); assert(!queue_count(&p.rx));
    /* A second command during a staged baud change must survive the first completion. */
    protocol_set_baud(&p, 300, true); protocol_set_baud(&p, 9600, true);
    protocol_baud_applied(&p, 300, 300);
    assert(p.pending_baud == 9600 && !queue_count(&p.rx));
    protocol_baud_applied(&p, 9600, 9600); expect("\r\nSPEED:9600\r\n");
    assert(!protocol_baud_supported(0) && !protocol_baud_supported(230400));
    protocol_write(&p, false, 123); protocol_receive(&p, 45);
    uint32_t epoch = p.route_epoch;
    protocol_write(&p, true, 33);
    assert(p.wifi && p.route_epoch == epoch+1 && !queue_count(&p.rx) && !queue_count(&p.tx));
    protocol_write(&p, true, 34); expect(PICOTRON_RS232_ONLY ? "\r\nMODE:LOCAL;PROTO:PERRYNET:1\r\n" : "\r\nMODE:WIFI;PROTO:PERRYNET:1\r\n");
    protocol_write(&p, true, 32); assert(!p.wifi && p.route_epoch == epoch+2);
    protocol_write(&p, true, 34); expect("\r\nMODE:RS232\r\n");
    protocol_write(&p, true, 33); protocol_reset(&p); assert(!p.wifi && p.route_epoch == epoch+4);
    puts("protocol: PASS (binary queues, full/empty/wrap, overflow, commands, staged baud, reset)");
}
