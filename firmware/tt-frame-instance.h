/* Offline logic only. Caller serializes these operations. Numeric identity
 * filtering does not dereference a proxy or its changing stream binding.
 */
#ifndef TT_FRAME_INSTANCE_H
#define TT_FRAME_INSTANCE_H
#include "tt-frame-admission.h"
#define TT_FRAME_DSP_PROXY 0x10003f70u

static inline uint32_t tt_frame_instance_enter(struct tt_frame_admission *s,
                                               uintptr_t proxy) {
    if (proxy != TT_FRAME_DSP_PROXY) return 0;
    return (uint32_t)tt_frame_stock_enter(s);
}

static inline void tt_frame_instance_exit(struct tt_frame_admission *s,
                                           uint32_t ticket, int32_t result) {
    if (ticket == 0) return;
    if (ticket != 1) {
        s->poisoned = 1;
        return;
    }
    /* Stock contract: negative means failed, not necessarily zero bytes sent.
     * A replacement short-returning stream writer would invalidate this rule.
     */
    tt_frame_stock_exit(s, result >= 0);
}
#endif
