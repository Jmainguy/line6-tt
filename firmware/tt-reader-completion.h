/* Offline completion-to-event binding. All calls share one IRQ/task guard.
 * Initialize bindings once; never overwrite a live binding. No MMIO or wake
 * operation here. The IRQ adapter must signal after publication, including
 * failure, and must establish which descriptor caused the hardware event.
 */
#ifndef TT_READER_COMPLETION_H
#define TT_READER_COMPLETION_H
#include "tt-reader-submission.h"
#include "tt-reader-events.h"
struct tt_completion_bindings { uint32_t event_serial[2]; };
static inline int tt_completion_publish(struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        unsigned direction) {
    if (!sub || !events || !binding || direction>1) return 0;
    struct tt_submission_token token;
    if (binding->event_serial[direction] || !tt_events_valid(events) ||
        !tt_submission_complete(sub,direction,&token) ||
        !tt_events_push(events,token.epoch,2u+direction)) {
        sub->failed=events->failed=1;
        return 0;
    }
    binding->event_serial[direction]=events->serial;
    return 1;
}
/* Resolve only a claimed event, never a queued or fabricated copy. A stale
 * epoch may resolve for cancellation/retirement; this grants no I/O authority.
 * The submission slot stays occupied until explicit proven-safe release.
 */
static inline int tt_completion_resolve(struct tt_submission_state *sub,
        struct tt_reader_events *events,const struct tt_completion_bindings *binding,
        const struct tt_reader_event *event,struct tt_submission_token *out) {
    if (!binding || !event || !out || event->code<2 || event->code>3 ||
        !tt_submission_valid(sub) || !tt_events_valid(events)) return 0;
    unsigned d=event->code-2u;
    const struct tt_submission_slot *slot=&sub->slot[d];
    if (!tt_events_current(events,event->serial,event->epoch) ||
        binding->event_serial[d]!=event->serial ||
        events->active.serial!=event->serial || events->active.epoch!=event->epoch ||
        events->active.code!=event->code || slot->phase!=TT_SUBMISSION_DONE ||
        slot->token.epoch!=event->epoch) return 0;
    *out=slot->token;
    return 1;
}
/* One guarded commit after external quiescence/pending-bit proof. Never call
 * the independent release/retire helpers on a bound completion instead. */
static inline int tt_completion_retire(struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        struct tt_reader_event *event,int quiescent) {
    struct tt_submission_token token;
    if (quiescent!=1 || !tt_completion_resolve(sub,events,binding,event,&token)) return 0;
    unsigned direction=event->code-2u;
    if (!tt_submission_release(sub,direction,token,quiescent) ||
        !tt_events_retire(events,event)) {
        sub->failed=events->failed=1;
        return 0;
    }
    binding->event_serial[direction]=0;
    return 1;
}
#endif
