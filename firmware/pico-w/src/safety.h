#ifndef REV_D_SAFETY_H
#define REV_D_SAFETY_H
#include <stdbool.h>
#include <stdint.h>

enum { FAULT_NONE, FAULT_WAIT, FAULT_CYCLE, FAULT_SERVICE, FAULT_FIFO, FAULT_LED };
typedef struct {
    uint32_t wait_since, enabled_since;
    bool was_waiting, was_enabled;
} safety_state;

/* Pure time/state logic; output overrides and watchdog feeding belong to HAL.
   Unsigned elapsed arithmetic remains correct across the 32-bit timer wrap. */
static inline uint32_t safety_poll(safety_state *s, uint32_t now, bool armed,
                                  bool waiting, bool enabled, uint32_t heartbeat) {
    if (!armed) { s->was_waiting = s->was_enabled = false; return FAULT_NONE; }
    if (waiting && !s->was_waiting) s->wait_since = now;
    if (enabled && !s->was_enabled) s->enabled_since = now;
    s->was_waiting = waiting; s->was_enabled = enabled;
    if (waiting && (uint32_t)(now - s->wait_since) >= 1000) return FAULT_WAIT;
    if (enabled && (uint32_t)(now - s->enabled_since) >= 10000) return FAULT_CYCLE;
    if ((uint32_t)(now - heartbeat) >= 2000) return FAULT_SERVICE;
    return FAULT_NONE;
}
#endif
