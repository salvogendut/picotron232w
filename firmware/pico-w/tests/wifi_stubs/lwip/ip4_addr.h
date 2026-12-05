#ifndef WIFI_TEST_IP4_H
#define WIFI_TEST_IP4_H
#include <stdio.h>
typedef struct { unsigned octets[4]; } ip4_addr_t;
static inline char *ip4addr_ntoa_r(const ip4_addr_t *ip, char *out, int size) {
    snprintf(out, (size_t)size, "%u.%u.%u.%u", ip->octets[0], ip->octets[1], ip->octets[2], ip->octets[3]);
    return out;
}
#define ip_2_ip4(ip) (ip)
#endif
