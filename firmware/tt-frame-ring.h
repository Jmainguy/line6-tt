/* Offline fixed-ring prototype, NOT installed. Caller supplies coherent valid
 * objects, a disjoint 16-byte validated frame, established ID/result ownership,
 * live connection and ONE serialized interval covering begin through end.
 * No stock producer/consumer/reset may run concurrently. This header neither
 * obtains that exclusion nor authorizes a DSP command from its byte contents.
 */
#ifndef TT_FRAME_RING_H
#define TT_FRAME_RING_H
#include "tt-frame-admission.h"

enum tt_frame_ring_result { TT_RING_INVALID = -1, TT_RING_BUSY = 0,
                            TT_RING_ACCEPTED = 16 };

/* The model-load frame is the only admitted variable-size user.  Keep the
 * ceiling below the physical ring capacity so stock always retains a
 * well-defined free-space test and reject zero/oversized input before taking
 * ownership.  Success returns the published byte count. */
static inline int tt_frame_ring_submit_bounded(struct tt_frame_admission *owner,
    volatile uint32_t metadata[8], volatile uint8_t storage[512],
    const uint8_t *frame, uint32_t length, void (*barrier)(void)) {
    if (!owner || !metadata || !storage || !frame || !length || length > 408)
        return TT_RING_INVALID;
    if (!tt_frame_custom_begin(owner)) return TT_RING_BUSY;
    uint32_t read = metadata[2], write = metadata[3];
    uint32_t dispatched = metadata[4], released = metadata[5];
    uint32_t accounted = metadata[6], published = metadata[7];
    uint32_t occupied = accounted - released;
    uint32_t queued = published - dispatched;
    uint32_t inflight = dispatched - released;
    if (!barrier || metadata[0] != 0x10008a0cu || metadata[1] != 512 ||
        read >= 512 || write >= 512 || accounted != published ||
        occupied > 512 || queued > occupied || inflight != occupied - queued ||
        read != (dispatched & 511u) || write != (accounted & 511u)) {
        owner->poisoned = 1;
        tt_frame_custom_end(owner, 0);
        return TT_RING_INVALID;
    }
    if (occupied > 512u - length) {
        tt_frame_custom_end(owner, 0);
        return TT_RING_BUSY;
    }
    for (uint32_t i = 0; i < length; ++i)
        storage[(write + i) & 511u] = frame[i];
    metadata[3] = (write + length) & 511u;
    metadata[6] = accounted + length;
    barrier();
    metadata[7] = accounted + length;
    tt_frame_custom_end_sized(owner, length, length);
    return (int)length;
}

/* barrier must enforce target publication ordering; it must not wait, schedule,
 * mutate these objects or fail. Host tests observe ordering only. No runtime
 * pointer is obtained by following metadata[0]. All buffers are supplied.
 */
static inline int tt_frame_ring_submit(struct tt_frame_admission *owner,
    volatile uint32_t metadata[8], volatile uint8_t storage[512],
    const uint8_t frame[16], void (*barrier)(void)) {
    /* Preserve the original fixed-frame admission contract. */
    if (!owner || !metadata || !storage || !frame) return TT_RING_BUSY;
    int result = tt_frame_ring_submit_bounded(owner, metadata, storage, frame,
                                               16, barrier);
    return result == 16 ? TT_RING_ACCEPTED : result;
}
#endif
