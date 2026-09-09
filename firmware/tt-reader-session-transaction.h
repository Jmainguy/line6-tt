/* Offline serialized transaction core; no USB dispatch or lock acquisition. */
#ifndef TT_READER_SESSION_TRANSACTION_H
#define TT_READER_SESSION_TRANSACTION_H
#include "tt-reader-session-wire.h"
#include "tt-read-policy-lifetime.h"
#include "tt-read-submit.h"

/* RDX1 is a request to publish only the current prepared ID. Exact cookie
 * and ID are checked before polling deadlines, touching the ring or following
 * frame pointers. Caller holds common exclusion across check AND submission.
 */
static inline int tt_session_read_submit(const struct tt_reader_session *session,
        struct tt_read_lifecycle *state, struct tt_frame_admission *owner,
        const uint8_t *data, size_t length, uint32_t now, int live,
        volatile uint32_t metadata[8], volatile uint8_t storage[512],
        const uint8_t frame[16], void (*barrier)(void)) {
    if (!session || !state || !data || length != 24 ||
        !tt_session_matches(session,data) || tt_prepare_le32(data+16)!=0x31584452u)
        return TT_SUBMIT_REJECTED;
    uint32_t id=tt_prepare_le32(data+20);
    if (id<0x80000000u || id==UINT32_MAX || id!=state->request_id)
        return TT_SUBMIT_REJECTED;
    return tt_read_submit_prepared(state,owner,now,live,metadata,storage,frame,barrier);
}

/* One caller-held exclusion interval must span this entire call. All state,
 * frame, input and id storage must be valid/disjoint; no pointers retained.
 * Session validation is deliberately BEFORE the idempotency-journal lookup:
 * even a previously valid receipt replay is forbidden after session closure.
 */
static inline int tt_session_read_prepare(const struct tt_reader_session *session,
        struct tt_host_read_transaction *journal, struct tt_read_lifecycle *state,
        uint8_t frame[16], const uint8_t *data, size_t length, uint32_t now,
        const struct tt_scalar_read_binding *policy, uint32_t count, uint32_t *id) {
    struct tt_host_prepare_body body;
    if (!journal || !state || !frame || !id ||
        !tt_session_prepare_decode(session,data,length,&body)) return TT_HOST_REJECTED;
    return tt_host_read_prepare(journal,state,frame,body.token,body.selector,
                               body.timeout,now,policy,count,id);
}

/* Trusted lifecycle hook, NOT a remotely authorized CLOSE command. Called
 * under the SAME exclusion used by prepare/submit/snapshots. Journal and
 * diagnostic high-water mark remain intact; there is no reopen/reset here.
 * Initial enumeration/model invalidation must not consume the first OPEN:
 * only an untouched UNBOUND/IDLE reader with no IDs or policy is preserved.
 * Under the session state machine UNBOUND means OPEN has never succeeded;
 * this is not a recovery rule for corrupted state or a runtime reinitializer.
 */
static inline void tt_session_read_close(struct tt_reader_session *session,
        struct tt_read_lifecycle *state, struct tt_scalar_read_binding *policy,
        uint32_t *count) {
    if (session->phase==TT_SESSION_UNBOUND && state->phase==TT_READ_IDLE &&
        !state->high_water_id && !state->request_id && !*count) return;
    tt_session_close(session);
    tt_read_policy_revoke(state,policy,count);
}
#endif
