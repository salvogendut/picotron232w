#ifndef PICOTRON_WIPE_H
#define PICOTRON_WIPE_H
#include <stddef.h>

static inline void wipe_bytes(void *buffer, size_t size) {
    volatile unsigned char *p = buffer;
    while (size--) *p++ = 0;
}
#endif
