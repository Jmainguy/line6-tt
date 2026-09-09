/* Offline task-side contract at the data-prime call site, not a hook.
 * Caller holds common exclusion and proves these fields are the stock
 * context+120 cursor and +124 remaining count for the owned response.
 * Claimed outcomes must bypass stock prime AND its unqualified error path.
 * CANCEL schedules lifecycle handling; it does not authorize a stall, flush,
 * retry, free, or jump to a particular stock task continuation by itself.
 */
#ifndef TT_METADATA_TASK_ACCOUNTING_H
#define TT_METADATA_TASK_ACCOUNTING_H
#include "tt-metadata-transmit.h"
struct tt_metadata_task_fields { uint32_t cursor; uint16_t remaining; };
enum tt_metadata_task_action {
    TT_META_TASK_LEGACY, TT_META_TASK_WAIT, TT_META_TASK_SUBMITTED,
    TT_META_TASK_COMPLETION, TT_META_TASK_CANCEL
};
static inline enum tt_metadata_task_action tt_metadata_task_account(
        uintptr_t context, uint32_t setup0, uint32_t setup1,
        const struct tt_metadata_publication *publication,
        const struct tt_setup_capture *capture,const struct tt_setup_epoch *epoch,
        uint32_t pending,struct tt_submission_state *sub,
        const struct tt_metadata_prime_observer *observer,
        int tx_result,struct tt_metadata_task_fields *fields) {
    /* Namespace decision is independent of TX results. A claimed failure
     * never becomes unclaimed and can never fall back to stock transmit. */
    if (((setup0>>8)&255u)!=0x69u || setup0>>16!=0x2au) return TT_META_TASK_LEGACY;
    if (context!=TT_USB_CONTEXT || setup0!=0x002a69c0u || setup1!=(20u<<16) ||
        !fields || !publication || !observer || !epoch ||
        tx_result<TT_META_TX_WAIT || tx_result>TT_META_TX_COMPLETION ||
        publication->armed || !tt_setup_matches(epoch,publication->generation) ||
        !tt_setup_capture_matches(capture,epoch,pending,setup0,setup1) ||
        !tt_submission_valid(sub)) return TT_META_TASK_CANCEL;
    const struct tt_submission_slot *slot=&sub->slot[1];
    if (slot->phase!=TT_SUBMISSION_ARMED || slot->token.epoch!=publication->generation ||
        observer->owner.serial!=slot->token.serial || observer->owner.epoch!=slot->token.epoch ||
        (unsigned)observer->result!=(unsigned)tx_result ||
        fields->cursor!=TT_USB_EP0_IN_BUFFER || fields->remaining!=20)
        return TT_META_TASK_CANCEL;
    /* Count bytes queued once, NOT bytes delivered on the wire. WAIT means
     * PRIME was issued and still needs observation; it is not zero-byte I/O.
     * Cursor/count also reject a repeated accounting call for this response. */
    fields->cursor=TT_USB_EP0_IN_BUFFER+20u;
    fields->remaining=0;
    return tx_result==TT_META_TX_WAIT ? TT_META_TASK_WAIT :
        tx_result==TT_META_TX_ACTIVE ? TT_META_TASK_SUBMITTED : TT_META_TASK_COMPLETION;
}
#endif
