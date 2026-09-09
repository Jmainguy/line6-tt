/* Offline fit/ordering probe, never called by the installed USB monitor.
 * Caller still supplies exclusive access, valid buffers, validated request
 * and live connection. This function does NOT acquire PRIMASK or kick work.
 */
#include "tt-frame-ring.h"
extern struct tt_frame_admission tt_probe_frame_state;
static void publication_barrier(void) {
    __asm__ volatile("dmb" ::: "memory");
}
int tt_probe_ring_submit(volatile uint32_t metadata[8],
                         volatile uint8_t storage[512], const uint8_t frame[16]) {
    return tt_frame_ring_submit(&tt_probe_frame_state, metadata, storage,
                                frame, publication_barrier);
}
