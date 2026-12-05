#include "ip4_addr.h"
static inline const ip4_addr_t *dns_getserver(unsigned index) {
    (void)index;
    static const ip4_addr_t dns = {{192, 0, 2, 1}};
    return &dns;
}
