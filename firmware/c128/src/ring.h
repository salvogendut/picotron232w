/* SPDX-License-Identifier: GPL-3.0-or-later
   Single-producer single-consumer byte ring. head and tail are free-running
   counts; the size is a power of two. Producer and consumer may be different
   cores: each index is written by one side only, and the barrier orders the
   data store before the index store that publishes it. */
#ifndef C128_RING_H
#define C128_RING_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    volatile uint32_t head;     /* written by the producer */
    volatile uint32_t tail;     /* written by the consumer */
    uint8_t *buf;
    uint32_t mask;              /* size - 1 */
} ring_t;

#define RING_BARRIER() __sync_synchronize()

static inline void ring_init(ring_t *r, uint8_t *buf, uint32_t size) {
    r->head = r->tail = 0; r->buf = buf; r->mask = size - 1;
}
static inline uint32_t ring_count(const ring_t *r) { return r->head - r->tail; }
static inline uint32_t ring_space(const ring_t *r) { return r->mask + 1 - (r->head - r->tail); }
static inline bool ring_put(ring_t *r, uint8_t b) {
    uint32_t h = r->head;
    if (h - r->tail > r->mask) return false;
    r->buf[h & r->mask] = b;
    RING_BARRIER();
    r->head = h + 1;
    return true;
}
static inline int ring_get(ring_t *r) {
    uint32_t t = r->tail;
    if (t == r->head) return -1;
    RING_BARRIER();
    uint8_t b = r->buf[t & r->mask];
    RING_BARRIER();
    r->tail = t + 1;
    return b;
}
static inline int ring_peek(const ring_t *r) {
    uint32_t t = r->tail;
    if (t == r->head) return -1;
    RING_BARRIER();
    return r->buf[t & r->mask];
}
/* All or nothing, published with one index store. */
static inline bool ring_write(ring_t *r, const uint8_t *d, uint32_t n) {
    uint32_t h = r->head;
    if (n > ring_space(r)) return false;
    for (uint32_t i = 0; i < n; ++i) r->buf[(h + i) & r->mask] = d[i];
    RING_BARRIER();
    r->head = h + n;
    return true;
}
/* Consumer side: drop everything published so far. */
static inline void ring_drain(ring_t *r) { RING_BARRIER(); r->tail = r->head; }
/* Producer side: drop everything not yet consumed (producer and consumer on one core). */
static inline void ring_clear_local(ring_t *r) { r->head = r->tail; }

#endif
