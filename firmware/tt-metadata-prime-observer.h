/* Offline post-prime observer, UM10430 23.10.8.2. No writes or polling loops.
 * Caller holds common lifecycle guard and owns an ARMED IN submission, must
 * invoke immediately after prime, then schedule bounded follow-up steps.
 * Trusted read/clock callbacks must themselves be bounded. Observations are
 * not atomic: SETUP/completion after the last read remains a lifecycle event.
 * No result releases ownership or authorizes descriptor reuse/re-prime.
 */
#ifndef TT_METADATA_PRIME_OBSERVER_H
#define TT_METADATA_PRIME_OBSERVER_H
#include "tt-reader-submission.h"
#include "tt-reader-cancel-io.h"
enum tt_metadata_prime_result {
    TT_META_PRIME_WAIT, TT_META_PRIME_ACTIVE, TT_META_PRIME_COMPLETION,
    TT_META_PRIME_CANCEL, TT_META_PRIME_FAILED
};
struct tt_metadata_prime_observer {
    struct tt_submission_token owner;
    uint32_t started, timeout, remaining;
    enum tt_metadata_prime_result result;
};
/* Initialize private storage once for a new armed submission. This helper
 * does not issue PRIME or reset/reuse an observer for an existing transfer. */
static inline int tt_metadata_prime_observer_begin_direction(struct tt_metadata_prime_observer *s,
        struct tt_submission_state *sub, struct tt_submission_token token,
        uint32_t now, uint32_t timeout, uint32_t steps,unsigned direction) {
    if (!s || direction>1 || s->owner.serial || s->owner.epoch || s->started || s->timeout ||
        s->remaining || s->result || !timeout || timeout>=0x80000000u || !steps ||
        !tt_submission_valid(sub) || sub->slot[direction].phase!=TT_SUBMISSION_ARMED ||
        sub->slot[direction].token.serial!=token.serial || sub->slot[direction].token.epoch!=token.epoch)
        return 0;
    *s=(struct tt_metadata_prime_observer){token,now,timeout,steps,TT_META_PRIME_WAIT};
    return 1;
}
static inline enum tt_metadata_prime_result tt_metadata_prime_observer_step_direction(
        struct tt_metadata_prime_observer *s, struct tt_submission_state *sub,
        uint32_t epoch, const struct tt_cancel_io *io, void *context,unsigned direction) {
    if (!s || direction>1) return TT_META_PRIME_FAILED;
    if (s->result!=TT_META_PRIME_WAIT) {
        if ((unsigned)s->result>TT_META_PRIME_FAILED) s->result=TT_META_PRIME_FAILED;
        return s->result; /* historical result, never a fresh hardware guarantee */
    }
    if (!io || !io->read32 || !io->now || !s->timeout || s->timeout>=0x80000000u ||
        !s->remaining || !tt_submission_valid(sub) ||
        sub->slot[direction].phase!=TT_SUBMISSION_ARMED ||
        sub->slot[direction].token.serial!=s->owner.serial ||
        sub->slot[direction].token.epoch!=s->owner.epoch) goto fail;
    if (epoch!=s->owner.epoch) { s->result=TT_META_PRIME_CANCEL; return s->result; }
    if ((uint32_t)(io->now(context)-s->started)>=s->timeout) goto fail;
    --s->remaining;
    /* First read must be SETUP, immediately after the caller's PRIME write. */
    uint32_t setup=io->read32(context,0x400061acu);
    if (setup&1u) { s->result=TT_META_PRIME_CANCEL; return s->result; }
    uint32_t prime=io->read32(context,0x400061b0u);
    uint32_t active=io->read32(context,0x400061b8u);
    uint32_t complete=io->read32(context,0x400061bcu);
    setup=io->read32(context,0x400061acu);
    if ((uint32_t)(io->now(context)-s->started)>=s->timeout) goto fail;
    if (setup&1u) s->result=TT_META_PRIME_CANCEL;
    else if (prime&(1u<<(16u*direction))) {
        if (!s->remaining) goto fail;
    } else if (complete&(1u<<(16u*direction))) {
        /* Fast completion requires the existing attribution/retirement path;
         * its untagged bit alone cannot prove this transfer completed. */
        s->result=TT_META_PRIME_COMPLETION;
    } else if (active&(1u<<(16u*direction))) s->result=TT_META_PRIME_ACTIVE;
    else goto fail;
    return s->result;
fail:
    s->result=TT_META_PRIME_FAILED;
    return s->result;
}
/* Preserve the original IN-only entry points and their constant direction. */
static inline int tt_metadata_prime_observer_begin(struct tt_metadata_prime_observer *s,
        struct tt_submission_state *sub,struct tt_submission_token token,
        uint32_t now,uint32_t timeout,uint32_t steps) {
    return tt_metadata_prime_observer_begin_direction(s,sub,token,now,timeout,steps,1);
}
static inline enum tt_metadata_prime_result tt_metadata_prime_observer_step(
        struct tt_metadata_prime_observer *s,struct tt_submission_state *sub,
        uint32_t epoch,const struct tt_cancel_io *io,void *context) {
    return tt_metadata_prime_observer_step_direction(s,sub,epoch,io,context,1);
}
#endif
