/* Offline task orchestration, not a stock task hook. State has one task owner;
 * IRQs may change generation but must not mutate cancellation state. Trusted
 * guard callbacks save/restore raw PRIMASK (not the inverted stock token).
 * Sleep may not return if the clock stops: this is NOT a wall-clock bound.
 */
#ifndef TT_READER_CANCEL_TASK_H
#define TT_READER_CANCEL_TASK_H
#include "tt-reader-cancel-io.h"
struct tt_cancel_task_ops {
    uint32_t (*enter)(void *);
    void (*leave)(void *,uint32_t);
    uint32_t (*generation)(void *);
    int (*sleep)(void *,uint32_t);
    struct tt_cancel_io io;
};
enum tt_cancel_task_result {
    TT_CANCEL_TASK_PENDING, TT_CANCEL_TASK_READY, TT_CANCEL_TASK_FAILED
};
static inline enum tt_cancel_task_result tt_cancel_task_step(
        struct tt_reader_cancel_timed *s,
        const struct tt_cancel_task_ops *ops,void *context) {
    if (!s) return TT_CANCEL_TASK_FAILED;
    if (!ops || !ops->enter || !ops->leave || !ops->generation ||
        !ops->sleep || !ops->io.read32 || !ops->io.write32 || !ops->io.now) {
        s->decision.terminal=TT_CANCEL_FAILED;
        return TT_CANCEL_TASK_FAILED;
    }
    uint32_t mask=ops->enter(context);
    if (mask) {
        /* An outer mask would prevent the tick from waking this task. */
        s->decision.terminal=TT_CANCEL_FAILED;
        ops->leave(context,mask);
        return TT_CANCEL_TASK_FAILED;
    }
    enum tt_cancel_action action=tt_cancel_io_step(
        s,ops->generation(context),&ops->io,context);
    ops->leave(context,mask);
    if (action==TT_CANCEL_FAILED) return TT_CANCEL_TASK_FAILED;
    /* READY must be revalidated at admission after this released guard. */
    if (action==TT_CANCEL_READY) return TT_CANCEL_TASK_READY;
    /* Fixed stock sleep argument 1; never enter the untimed USB event wait.
     * Return PENDING even if generation changed during sleep. Next step must
     * sample it under the guard before I/O; no stale dispatch is authorized.
     */
    if (!ops->sleep(context,1)) {
        s->decision.terminal=TT_CANCEL_FAILED;
        return TT_CANCEL_TASK_FAILED;
    }
    return TT_CANCEL_TASK_PENDING;
}
#endif
