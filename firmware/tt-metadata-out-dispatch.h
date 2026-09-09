/* Route admission under the outer IRQ/task guard. Saved owner is the token
 * recorded before OUT prime, not a fresh identity inferred from completion.
 * Attribution/exclusion must be established by the integrated producer path.
 * Return values match the assembly route, NOT tt_metadata_out_irq_result. */
#ifndef TT_METADATA_OUT_DISPATCH_H
#define TT_METADATA_OUT_DISPATCH_H
#include "tt-metadata-out-irq.h"
#include "tt-metadata-prime-observer.h"
enum tt_metadata_out_route {TT_OUT_ROUTE_LEGACY,TT_OUT_ROUTE_OWNED,TT_OUT_ROUTE_ERROR};
static inline enum tt_metadata_out_route tt_metadata_out_dispatch(
        const struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        struct tt_metadata_completion_status *status,
        const struct tt_submission_token *saved,const struct tt_metadata_prime_observer *observer,
        uint32_t stock_writers,int attributed,const struct tt_metadata_out_irq_ops *ops,void *io) {
    if(!lease || !sub || !events || !binding || !status || !saved || !observer ||
       !tt_submission_valid(sub) || !tt_events_valid(events))return TT_OUT_ROUTE_ERROR;
    if(lease->phase==TT_TAKEOVER_IDLE) {
        /* Never return an orphaned custom owner or notification to stock. */
        if(lease->epoch || saved->serial || saved->epoch || binding->event_serial[0] ||
           binding->event_serial[1] || status->owner.serial || status->owner.epoch || status->original ||
           observer->owner.serial || observer->owner.epoch || observer->started || observer->timeout ||
           observer->remaining || observer->result || sub->slot[0].phase || sub->slot[1].phase)
            return TT_OUT_ROUTE_ERROR;
        return TT_OUT_ROUTE_LEGACY;
    }
    if(lease->phase!=TT_TAKEOVER_CUSTOM || lease->epoch!=saved->epoch || stock_writers || attributed!=1 ||
       sub->slot[0].phase!=TT_SUBMISSION_ARMED || sub->slot[0].token.serial!=saved->serial ||
       sub->slot[0].token.epoch!=saved->epoch || observer->owner.serial!=saved->serial ||
       observer->owner.epoch!=saved->epoch || (unsigned)observer->result>TT_META_PRIME_COMPLETION)
        return TT_OUT_ROUTE_ERROR;
    enum tt_metadata_out_irq_result result=tt_metadata_out_irq(lease,sub,events,binding,status,
        *saved,attributed,ops,io);
    /* NONE is owned too: the stock snapshot may be older than the controller
     * read, and must never authorize a second stock acknowledgement. */
    return result==TT_OUT_IRQ_ERROR?TT_OUT_ROUTE_ERROR:TT_OUT_ROUTE_OWNED;
}
#endif
