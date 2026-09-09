/* Offline adapter logic. Caller must hold the SAME serialized interval for
 * this entire function, reply dispatch, lifecycle changes, ring access and
 * connection invalidation. It must establish ID exclusion and validate the
 * exact read command/object/property before supplying the frame. Not a USB API.
 */
#ifndef TT_READ_SUBMIT_H
#define TT_READ_SUBMIT_H
#include "tt-read-lifecycle.h"
#include "tt-frame-ring.h"

enum tt_read_submit_result { TT_SUBMIT_REJECTED = -2, TT_SUBMIT_FAILED = -1,
                            TT_SUBMIT_BUSY = 0, TT_SUBMIT_PUBLISHED = 16 };

/* A PUBLISHED result requires a kick AFTER the caller leaves serialization.
 * BUSY means no bytes published and leaves PREPARED available for a later
 * bounded retry until its original deadline. Never burn another ID merely to
 * retry BUSY, and never retry a PUBLISHED request because its reply is slow.
 */
static inline int tt_read_submit_prepared(struct tt_read_lifecycle *read,
    struct tt_frame_admission *owner, uint32_t now, int connection_live,
    volatile uint32_t metadata[8], volatile uint8_t storage[512],
    const uint8_t frame[16], void (*barrier)(void)) {
    if (!connection_live) {
        tt_read_disconnect(read);
        return TT_SUBMIT_REJECTED;
    }
    tt_read_poll(read, now);
    if (read->phase != TT_READ_PREPARED) return TT_SUBMIT_REJECTED;
    uint32_t id = (uint32_t)frame[4] | (uint32_t)frame[5] << 8 |
                  (uint32_t)frame[6] << 16 | (uint32_t)frame[7] << 24;
    if (id != read->request_id || id < 0x80000000u || id == UINT32_MAX)
        return TT_SUBMIT_REJECTED;
    int result = tt_frame_ring_submit(owner, metadata, storage, frame, barrier);
    if (result == TT_RING_BUSY) return TT_SUBMIT_BUSY;
    if (result != TT_RING_ACCEPTED) {
        read->phase = TT_READ_SEND_FAILED;
        read->error = 0;
        read->value_bits = 0;
        return TT_SUBMIT_FAILED;
    }
    /* No callbacks, clocks or scheduling between publication and this update.
     * The same sampled now was checked above; serialization is mandatory.
     */
    if (!tt_read_admitted(read, now, 16)) {
        owner->poisoned = 1;
        read->phase = TT_READ_SEND_FAILED;
        return TT_SUBMIT_FAILED;
    }
    return TT_SUBMIT_PUBLISHED;
}
#endif
