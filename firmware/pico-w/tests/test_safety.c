#include <assert.h>
#include <stdio.h>
#include "safety.h"

int main(void) {
    safety_state s = {0};
    assert(!safety_poll(&s, 0, true, true, true, 0));
    assert(!safety_poll(&s, 999, true, true, true, 999));
    assert(safety_poll(&s, 1000, true, true, true, 1000) == FAULT_WAIT);
    assert(!safety_poll(&s, 1001, true, false, true, 1001));
    assert(!safety_poll(&s, 9999, true, false, true, 9999));
    assert(safety_poll(&s, 10000, true, false, true, 10000) == FAULT_CYCLE);
    assert(!safety_poll(&s, 10001, false, true, true, 0));
    assert(!safety_poll(&s, 12000, true, false, false, 10001));
    assert(safety_poll(&s, 12001, true, false, false, 10001) == FAULT_SERVICE);
    for (uint32_t start = UINT32_MAX - 1000; start != UINT32_MAX; ++start) {
        s = (safety_state){0};
        assert(!safety_poll(&s, start, true, true, true, start));
        assert(!safety_poll(&s, start + 999, true, true, true, start + 999));
        assert(safety_poll(&s, start + 1000, true, true, true, start + 1000) == FAULT_WAIT);
        assert(!safety_poll(&s, start + 1001, false, false, false, 0));
        assert(!safety_poll(&s, start + 1002, true, true, true, start + 1002));
    }
    /* Separate short cycles must not accumulate into a false timeout. */
    s = (safety_state){0};
    for (uint32_t t = 0; t < 20000; t += 100) {
        bool active = t % 400 < 200;
        assert(!safety_poll(&s, t, true, active, active, t));
    }
    puts("safety: PASS (WAIT/cycle/service thresholds, disarm, timer wrap, separate cycles)");
}
