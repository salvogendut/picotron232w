#ifndef REV_D_PROTOCOL_H
#define REV_D_PROTOCOL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define QUEUE_SIZE 4096u
typedef struct { uint8_t bytes[QUEUE_SIZE]; uint32_t head, tail; } byte_queue;
typedef struct {
    byte_queue rx, tx;
    uint32_t baud, actual_baud, pending_baud;
    bool baud_reply, wifi;
    uint32_t route_epoch;
    uint32_t rx_dropped, tx_dropped, reply_dropped, unsupported, uart_errors;
} protocol;

size_t queue_count(const byte_queue *q);
bool queue_put(byte_queue *q, uint8_t value);
bool queue_get(byte_queue *q, uint8_t *value);
uint8_t queue_peek(const byte_queue *q);
void protocol_init(protocol *p);
void protocol_reset(protocol *p);
void protocol_select(protocol *p, bool wifi);
uint8_t protocol_read(const protocol *p, bool control);
void protocol_read_commit(protocol *p, bool control);
void protocol_write(protocol *p, bool control, uint8_t value);
bool protocol_baud_supported(uint32_t baud);
void protocol_set_baud(protocol *p, uint32_t baud, bool reply);
void protocol_baud_applied(protocol *p, uint32_t requested, uint32_t actual);
void protocol_receive(protocol *p, uint8_t value);
#endif
