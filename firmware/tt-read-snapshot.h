/* Internal result snapshot, not a USB wire ABI. Caller serializes with every
 * lifecycle producer; out is valid, aligned, disjoint storage. No pointers
 * escape. Reading a result does not consume it, reset IDs or enable policy.
 */
#ifndef TT_READ_SNAPSHOT_H
#define TT_READ_SNAPSHOT_H
#include "tt-read-lifecycle.h"
struct tt_read_result {
    uint32_t phase, request_id;
    int32_t error;
    uint32_t value_bits;
};
_Static_assert(sizeof(struct tt_read_result) == 16, "result layout changed");

/* A mismatched/invalid ID leaves output and state untouched. Exact-ID polls
 * may expire PREPARED/INFLIGHT at the deadline. Non-complete results never
 * expose leftover error/value fields; completed errors expose no scalar.
 */
static inline int tt_read_snapshot(struct tt_read_lifecycle *s, uint32_t now,
    uint32_t id, struct tt_read_result *out) {
    if (id < 0x80000000u || id == UINT32_MAX || id != s->request_id ||
        s->phase > TT_READ_DISCONNECTED) return 0;
    tt_read_poll(s, now);
    out->phase = s->phase;
    out->request_id = id;
    out->error = s->phase == TT_READ_COMPLETE ? s->error : 0;
    out->value_bits = s->phase == TT_READ_COMPLETE && s->error == 0 ? s->value_bits : 0;
    return 1;
}
#endif
