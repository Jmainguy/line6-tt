/* Offline prototype, not installed. All calls require external serialization.
 * Stock entry/exit bracket the WHOLE frame, including sleeps and tail calls.
 * Custom begin/copy/publish/end must share ONE bounded non-preemptible interval;
 * no stock writer, scheduler kick, source read, or waiting call in that interval.
 * This excludes custom insertion into stock frames; it does not serialize stock
 * against stock or prove hook coverage. Initialize only at a proven idle epoch.
 */
#ifndef TT_FRAME_ADMISSION_H
#define TT_FRAME_ADMISSION_H
#include <stdint.h>

struct tt_frame_admission {
    uint32_t stock_active, custom_active, poisoned;
};

/* Poison disables custom admission, not ordinary stock operation. A successful
 * entry must have exactly one matching exit, even when already poisoned.
 */
static inline int tt_frame_stock_enter(struct tt_frame_admission *s) {
    if (s->custom_active || s->stock_active == UINT32_MAX) {
        s->poisoned = 1;
        return 0;
    }
    ++s->stock_active;
    return 1;
}

static inline void tt_frame_stock_exit(struct tt_frame_admission *s,
                                        int complete_frame) {
    if (!s->stock_active || s->custom_active) {
        s->poisoned = 1;
        return;
    }
    --s->stock_active;
    /* Conservatively includes any error even if no prefix actually escaped. */
    if (!complete_frame) s->poisoned = 1;
}

static inline int tt_frame_custom_begin(struct tt_frame_admission *s) {
    if (s->poisoned || s->stock_active || s->custom_active) return 0;
    s->custom_active = 1;
    return 1;
}

static inline void tt_frame_custom_end_sized(struct tt_frame_admission *s,
        uint32_t accepted, uint32_t expected) {
    if (!s->custom_active || s->stock_active) s->poisoned = 1;
    /* Zero means nothing published. A nonzero result must be the complete,
     * caller-pinned frame; partial publication poisons future custom work. */
    if (accepted != 0 && (!expected || accepted != expected)) s->poisoned = 1;
    s->custom_active = 0;
}

/* Preserve the original scalar-property frame contract. */
static inline void tt_frame_custom_end(struct tt_frame_admission *s,
                                        uint32_t accepted) {
    tt_frame_custom_end_sized(s, accepted, 16);
}
#endif
