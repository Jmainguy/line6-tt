/* Offline preparation transaction. Caller holds the shared reader exclusion
 * throughout and supplies disjoint valid state/output/internal policy storage.
 * Policy publication/revocation must use that same exclusion. No peer lookup,
 * transport write, stock callback or automatic reconnect occurs here.
 */
#ifndef TT_READ_PREPARE_POLICY_H
#define TT_READ_PREPARE_POLICY_H
#include "tt-read-lifecycle.h"
#include "tt-request-id-partition.h"
#include "tt-property-read-frame.h"

/* On rejection BOTH state and output are unchanged. On success the request ID
 * is burned and the exact encoded frame belongs to that prepared request.
 * A later revocation terminally disconnects it before submission can publish.
 * Do not rebuild/rebind the policy without an independently proved epoch.
 */
static inline int tt_read_prepare_policy(struct tt_read_lifecycle *state,
    uint8_t out[16], uint32_t now, uint32_t timeout,
    const struct tt_scalar_read_binding *policy, uint32_t count,
    uint32_t selector) {
    struct tt_read_lifecycle next = *state;
    uint32_t candidate_high = next.high_water_id, id;
    uint8_t frame[16];
    if (!tt_diagnostic_id_burn(&candidate_high, &id) ||
        !tt_read_prepare(&next, id, now, timeout) ||
        !tt_property_read_frame(frame, id, policy, count, selector)) return 0;
    for (unsigned i = 0; i < 16; ++i) out[i] = frame[i];
    *state = next;
    return 1;
}
#endif
