#ifndef REV_D_BRIDGE_H
#define REV_D_BRIDGE_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define BRIDGE_SIZE 4096u
/* Exactly one producer and one consumer per ring. Publication uses release /
   acquire, never a spinlock or an interrupt-disabled critical section. */
typedef struct { uint8_t data[BRIDGE_SIZE]; uint32_t head, tail; } bridge_ring;
static inline uint32_t bridge_load(const uint32_t *p) { return __atomic_load_n(p, __ATOMIC_ACQUIRE); }
static inline void bridge_store(uint32_t *p, uint32_t v) { __atomic_store_n(p, v, __ATOMIC_RELEASE); }
static inline size_t bridge_count(const bridge_ring *q) { return (uint32_t)(bridge_load(&q->head)-bridge_load(&q->tail)); }
static inline size_t bridge_free(const bridge_ring *q) { return BRIDGE_SIZE-bridge_count(q); }
static inline bool bridge_write(bridge_ring *q, const uint8_t *data, size_t n) {
    uint32_t h=bridge_load(&q->head), t=bridge_load(&q->tail);
    if (n > BRIDGE_SIZE-(uint32_t)(h-t)) return false;
    for (size_t i=0;i<n;++i) q->data[(h+i)&(BRIDGE_SIZE-1)]=data[i];
    bridge_store(&q->head,h+(uint32_t)n); return true;
}
static inline bool bridge_read(bridge_ring *q, uint8_t *v) {
    uint32_t t=bridge_load(&q->tail);
    if (t==bridge_load(&q->head)) return false;
    *v=q->data[t&(BRIDGE_SIZE-1)]; bridge_store(&q->tail,t+1); return true;
}
/* Reset only under the route-generation handshake, with core 1 quiescent. */
static inline void bridge_clear(bridge_ring *q) { bridge_store(&q->head,0); bridge_store(&q->tail,0); }
typedef struct { bridge_ring to_net, from_net; uint32_t request, acknowledge; } network_bridge;
#endif
