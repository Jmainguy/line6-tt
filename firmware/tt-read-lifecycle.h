/* Experimental host-tested logic only; NOT linked into installed firmware.
 * Calls must be serialized by the eventual adapter. ID allocation/reservation,
 * packet parsing, transport admission, clock provenance and reply interception
 * are outside this module. Never attach a stock pending-node value pointer here.
 */
#ifndef TT_READ_LIFECYCLE_H
#define TT_READ_LIFECYCLE_H
#include <stdint.h>

enum tt_read_phase { TT_READ_IDLE, TT_READ_PREPARED, TT_READ_INFLIGHT,
                     TT_READ_COMPLETE, TT_READ_EXPIRED, TT_READ_SEND_FAILED,
                     TT_READ_DISCONNECTED };
struct tt_read_lifecycle {
    uint32_t phase, high_water_id, request_id, started, timeout;
    int32_t error;
    uint32_t value_bits;
};

/* Call at the beginning of connection invalidation, serialized with admission
 * and reply handling. This neither closes stock transport nor cancels a peer
 * request. Preserve burned IDs and partial-send failure; discard stale values.
 * No reopen API: a fresh epoch requires separately proven old-reply exclusion.
 */
static inline void tt_read_disconnect(struct tt_read_lifecycle *s) {
    if (s->phase != TT_READ_SEND_FAILED) s->phase = TT_READ_DISCONNECTED;
    s->error = 0;
    s->value_bits = 0;
}

/* Zero initialize once per proven transport epoch, not once per request.
 * IDs are burned monotonically even on admission failure. Wrap is refused.
 * This prevents reuse within this owner only; it does NOT reserve against stock.
 */
static inline int tt_read_prepare(struct tt_read_lifecycle *s, uint32_t id,
                                  uint32_t now, uint32_t timeout) {
    if ((s->phase != TT_READ_IDLE && s->phase != TT_READ_COMPLETE &&
         s->phase != TT_READ_EXPIRED) ||
        id == 0 || id == UINT32_MAX || id <= s->high_water_id ||
        timeout == 0 || timeout >= 0x80000000u) return 0;
    s->phase = TT_READ_PREPARED;
    s->high_water_id = s->request_id = id;
    s->started = now;
    s->timeout = timeout;
    s->error = 0;
    s->value_bits = 0;
    return 1;
}

/* Must run at least once per half clock range. Units chosen by adapter.
 * Expiration is not peer cancellation and does not authorize transport reset.
 */
static inline void tt_read_poll(struct tt_read_lifecycle *s, uint32_t now) {
    if ((s->phase == TT_READ_PREPARED || s->phase == TT_READ_INFLIGHT) &&
        (uint32_t)(now - s->started) >= s->timeout)
        s->phase = TT_READ_EXPIRED;
}

/* Adapter reports complete expected-size admission only. Partial acceptance
 * is a terminal error: NEVER retry the remainder or retransmit from this helper.
 * SEND_FAILED is sticky: a separately proven transport-epoch reset is required
 * before reinitializing this structure. There is intentionally no reset API.
 */
static inline int tt_read_admitted_sized(struct tt_read_lifecycle *s,
    uint32_t now, uint32_t accepted_bytes, uint32_t expected_bytes) {
    /* Admission and this report must be one serialized adapter action; no
     * poll/reply/prepare may intervene. Partial framing dominates timeout. */
    if (s->phase != TT_READ_PREPARED) return 0;
    if (!expected_bytes || accepted_bytes != expected_bytes) {
        s->phase = TT_READ_SEND_FAILED;
        return 0;
    }
    tt_read_poll(s, now);
    if (s->phase != TT_READ_PREPARED) return 0;
    s->phase = TT_READ_INFLIGHT;
    return 1;
}

/* Preserve the original scalar-property reader contract. */
static inline int tt_read_admitted(struct tt_read_lifecycle *s, uint32_t now,
                                   uint32_t accepted_bytes) {
    return tt_read_admitted_sized(s, now, accepted_bytes, 16);
}

/* Call only AFTER a bounded parser validates exact scalar/error reply shape.
 * No external buffer is retained. Deadline wins at the exact timeout tick.
 * Replies to other IDs and late/duplicate replies never change result storage.
 */
static inline int tt_read_reply(struct tt_read_lifecycle *s, uint32_t now,
                               uint32_t id, int32_t error, uint32_t value) {
    tt_read_poll(s, now);
    if (s->phase != TT_READ_INFLIGHT || id != s->request_id || error > 0)
        return 0;
    s->error = error;
    s->value_bits = error < 0 ? 0 : value;
    s->phase = TT_READ_COMPLETE;
    return 1;
}
#endif
