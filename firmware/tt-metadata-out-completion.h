/* OUT status completion publication, under the common IRQ/task guard.
 * Attribution is an external obligation: a bare ENDPTCOMPLETE bit cannot
 * supply it. Capture the original token before any stock dTD mutation.
 * Caller owns acknowledgement and wake, including on publication failure.
 * No acknowledgement, descriptor writes, retirement or lease release here.
 */
#ifndef TT_METADATA_OUT_COMPLETION_H
#define TT_METADATA_OUT_COMPLETION_H
#include "tt-metadata-completion-status.h"
#include "tt-metadata-takeover.h"
#include "tt-reader-completion.h"
static inline int tt_metadata_out_completion_publish(
        const struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *bindings,
        struct tt_metadata_completion_status *status,
        struct tt_submission_token saved_owner,uint32_t original,int attributed) {
    if(!lease || lease->phase!=TT_TAKEOVER_CUSTOM || lease->epoch!=saved_owner.epoch ||
       !events || !bindings || attributed!=1 || bindings->event_serial[0] ||
       !tt_events_valid(events)) return 0;
    if(!tt_metadata_status_capture_direction(status,sub,saved_owner,original,attributed,0)) return 0;
    /* Even an error token must publish work for cancellation. A full queue
     * latches the existing sticky failure and retains the captured status. */
    return tt_completion_publish(sub,events,bindings,0);
}
#endif
