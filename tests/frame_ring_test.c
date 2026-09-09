#include <assert.h>
#include <string.h>
#include "tt-frame-ring.h"

static uint32_t *observed;
static uint32_t prior;
static unsigned barriers;
static void barrier(void) {
    ++barriers;
    assert(observed[6] == prior + 16);
    assert(observed[7] == prior); /* publication must follow this callback */
}

int main(void) {
    uint8_t bytes[512], before[512], frame[16];
    for (unsigned i = 0; i < 16; ++i) frame[i] = (uint8_t)(i + 1);
    /* Every cursor, each occupancy, and a counter epoch crossing UINT32_MAX.
     * Half occupied bytes are dispatched but still unreleased: not free space.
     */
    for (unsigned epoch = 0; epoch < 2; ++epoch)
    for (unsigned cursor = 0; cursor < 512; ++cursor)
    for (unsigned used = 0; used <= 512; ++used) {
        struct tt_frame_admission owner = {0};
        uint32_t count = (epoch ? 0xfffffe00u : 0x400u) + cursor;
        uint32_t released = count - used, dispatched = released + used / 2;
        uint32_t meta[8] = {0x10008a0c,512,dispatched & 511u,cursor,
                            dispatched,released,count,count}, old[8];
        memcpy(old, meta, sizeof old);
        memset(bytes, 0xa5, sizeof bytes);
        memcpy(before, bytes, sizeof bytes);
        observed = meta; prior = count; barriers = 0;
        int result = tt_frame_ring_submit(&owner, meta, bytes, frame, barrier);
        assert(!owner.custom_active && !owner.poisoned);
        if (used > 496) {
            assert(result == TT_RING_BUSY && barriers == 0);
            assert(memcmp(meta, old, sizeof old) == 0);
            assert(memcmp(bytes, before, sizeof bytes) == 0);
        } else {
            assert(result == 16 && barriers == 1);
            assert(meta[3] == ((cursor + 16) & 511u));
            assert(meta[6] == count + 16 && meta[7] == count + 16);
            for (unsigned i = 0; i < 512; ++i) {
                unsigned offset = (i - cursor) & 511u;
                assert(bytes[i] == (offset < 16 ? frame[offset] : 0xa5));
            }
            for (unsigned i = 0; i < 8; ++i)
                if (i != 3 && i != 6 && i != 7) assert(meta[i] == old[i]);
        }
    }
    for (unsigned bad = 0; bad < 8; ++bad) {
        struct tt_frame_admission owner = {0};
        uint32_t meta[8] = {0x10008a0c,512,0,0,0,0,0,0}, old[8];
        meta[bad] ^= 1;
        memcpy(old, meta, sizeof old);
        memset(bytes, 0xa5, sizeof bytes);
        memcpy(before, bytes, sizeof bytes);
        barriers = 0;
        assert(tt_frame_ring_submit(&owner, meta, bytes, frame, barrier) == -1);
        assert(owner.poisoned && !owner.custom_active && barriers == 0);
        assert(!memcmp(meta, old, sizeof old) && !memcmp(bytes, before, sizeof bytes));
    }
    /* With stock active, do not even access the supplied ring/frame pointers. */
    struct tt_frame_admission owner = {1,0,0};
    assert(tt_frame_ring_submit(&owner, 0, 0, 0, 0) == 0);
    assert(owner.stock_active == 1 && !owner.poisoned);
    return 0;
}
