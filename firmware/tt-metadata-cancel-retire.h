/* Cancellation terminal policy, not a hardware quiescence detector.
 * Caller holds the common lifecycle guard and separately proves exclusion,
 * descriptor attribution and fresh no-reprime/pending-bit quiescence.
 * Saved event identity must come from the original handoff, not be reacquired.
 * Retain attempt storage after success; reuse needs separate initialization.
 */
#ifndef TT_METADATA_CANCEL_RETIRE_H
#define TT_METADATA_CANCEL_RETIRE_H
#include "tt-metadata-cancel-admission.h"
static inline int tt_metadata_cancel_retire(uintptr_t context,uint32_t status,
        uint32_t event_serial,uint32_t event_epoch,
        const struct tt_metadata_publication *pub,
        const struct tt_metadata_prime_observer *observer,
        struct tt_submission_state *sub,struct tt_reader_events *events,
        struct tt_completion_bindings *binding,const struct tt_owned_flush *attempt,
        uint32_t current_epoch,int independently_quiescent) {
    if(context!=TT_USB_CONTEXT || status!=TT_FLUSH_DONE ||
        independently_quiescent!=1 || !pub || pub->armed || !observer || !attempt ||
        current_epoch<2 || current_epoch==UINT32_MAX ||
        attempt->flush.epoch!=current_epoch || attempt->flush.direction!=1 ||
        attempt->flush.result!=TT_FLUSH_DONE || attempt->flush.issued!=1 ||
        !attempt->flush.timeout || attempt->flush.timeout>=0x80000000u) return 0;
    struct tt_reader_event event={event_serial,event_epoch,3};
    struct tt_submission_token token;
    if(!tt_completion_resolve(sub,events,binding,&event,&token) ||
        token.epoch!=pub->generation || token.serial!=observer->owner.serial ||
        token.epoch!=observer->owner.epoch || token.serial!=attempt->owner.serial ||
        token.epoch!=attempt->owner.epoch || current_epoch<token.epoch) return 0;
    return tt_completion_retire(sub,events,binding,&event,independently_quiescent);
}
#endif
