#include <assert.h>
#include "tt-frame-instance.h"
int main(void) {
    struct tt_frame_admission s = {0};
    uintptr_t other[] = {0, UINTPTR_MAX, 0x10003f7c, 0x10005b18, 0x1000645c};
    for (unsigned i = 0; i < sizeof(other)/sizeof(other[0]); ++i) {
        assert(tt_frame_instance_enter(&s, other[i]) == 0);
        tt_frame_instance_exit(&s, 0, -1);
        assert(s.stock_active == 0 && s.poisoned == 0);
    }
    uint32_t a = tt_frame_instance_enter(&s, TT_FRAME_DSP_PROXY);
    uint32_t b = tt_frame_instance_enter(&s, TT_FRAME_DSP_PROXY);
    assert(a == 1 && b == 1 && s.stock_active == 2);
    /* Exit depends on the entry ticket, not on a re-read of proxy+4. */
    tt_frame_instance_exit(&s, b, 0);
    assert(s.stock_active == 1 && !tt_frame_custom_begin(&s));
    tt_frame_instance_exit(&s, a, 8);
    assert(s.stock_active == 0 && !s.poisoned);
    a = tt_frame_instance_enter(&s, TT_FRAME_DSP_PROXY);
    tt_frame_instance_exit(&s, a, INT32_MIN);
    assert(s.poisoned && s.stock_active == 0);
    assert(!tt_frame_custom_begin(&s));
    s = (struct tt_frame_admission){UINT32_MAX, 0, 0};
    a = tt_frame_instance_enter(&s, TT_FRAME_DSP_PROXY);
    assert(a == 0 && s.poisoned);
    tt_frame_instance_exit(&s, a, 0);
    assert(s.stock_active == UINT32_MAX); /* failed entry cannot decrement */
    s = (struct tt_frame_admission){0};
    tt_frame_instance_exit(&s, 2, 0);
    assert(s.poisoned && s.stock_active == 0);
    return 0;
}
