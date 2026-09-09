/* Offline task decision, NOT the stock vendor callback ABI. Common IRQ/task
 * exclusion and a legitimately attributed/claimed completion are required.
 * Original dTD status must have been captured before stock IRQ mutation.
 * COMPLETE can map to stock phase-3 result 1. CANCEL must bypass fallback via
 * lifecycle handling; returning its numeric value to stock is UNSAFE.
 * No acknowledgement, retirement, descriptor release or MMIO is done here.
 * Existing completion validators may poison malformed submission/event state.
 */
#ifndef TT_METADATA_COMPLETION_DECISION_H
#define TT_METADATA_COMPLETION_DECISION_H
#include "tt-metadata-task-accounting.h"
#include "tt-reader-completion.h"
#include "tt-metadata-completion-status.h"
enum tt_metadata_completion_decision {
    TT_META_COMPLETION_LEGACY, TT_META_COMPLETION_COMPLETE,
    TT_META_COMPLETION_CANCEL
};
static inline enum tt_metadata_completion_decision tt_metadata_completion_decide(
        uintptr_t context,uint32_t setup0,uint32_t setup1,uint32_t phase,
        const struct tt_metadata_publication *pub,
        const struct tt_setup_capture *capture,const struct tt_setup_epoch *epoch,
        uint32_t pending,struct tt_submission_state *sub,
        struct tt_reader_events *events,const struct tt_completion_bindings *binding,
        const struct tt_reader_event *event,
        const struct tt_metadata_prime_observer *observer,
        const struct tt_metadata_task_fields *fields,
        const struct tt_metadata_completion_status *status) {
    if (((setup0>>8)&255u)!=0x69u || setup0>>16!=0x2au)
        return TT_META_COMPLETION_LEGACY;
    /* This function belongs only at the completion boundary. A claimed
     * malformed request must not become stock legacy fallback. */
    if (context!=TT_USB_CONTEXT || phase!=3 || setup0!=0x002a69c0u ||
        setup1!=(20u<<16) || !pub || !epoch || !observer || !fields ||
        !event || event->code!=3 || pub->armed ||
        !tt_setup_matches(epoch,pub->generation) ||
        !tt_setup_capture_matches(capture,epoch,pending,setup0,setup1) ||
        fields->cursor!=TT_USB_EP0_IN_BUFFER+20u || fields->remaining ||
        observer->result<TT_META_PRIME_WAIT || observer->result>TT_META_PRIME_COMPLETION)
        return TT_META_COMPLETION_CANCEL;
    struct tt_submission_token token;
    if (!tt_completion_resolve(sub,events,binding,event,&token) ||
        token.epoch!=pub->generation || token.serial!=observer->owner.serial ||
        token.epoch!=observer->owner.epoch || !tt_metadata_status_success(status,token))
        return TT_META_COMPLETION_CANCEL;
    /* WAIT/ACTIVE are historical observer results: an independently bound
     * DONE completion supersedes them. Neither result alone proves delivery.
     * Re-evaluation is idempotent until lifecycle retirement clears binding. */
    return TT_META_COMPLETION_COMPLETE;
}
#endif
