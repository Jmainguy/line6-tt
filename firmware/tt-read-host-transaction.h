/* Offline host transaction journal; all calls share reader exclusion.
 * Single owner/session, monotonic nonzero tokens, no wrap/reset/reconnect.
 * Latest accepted operation only. Previous tokens are rejected, not replayed.
 */
#ifndef TT_READ_HOST_TRANSACTION_H
#define TT_READ_HOST_TRANSACTION_H
#include "tt-read-prepare-policy.h"
struct tt_host_read_transaction {
    uint32_t token, selector, timeout, request_id;
};
enum tt_host_prepare_result { TT_HOST_REJECTED=0, TT_HOST_PREPARED=1, TT_HOST_REPLAY=2 };

static inline int tt_host_read_prepare(struct tt_host_read_transaction *journal,
    struct tt_read_lifecycle *state, uint8_t frame[16], uint32_t token,
    uint32_t selector, uint32_t timeout, uint32_t now,
    const struct tt_scalar_read_binding *policy, uint32_t count, uint32_t *id) {
    if (!token || token < journal->token) return TT_HOST_REJECTED;
    if (token == journal->token) {
        if (selector != journal->selector || timeout != journal->timeout ||
            journal->request_id != state->request_id ||
            journal->request_id < 0x80000000u || journal->request_id == UINT32_MAX)
            return TT_HOST_REJECTED;
        *id = journal->request_id;
        return TT_HOST_REPLAY;
    }
    if (!tt_read_prepare_policy(state,frame,now,timeout,policy,count,selector))
        return TT_HOST_REJECTED;
    journal->token=token;
    journal->selector=selector;
    journal->timeout=timeout;
    journal->request_id=state->request_id;
    *id=state->request_id;
    return TT_HOST_PREPARED;
}
#endif
