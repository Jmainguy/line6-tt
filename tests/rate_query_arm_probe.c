/* Installed only in the dedicated read-only sample-rate query profile.
 * The sole admitted request is operation 0x20, selector 3.  It uses the same
 * diagnostic ID partition, reply interception, connection epoch checks and
 * frame-owner exclusion as the live-proven Phase 8 reader.
 */
#include <stdint.h>
#include "tt-frame-ring.h"
#include "tt-read-lifecycle.h"
#include "tt-reader-critical.h"
#include "tt-request-id-partition.h"

extern struct tt_read_lifecycle tt_probe_state;
extern struct tt_frame_admission tt_probe_frame_state;
extern void tt_stock_reader_kick(uintptr_t stream, uint32_t force_threshold);

__attribute__((section(".prepared_frame")))
static uint8_t tt_probe_prepared_frame[12];

static void barrier(void) { __asm__ volatile("dmb" ::: "memory"); }

int tt_probe_policy_prepare(uint32_t token, uint32_t timeout, uint32_t selector,
                            uint32_t *internal_id) {
    (void)token;
#ifdef TT_SYSTEM_PROFILE
#ifdef TT_PBEN_PROFILE
    static const uint8_t queries[4] = {4, 5, 6, 7};
#else
    static const uint8_t queries[4] = {3, 1, 2, 12};
#endif
    if (!internal_id || selector >= 4) return 0;
#else
    if (!internal_id || selector != 0) return 0;
#endif
    uint32_t mask = tt_reader_enter();
    struct tt_read_lifecycle next = tt_probe_state;
    uint32_t candidate_high = next.high_water_id, id = 0;
    uint8_t frame[12];
    int valid = tt_diagnostic_id_burn(&candidate_high, &id) &&
        tt_read_prepare(&next, id, tt_reader_now(), timeout);
    if (valid) {
#ifdef TT_SYSTEM_PROFILE
        const uint32_t words[3] = {0x20000001u, id, queries[selector]};
#else
        const uint32_t words[3] = {0x20000001u, id, 3u};
#endif
        for (uint32_t i = 0; i < 3; ++i)
            for (uint32_t j = 0; j < 4; ++j)
                frame[i * 4 + j] = (uint8_t)(words[i] >> (j * 8));
        for (uint32_t i = 0; i < 12; ++i) tt_probe_prepared_frame[i] = frame[i];
        tt_probe_state = next;
        *internal_id = id;
    }
    tt_reader_leave(mask);
    return valid;
}

void tt_probe_policy_revoke(void) {
    uint32_t mask = tt_reader_enter();
    tt_read_disconnect(&tt_probe_state);
    tt_reader_leave(mask);
}

int tt_probe_submit_and_kick(void) {
    uint32_t mask = tt_reader_enter();
    uint32_t now = tt_reader_now();
    int live = *(const volatile uint32_t *)(uintptr_t)0x10003f74u == 0x10003f7cu &&
        *(const volatile uint32_t *)(uintptr_t)0x10004138u == 3u;
    volatile uint32_t *meta = (volatile uint32_t *)(uintptr_t)0x10003fccu;
    volatile uint8_t *storage = (volatile uint8_t *)(uintptr_t)0x10008a0cu;
    int result;
    if (!live) {
        tt_read_disconnect(&tt_probe_state);
        result = TT_RING_INVALID;
    } else {
        result = tt_frame_ring_submit_bounded(&tt_probe_frame_state, meta,
            storage, tt_probe_prepared_frame, 12, barrier);
        if (result == 12) {
            if (!tt_read_admitted_sized(&tt_probe_state, now, 12, 12)) {
                tt_probe_frame_state.poisoned = 1;
                result = TT_RING_INVALID;
            }
        } else if (result == TT_RING_INVALID) {
            tt_probe_state.phase = TT_READ_SEND_FAILED;
            tt_probe_state.error = 0;
            tt_probe_state.value_bits = 0;
        }
    }
    tt_reader_leave(mask);
    if (result != 12) return result;

    mask = tt_reader_enter();
    if (*(const volatile uint32_t *)(uintptr_t)0x10003f74u == 0x10003f7cu &&
        *(const volatile uint32_t *)(uintptr_t)0x10004138u == 3u) {
        tt_stock_reader_kick(0x10003f7cu, 0);
    } else {
        tt_read_disconnect(&tt_probe_state);
    }
    tt_reader_leave(mask);
    return 12;
}
