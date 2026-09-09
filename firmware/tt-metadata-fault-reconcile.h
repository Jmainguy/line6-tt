/* Guarded bridge from verified containment drain to software reconciliation.
 * Producer exclusion remains external. Fresh controller reads may veto, never
 * independently prove exclusion. No failure clearing or descriptor release.
 */
#ifndef TT_METADATA_FAULT_RECONCILE_H
#define TT_METADATA_FAULT_RECONCILE_H
#include "tt-metadata-fault-drain.h"
#include "tt-metadata-fault-events.h"
#include "tt-metadata-finish-controller.h"
static inline int tt_metadata_fault_reconcile(const struct tt_metadata_fault_drain *drain,
        const struct tt_metadata_takeover *lease,const struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        struct tt_fault_event_receipt *receipt,const struct tt_setup_epoch *epoch,
        uint32_t expected,int producers_excluded,uint32_t stock_writers,
        const struct tt_cancel_io *ops,void *io) {
    if(!drain || !lease || !sub || !epoch || drain->initialized!=1 || drain->failed ||
       lease->phase!=TT_TAKEOVER_FAILED || lease->epoch!=expected || sub->failed!=1)
        return 0;
    for(unsigned d=0;d<2;++d) {
        const struct tt_flush_state *f=&drain->flush[d];
        if(f->result!=TT_FLUSH_DONE || f->issued!=1 || f->direction!=d || f->epoch!=expected ||
           sub->slot[d].phase<TT_SUBMISSION_PREPARED || sub->slot[d].phase>TT_SUBMISSION_DONE ||
           sub->slot[d].token.serial!=drain->owner[d].serial ||
           sub->slot[d].token.epoch!=drain->owner[d].epoch || drain->owner[d].epoch!=expected)
            return 0;
    }
    if(!tt_metadata_finish_controller_idle(ops,io,epoch,expected,producers_excluded,stock_writers,0))
        return 0;
    return tt_metadata_fault_events(events,binding,expected,1,receipt);
}
#endif
