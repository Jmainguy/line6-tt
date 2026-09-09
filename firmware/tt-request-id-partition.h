/* Offline policy experiment, NOT linked into firmware.
 * No locking, list collision checks or DSP compatibility is supplied here.
 * A future stock hook must execute under the original context lock and
 * retain its existing pending/callback collision checks. A clean shared
 * epoch and exclusion across ALL ID producers are prerequisites.
 */
#ifndef TT_REQUEST_ID_PARTITION_H
#define TT_REQUEST_ID_PARTITION_H
#include <stdint.h>

/* Propose stock IDs 1..0x7fffffff. Normalize and advance in constant time,
 * instead of rejecting each member of the other half of the number space.
 * This is ONE candidate step, not an allocator or a reservation.
 */
static inline uint32_t tt_stock_id_candidate(uint32_t *counter) {
    uint32_t id = *counter;
    if (id == 0 || id > UINT32_C(0x7fffffff)) id = 1;
    *counter = id == UINT32_C(0x7fffffff) ? 1 : id + 1;
    return id;
}

/* Proposed diagnostic IDs 0x80000000..0xfffffffe, monotonically burned.
 * Zero high-water means unused within a separately established clean epoch.
 * Exhaustion/invalid state fails without mutating either argument. Never
 * reset high-water after timeout, failed admission or disconnect.
 */
static inline int tt_diagnostic_id_burn(uint32_t *high_water, uint32_t *out) {
    uint32_t previous = *high_water;
    if (previous != 0 && (previous < UINT32_C(0x80000000) ||
                         previous >= UINT32_C(0xfffffffe))) return 0;
    uint32_t id = previous == 0 ? UINT32_C(0x80000000) : previous + 1;
    *high_water = id;
    *out = id;
    return 1;
}
#endif
