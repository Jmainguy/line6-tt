#include <assert.h>
#include "tt-frame-admission.h"

int main(void) {
    struct tt_frame_admission s = {0};
    /* Stock may sleep before first byte or between chunks: neither admits us. */
    for (unsigned depth = 1; depth <= 16; ++depth) {
        assert(tt_frame_stock_enter(&s));
        assert(s.stock_active == depth);
        assert(!tt_frame_custom_begin(&s));
    }
    for (unsigned depth = 16; depth; --depth) {
        assert(!tt_frame_custom_begin(&s));
        tt_frame_stock_exit(&s, 1);
        assert(s.stock_active == depth - 1);
    }
    assert(tt_frame_custom_begin(&s));
    assert(!tt_frame_custom_begin(&s));
    tt_frame_custom_end(&s, 16);
    assert(!s.poisoned);
    assert(tt_frame_custom_begin(&s));
    tt_frame_custom_end(&s, 0);
    assert(!s.poisoned);
    assert(tt_frame_custom_begin(&s));
    tt_frame_custom_end_sized(&s, 12, 12);
    assert(!s.poisoned);
    assert(tt_frame_custom_begin(&s));
    tt_frame_custom_end_sized(&s, 408, 408);
    assert(!s.poisoned);
    assert(tt_frame_custom_begin(&s));
    tt_frame_custom_end_sized(&s, 11, 12);
    assert(s.poisoned);

    for (unsigned n = 1; n < 32; ++n) {
        s = (struct tt_frame_admission){0};
        assert(tt_frame_custom_begin(&s));
        tt_frame_custom_end(&s, n);
        assert(s.poisoned == (n != 16));
        assert(tt_frame_custom_begin(&s) == (n == 16));
    }
    s = (struct tt_frame_admission){0};
    assert(tt_frame_stock_enter(&s));
    tt_frame_stock_exit(&s, 0);
    assert(!tt_frame_custom_begin(&s));
    /* A subsequent successful stock frame cannot clear a partial failure. */
    assert(tt_frame_stock_enter(&s));
    tt_frame_stock_exit(&s, 1);
    assert(s.poisoned && !tt_frame_custom_begin(&s));

    s = (struct tt_frame_admission){0};
    tt_frame_stock_exit(&s, 1);
    assert(s.poisoned && s.stock_active == 0);
    s = (struct tt_frame_admission){UINT32_MAX, 0, 0};
    assert(!tt_frame_stock_enter(&s));
    assert(s.poisoned && s.stock_active == UINT32_MAX);
    s = (struct tt_frame_admission){0};
    assert(tt_frame_custom_begin(&s));
    assert(!tt_frame_stock_enter(&s)); /* violated serialization contract */
    assert(s.poisoned);
    tt_frame_custom_end(&s, 0);
    assert(!tt_frame_custom_begin(&s));
    s = (struct tt_frame_admission){0};
    tt_frame_custom_end(&s, 0);
    assert(s.poisoned);
    return 0;
}
