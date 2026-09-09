/* Offline queue/wake orchestration. Trusted callbacks use raw PRIMASK guards
 * with publication barriers. Signal/wait report boolean success (the stock
 * functions need adapters). No callback may reinitialize the queue.
 */
#ifndef TT_READER_EVENT_PUMP_H
#define TT_READER_EVENT_PUMP_H
#include "tt-reader-events.h"
struct tt_event_pump_ops {
    uint32_t (*enter)(void *);
    void (*leave)(void *,uint32_t);
    uint32_t (*epoch)(void *);
    int (*signal)(void *);
    int (*wait)(void *);
};
enum tt_event_next {
    TT_EVENT_RETRY,TT_EVENT_DISPATCH,TT_EVENT_PENDING,TT_EVENT_STALE,TT_EVENT_ERROR
};
static inline int tt_event_pump_valid(const struct tt_event_pump_ops *ops) {
    return ops && ops->enter && ops->leave && ops->epoch && ops->signal && ops->wait;
}
static inline void tt_event_pump_fail(struct tt_reader_events *s,
        const struct tt_event_pump_ops *ops,void *context) {
    uint32_t mask=ops->enter(context);
    s->failed=1;
    ops->leave(context,mask);
}
static inline int tt_event_post(struct tt_reader_events *s,uint32_t code,
        const struct tt_event_pump_ops *ops,void *context) {
    if (!s || !tt_event_pump_valid(ops)) return 0;
    uint32_t mask=ops->enter(context);
    int accepted=tt_events_push(s,ops->epoch(context),code);
    ops->leave(context,mask);
    /* Signal even on overflow: task must observe sticky failure, not sleep
     * forever expecting the rejected notification. Publish always precedes
     * signal. Redundant signals are permitted by the binary wake contract. */
    if (!ops->signal(context)) {
        tt_event_pump_fail(s,ops,context);
        return 0;
    }
    return accepted;
}
static inline enum tt_event_next tt_event_next_step(struct tt_reader_events *s,
        struct tt_reader_event *out,const struct tt_event_pump_ops *ops,void *context) {
    if (!s || !out || !tt_event_pump_valid(ops)) return TT_EVENT_ERROR;
    /* out is trusted private nonaliasing task storage, never the queue.
     * Preserve it on BUSY/error: it may be the owner's only retirement token. */
    uint32_t mask=ops->enter(context);
    if (mask) {
        s->failed=1;
        ops->leave(context,mask);
        return TT_EVENT_ERROR;
    }
    enum tt_event_claim claim=tt_events_claim(s,out);
    int current=claim==TT_EVENT_TAKEN &&
        tt_events_current(s,out->serial,ops->epoch(context));
    ops->leave(context,mask);
    if (claim==TT_EVENT_FAILED) return TT_EVENT_ERROR;
    if (claim==TT_EVENT_BUSY) return TT_EVENT_PENDING;
    /* Even DISPATCH requires another epoch/ownership check at actual use.
     * STALE retains the claim for explicit retirement; never dispatch it. */
    if (claim==TT_EVENT_TAKEN) return current?TT_EVENT_DISPATCH:TT_EVENT_STALE;
    *out=(struct tt_reader_event){0}; /* EMPTY only; no active claim exists. */
    if (!ops->wait(context)) {
        tt_event_pump_fail(s,ops,context);
        return TT_EVENT_ERROR;
    }
    /* A wake is not an event. The owner must call again to claim the queue. */
    return TT_EVENT_RETRY;
}
#endif
