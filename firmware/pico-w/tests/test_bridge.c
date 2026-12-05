#include "bridge.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
static bridge_ring ring;
#define TOTAL 2000000u
static void *producer(void *unused) {
    (void)unused;
    for(unsigned i=0;i<TOTAL;) {
        uint8_t bytes[31];unsigned n=TOTAL-i<31?TOTAL-i:31;
        for(unsigned j=0;j<n;++j)bytes[j]=(uint8_t)(i+j);
        if(bridge_write(&ring,bytes,n))i+=n;
    }
    return NULL;
}
int main(void) {
    ring.head=ring.tail=UINT32_MAX-100; /* cross counter and ring boundaries */
    pthread_t thread;assert(!pthread_create(&thread,NULL,producer,NULL));
    for(unsigned i=0;i<TOTAL;) {
        uint8_t value;
        if(bridge_read(&ring,&value)) {assert(value==(uint8_t)i);++i;}
    }
    assert(!pthread_join(thread,NULL));assert(!bridge_count(&ring));
    puts("bridge: PASS (2,000,000 bytes, concurrent producer/consumer, batch publication and counter wrap)");
}
