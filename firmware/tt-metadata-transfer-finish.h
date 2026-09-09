/* Successful control transfer retirement. Trusted nonaliasing records under
 * one common guard; caller separately proves BOTH directions quiescent,
 * pending bits handled, producers excluded and no cancellation work active.
 * No hardware reads, acknowledgement or proof acquisition happens here.
 */
#ifndef TT_METADATA_TRANSFER_FINISH_H
#define TT_METADATA_TRANSFER_FINISH_H
#include "tt-metadata-status-handoff.h"
#include "tt-metadata-prime-observer.h"
#include "tt-metadata-publication.h"
static inline void tt_metadata_finish_zero(void *p,unsigned n) {
    volatile unsigned char *b=p;
    for(unsigned i=0;i<n;++i)b[i]=0;
}
static inline int tt_metadata_transfer_finish(
        struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        struct tt_reader_event *out_event,struct tt_submission_token saved_in,
        struct tt_submission_token *out_owner,
        struct tt_metadata_completion_status *in_status,
        struct tt_metadata_completion_status *out_status,
        struct tt_metadata_prime_observer *in_observer,
        struct tt_metadata_prime_observer *out_observer,
        const struct tt_metadata_publication *pub,uint32_t epoch,int quiescent) {
    if(quiescent!=1 || !lease || lease->phase!=TT_TAKEOVER_CUSTOM ||
       lease->epoch!=epoch || !pub || pub->armed || pub->generation!=epoch ||
       !binding || binding->event_serial[1] || !out_event || out_event->code!=2 ||
       !out_owner || !in_observer || !out_observer || saved_in.epoch!=epoch ||
       (unsigned)in_observer->result>TT_META_PRIME_COMPLETION ||
       (unsigned)out_observer->result>TT_META_PRIME_COMPLETION ||
       out_owner->epoch!=epoch || saved_in.serial>=out_owner->serial ||
       !tt_metadata_status_success(in_status,saved_in) ||
       !tt_metadata_status_success(out_status,*out_owner)) return 0;
    struct tt_submission_token resolved;
    if(!tt_completion_resolve(sub,events,binding,out_event,&resolved) ||
       resolved.serial!=out_owner->serial || resolved.epoch!=out_owner->epoch ||
       sub->slot[1].phase!=TT_SUBMISSION_DONE ||
       sub->slot[1].token.serial!=saved_in.serial ||
       sub->slot[1].token.epoch!=saved_in.epoch ||
       in_observer->owner.serial!=saved_in.serial || in_observer->owner.epoch!=epoch ||
       out_observer->owner.serial!=out_owner->serial || out_observer->owner.epoch!=epoch)
        return 0;
    /* All fallible validation precedes mutation. Keep global serials, queued
     * events and publication high-water intact. Release stock exclusion last. */
    tt_metadata_finish_zero(sub->slot,sizeof sub->slot);
    tt_metadata_finish_zero(&events->active,sizeof events->active);
    tt_metadata_finish_zero(out_event,sizeof *out_event);
    binding->event_serial[0]=0;
    tt_metadata_finish_zero(in_status,sizeof *in_status);
    tt_metadata_finish_zero(out_status,sizeof *out_status);
    tt_metadata_finish_zero(in_observer,sizeof *in_observer);
    tt_metadata_finish_zero(out_observer,sizeof *out_observer);
    tt_metadata_finish_zero(out_owner,sizeof *out_owner);
    tt_metadata_finish_zero(lease,sizeof *lease);
    return 1;
}
#endif
