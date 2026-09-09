/* Offline wake orchestration for completion bindings. Trusted callbacks must
 * implement common guards/barriers, bounded signaling and caller admission.
 * Signal is outside our guard; an inherited IRQ mask is restored verbatim.
 */
#ifndef TT_READER_COMPLETION_POST_H
#define TT_READER_COMPLETION_POST_H
#include "tt-reader-completion.h"
#include "tt-reader-event-pump.h"
static inline int tt_completion_post(struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        unsigned direction,const struct tt_event_pump_ops *ops,void *context) {
    if (!sub || !events || !binding || direction>1 || !tt_event_pump_valid(ops)) return 0;
    uint32_t mask=ops->enter(context);
    int accepted=tt_completion_publish(sub,events,binding,direction);
    ops->leave(context,mask);
    /* Publication failure is sticky and must wake the consumer too. Never
     * call generic event_post here: that would enqueue a second notification
     * with the IRQ-time epoch instead of the submission-time epoch. */
    if (!ops->signal(context)) {
        mask=ops->enter(context);
        sub->failed=events->failed=1;
        ops->leave(context,mask);
        return 0;
    }
    return accepted;
}
#endif
