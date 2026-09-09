/* Bind a phase-3 cancellation handoff to the existing bounded flush attempt.
 * Caller reacquires the common guard, validates task context and supplies a
 * current epoch/clock/budget. No MMIO, release, or scheduling occurs here.
 */
#ifndef TT_METADATA_CANCEL_ADMISSION_H
#define TT_METADATA_CANCEL_ADMISSION_H
#include "tt-metadata-completion-decision.h"
#include "tt-reader-owned-flush.h"
static inline int tt_metadata_cancel_begin(uintptr_t context,uint32_t reason,
        uint32_t event_serial,uint32_t event_epoch,
        const struct tt_metadata_publication *pub,
        const struct tt_metadata_prime_observer *observer,
        struct tt_submission_state *sub,struct tt_reader_events *events,
        const struct tt_completion_bindings *binding,struct tt_owned_flush *attempt,
        uint32_t current_epoch,uint32_t now,uint32_t timeout,uint32_t steps) {
    if(context!=TT_USB_CONTEXT || reason!=TT_META_COMPLETION_CANCEL ||
        !pub || pub->armed || !observer) return 0;
    const struct tt_reader_event event={event_serial,event_epoch,3};
    struct tt_submission_token token;
    if(!tt_completion_resolve(sub,events,binding,&event,&token) ||
        token.epoch!=pub->generation || token.serial!=observer->owner.serial ||
        token.epoch!=observer->owner.epoch) return 0;
    /* A newer bus epoch may retire this old submission, but must never
     * retarget the attempt to whichever completion became active later. */
    return tt_owned_flush_begin(attempt,sub,1,token,current_epoch,now,timeout,steps);
}
#endif
