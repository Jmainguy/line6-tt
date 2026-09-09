/* Software veto only, NOT a producer of owned_quiescent=1.
 * Hold the shared lifecycle guard. A pass means no tracked IN owner or
 * completion remains; it says nothing about untracked stock/DMA activity,
 * controller status, pending interrupts, no-reprime exclusion or boot state.
 */
#ifndef TT_METADATA_SOFTWARE_IDLE_H
#define TT_METADATA_SOFTWARE_IDLE_H
#include "tt-reader-completion.h"
static inline int tt_metadata_software_idle(struct tt_submission_state *sub,
        struct tt_reader_events *events,const struct tt_completion_bindings *binding) {
    if(!binding || !tt_submission_valid(sub) || !tt_events_valid(events) ||
        sub->slot[1].phase!=TT_SUBMISSION_IDLE || binding->event_serial[1]) return 0;
    const struct tt_reader_event *active=&events->active;
    if(active->serial) {
        if(active->serial==UINT32_MAX || active->serial>events->serial ||
            !active->epoch || active->epoch==UINT32_MAX || !active->code || active->code>7 ||
            active->code==3) return 0;
    } else if(active->epoch || active->code) return 0;
    uint32_t previous=active->serial;
    for(unsigned i=0;i<events->count;++i) {
        const struct tt_reader_event *event=&events->queue[(events->head+i)&(TT_EVENT_CAPACITY-1u)];
        if(!event->serial || event->serial==UINT32_MAX || event->serial<=previous ||
            event->serial>events->serial || !event->epoch || event->epoch==UINT32_MAX ||
            !event->code || event->code>7 || event->code==3) return 0;
        previous=event->serial;
    }
    return 1;
}
#endif
