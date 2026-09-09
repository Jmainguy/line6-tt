/* Consume IN software work only after OUT status has an owner. Common guard
 * and private nonaliasing records required. Both DMA owners remain reserved.
 * The caller must already have admitted/primed the exact metadata status stage;
 * this helper neither supplies that permission nor acknowledges hardware.
 */
#ifndef TT_METADATA_STATUS_HANDOFF_H
#define TT_METADATA_STATUS_HANDOFF_H
#include "tt-metadata-out-completion.h"
static inline int tt_metadata_status_handoff(
        const struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        struct tt_reader_event *in_event,struct tt_submission_token saved_in,
        struct tt_submission_token saved_out,
        const struct tt_metadata_completion_status *in_status,uint32_t epoch) {
    if(!lease || lease->phase!=TT_TAKEOVER_CUSTOM || lease->epoch!=epoch ||
       saved_in.epoch!=epoch || saved_out.epoch!=epoch ||
       saved_in.serial>=saved_out.serial || !in_event || in_event->code!=3 ||
       !tt_metadata_status_success(in_status,saved_in)) return 0;
    struct tt_submission_token resolved;
    if(!tt_completion_resolve(sub,events,binding,in_event,&resolved) ||
       resolved.serial!=saved_in.serial || resolved.epoch!=saved_in.epoch) return 0;
    const struct tt_submission_slot *out=&sub->slot[0];
    if((out->phase!=TT_SUBMISSION_ARMED && out->phase!=TT_SUBMISSION_DONE) ||
       out->token.serial!=saved_out.serial || out->token.epoch!=saved_out.epoch)
        return 0;
    if(!tt_events_retire(events,in_event)) return 0;
    binding->event_serial[1]=0;
    return 1;
}
#endif
