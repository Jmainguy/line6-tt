/* Offline policy revocation, not installed. Serialize with frame encoding,
 * preparation, submission, replies and stock lifetime hooks. Invoke BEFORE
 * teardown/model replacement, not at the end of a stock frame.
 */
#ifndef TT_READ_POLICY_LIFETIME_H
#define TT_READ_POLICY_LIFETIME_H
#include "tt-read-lifecycle.h"
#include "tt-property-read-frame.h"

/* count is the published policy size, not an allocation size. Storage must
 * hold count records when count <=16. Corrupt counts are never followed.
 * This does not dereference/free stock objects or cancel a remote request.
 * No automatic re-enable: rebuilding bindings needs a separately proven
 * epoch and must preserve burned request IDs and reject stale completions.
 */
static inline void tt_read_policy_revoke(struct tt_read_lifecycle *read,
    struct tt_scalar_read_binding *policy, uint32_t *count) {
    uint32_t prior = *count;
    *count = 0;
    tt_read_disconnect(read);
    if (!policy || prior > 16) return;
    for (uint32_t i = 0; i < prior; ++i) {
        policy[i].enabled_scalar = 0;
        policy[i].object_handle = 0;
        policy[i].wire_property_id = 0;
    }
}
#endif
