#ifndef PN_TEST_CC_H
#define PN_TEST_CC_H
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#define LWIP_PLATFORM_DIAG(x) do { printf x; } while(0)
#define LWIP_PLATFORM_ASSERT(x) do { fprintf(stderr,"lwIP: %s\n",x); abort(); } while(0)
#define LWIP_RAND() ((uint32_t)rand())
#endif
