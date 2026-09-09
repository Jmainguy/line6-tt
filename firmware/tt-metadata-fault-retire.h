/* Final software retirement after fault drain and event reconciliation.
 * Caller holds the common guard and obtains FRESH two-direction controller
 * quiescence/exclusion immediately before this call. All records are trusted,
 * nonaliasing storage. Does not touch MMIO or choose the next queued event.
 */
#ifndef TT_METADATA_FAULT_RETIRE_H
#define TT_METADATA_FAULT_RETIRE_H
#include "tt-metadata-fault-reconcile.h"
#include "tt-metadata-transfer-finish.h"
struct tt_metadata_fault_archive {
    struct tt_metadata_out_fault diagnostic;
    struct tt_fault_event_receipt receipt;
};
struct tt_metadata_fault_retirement {
    struct tt_metadata_takeover *lease;
    struct tt_submission_state *sub;
    struct tt_reader_events *events;
    struct tt_completion_bindings *binding;
    struct tt_metadata_out_fault *fault;
    struct tt_metadata_fault_drain *drain;
    struct tt_fault_event_receipt *receipt;
    struct tt_submission_token *out_owner;
    struct tt_metadata_completion_status *status[2];
    struct tt_metadata_prime_observer *observer[2];
    const struct tt_metadata_publication *publication;
    struct tt_metadata_fault_archive *archive;
};
static inline int tt_metadata_fault_retire(struct tt_metadata_fault_retirement *r,
        uint32_t epoch,int freshly_quiescent) {
    if(!r || freshly_quiescent!=1 || epoch<2 || epoch==UINT32_MAX ||
       !r->lease || !r->sub || !r->events || !r->binding || !r->fault ||
       !r->drain || !r->receipt || !r->out_owner || !r->publication || !r->archive)
        return 0;
    if(r->lease->phase!=TT_TAKEOVER_FAILED || r->lease->epoch!=epoch ||
       r->sub->failed!=1 || r->events->failed!=1 || r->fault->latched!=1 ||
       r->fault->flush_attempted!=1 || r->drain->initialized!=1 || r->drain->failed ||
       r->receipt->epoch!=epoch || r->receipt->high_water>r->events->serial ||
       r->publication->armed || r->publication->generation!=epoch ||
       r->binding->event_serial[0] || r->binding->event_serial[1] ||
       r->events->head>=8 || r->events->count>8)return 0;
    for(unsigned d=0;d<2;++d) {
        struct tt_submission_slot slot=r->sub->slot[d];
        struct tt_flush_state f=r->drain->flush[d];
        if(!r->status[d] || !r->observer[d] || !slot.token.serial ||
           slot.token.serial==UINT32_MAX || slot.token.serial>r->sub->serial ||
           slot.token.epoch!=epoch || slot.phase<TT_SUBMISSION_PREPARED ||
           slot.phase>TT_SUBMISSION_DONE ||
           r->drain->owner[d].serial!=slot.token.serial || r->drain->owner[d].epoch!=epoch ||
           f.direction!=d || f.epoch!=epoch || f.issued!=1 || f.result!=TT_FLUSH_DONE)
            return 0;
        struct tt_metadata_completion_status *s=r->status[d];
        if(s->owner.serial || s->owner.epoch || s->original) {
            if(s->owner.serial!=slot.token.serial || s->owner.epoch!=epoch)return 0;
        }
        struct tt_metadata_prime_observer *o=r->observer[d];
        if(o->owner.serial!=slot.token.serial || o->owner.epoch!=epoch)return 0;
    }
    if(r->out_owner->serial!=r->sub->slot[0].token.serial || r->out_owner->epoch!=epoch ||
       r->fault->owner.serial!=r->out_owner->serial || r->fault->owner.epoch!=epoch)return 0;
    uint32_t previous=0;
    for(unsigned i=0;i<=r->events->count;++i) {
        struct tt_reader_event e=i?r->events->queue[(r->events->head+i-1)&7u]:r->events->active;
        if(!i && !e.serial) {if(e.epoch || e.code)return 0;continue;}
        if(!tt_fault_event_valid(e,r->events->serial) || e.serial<=previous ||
           (e.epoch==epoch && e.code<=3))return 0;
        previous=e.serial;
    }
    /* No fallible operation below. Retain the most recent diagnostic before
     * making scratch reusable. Never rewind submission/event/publication IDs. */
    r->archive->diagnostic=*r->fault;r->archive->receipt=*r->receipt;
    tt_metadata_finish_zero(r->sub->slot,sizeof r->sub->slot);
    for(unsigned d=0;d<2;++d) {
        tt_metadata_finish_zero(r->status[d],sizeof *r->status[d]);
        tt_metadata_finish_zero(r->observer[d],sizeof *r->observer[d]);
    }
    tt_metadata_finish_zero(r->out_owner,sizeof *r->out_owner);
    tt_metadata_finish_zero(r->fault,sizeof *r->fault);
    tt_metadata_finish_zero(r->drain,sizeof *r->drain);
    tt_metadata_finish_zero(r->receipt,sizeof *r->receipt);
    r->sub->failed=0;r->events->failed=0;
    tt_metadata_finish_zero(r->lease,sizeof *r->lease); /* stock exclusion last */
    return 1;
}
#endif
