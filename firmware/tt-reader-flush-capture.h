/* Task-side cancellation stage for an ARMED submission only. All inputs are
 * private/trusted, sampled under the common lifecycle guard. A DONE flush is
 * necessary but NOT sufficient: quiescent includes independent hardware
 * attribution, no re-prime and exclusion of stock acknowledgement. No release,
 * task wake, IRQ admission or hardware quiescence producer is supplied here.
 */
#ifndef TT_READER_FLUSH_CAPTURE_H
#define TT_READER_FLUSH_CAPTURE_H
#include "tt-reader-owned-flush.h"
#include "tt-reader-completion-ack.h"
static inline int tt_owned_flush_capture_ready(const struct tt_owned_flush *attempt,
        uint32_t current_epoch,uint32_t now,int quiescent) {
    if (!attempt || attempt->flush.result!=TT_FLUSH_DONE ||
        attempt->flush.issued!=1 || attempt->flush.direction>1 ||
        current_epoch<2 || current_epoch==UINT32_MAX ||
        current_epoch!=attempt->flush.epoch ||
        !attempt->flush.timeout || attempt->flush.timeout>=0x80000000u ||
        (uint32_t)(now-attempt->flush.started)>=attempt->flush.timeout ||
        quiescent!=1) return 0;
    return 1;
}
static inline enum tt_completion_ack_result tt_owned_flush_capture(
        struct tt_owned_flush *attempt,struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        uint32_t current_epoch,uint32_t now,int quiescent,
        const struct tt_completion_ack_ops *ops,void *context) {
    if (!tt_owned_flush_capture_ready(attempt,current_epoch,now,quiescent))
        return TT_COMPLETION_ACK_ERROR;
    /* remaining may be zero: the final allowed flush step can succeed.
     * Never infer a fresh identity from the slot after yielding. */
    return tt_completion_capture_pending(sub,events,binding,
        attempt->flush.direction,attempt->owner,quiescent,ops,context);
}
#endif
