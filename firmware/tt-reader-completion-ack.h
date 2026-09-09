/* Offline cancellation-side pending completion capture, NOT a quiescence
 * detector. Caller holds the common IRQ/task guard, has stopped the selected
 * endpoint with no re-prime, and has attributed its pending bit to expected.
 * Must replace, not run alongside, stock acknowledgement for this event.
 * Caller signals the event task after publication, including ack failure.
 */
#ifndef TT_READER_COMPLETION_ACK_H
#define TT_READER_COMPLETION_ACK_H
#include "tt-reader-completion.h"
struct tt_completion_ack_ops {
    int (*read32)(void *,uintptr_t,uint32_t *);
    int (*write32)(void *,uintptr_t,uint32_t);
    /* Trusted build-time binding to the shared completion publisher. */
    int (*publish)(struct tt_submission_state *,struct tt_reader_events *,
                   struct tt_completion_bindings *,unsigned);
};
enum tt_completion_ack_result {
    TT_COMPLETION_ACK_ERROR, TT_COMPLETION_ACK_NONE, TT_COMPLETION_ACK_PUBLISHED
};
static inline enum tt_completion_ack_result tt_completion_capture_pending(
        struct tt_submission_state *sub,struct tt_reader_events *events,
        struct tt_completion_bindings *binding,unsigned direction,
        struct tt_submission_token expected,int quiescent,
        const struct tt_completion_ack_ops *ops,void *context) {
    if (direction>1 || quiescent!=1 || !binding || !ops || !ops->read32 ||
        !ops->write32 || !ops->publish || !tt_submission_valid(sub) || !tt_events_valid(events))
        return TT_COMPLETION_ACK_ERROR;
    const struct tt_submission_slot *slot=&sub->slot[direction];
    if (slot->phase!=TT_SUBMISSION_ARMED || binding->event_serial[direction] ||
        slot->token.serial!=expected.serial || slot->token.epoch!=expected.epoch)
        return TT_COMPLETION_ACK_ERROR;
    uint32_t bits,mask=1u<<(direction*16u);
    if (!ops->read32(context,0x400061bcu,&bits)) goto fail;
    if (!(bits&mask)) return TT_COMPLETION_ACK_NONE;
    if (!ops->publish(sub,events,binding,direction)) goto fail;
    /* W1C only the selected bit, never echo other endpoints' status bits. */
    if (!ops->write32(context,0x400061bcu,mask)) goto fail;
    return TT_COMPLETION_ACK_PUBLISHED;
fail:
    sub->failed=events->failed=1;
    return TT_COMPLETION_ACK_ERROR;
}
#endif
