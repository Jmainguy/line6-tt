/* Offline EP0 notification ownership core. Every operation requires the same
 * IRQ/task exclusion. No stock semaphore, MMIO, DMA or SETUP-byte ownership is
 * implied. Initialize once to zero; never clear to recover a live transfer.
 */
#ifndef TT_READER_EVENTS_H
#define TT_READER_EVENTS_H
#include <stdint.h>
#define TT_EVENT_CAPACITY 8u
struct tt_reader_event { uint32_t serial,epoch,code; };
struct tt_reader_events {
    struct tt_reader_event queue[TT_EVENT_CAPACITY],active;
    uint32_t serial,head,count,failed;
};
enum tt_event_claim { TT_EVENT_EMPTY,TT_EVENT_TAKEN,TT_EVENT_BUSY,TT_EVENT_FAILED };
static inline int tt_events_valid(struct tt_reader_events *s) {
    if (!s) return 0;
    if (s->failed || s->head>=TT_EVENT_CAPACITY || s->count>TT_EVENT_CAPACITY) {
        s->failed=1; return 0;
    }
    return 1;
}
static inline int tt_events_push(struct tt_reader_events *s,uint32_t epoch,uint32_t code) {
    if (!tt_events_valid(s)) return 0;
    if (!epoch || epoch==UINT32_MAX || !code || code>7 ||
        s->count==TT_EVENT_CAPACITY || s->serial>=UINT32_MAX-1u) {
        /* IRQ may acknowledge hardware regardless of enqueue result. Record
         * overflow as sticky failure so missing notification is never hidden. */
        s->failed=1; return 0;
    }
    uint32_t tail=(s->head+s->count)&(TT_EVENT_CAPACITY-1u);
    s->queue[tail]=(struct tt_reader_event){++s->serial,epoch,code};
    ++s->count;
    return 1;
}
static inline enum tt_event_claim tt_events_claim(struct tt_reader_events *s,
        struct tt_reader_event *out) {
    if (!out || !tt_events_valid(s)) return TT_EVENT_FAILED;
    if (s->active.serial) return TT_EVENT_BUSY;
    if (!s->count) return TT_EVENT_EMPTY;
    s->active=s->queue[s->head];
    s->head=(s->head+1u)&(TT_EVENT_CAPACITY-1u);
    --s->count;
    *out=s->active;
    return TT_EVENT_TAKEN;
}
static inline int tt_events_current(const struct tt_reader_events *s,
        uint32_t serial,uint32_t epoch) {
    return s && !s->failed && serial && serial!=UINT32_MAX &&
        epoch && epoch!=UINT32_MAX && s->active.serial==serial &&
        s->active.epoch==epoch;
}
static inline int tt_events_finish(struct tt_reader_events *s,uint32_t serial) {
    if (!tt_events_valid(s) || !serial || s->active.serial!=serial) return 0;
    /* Releasing a detached active record never releases the next queued one.
     * This retires software work only, never a descriptor or hardware buffer. */
    s->active=(struct tt_reader_event){0};
    return 1;
}
/* Private nonaliasing task record, under the common guard. Epoch is compared
 * with the claim, NOT the current bus epoch: stale work may be retired, but
 * retirement conveys no permission to touch hardware or release DMA storage. */
static inline int tt_events_retire(struct tt_reader_events *s,
        struct tt_reader_event *record) {
    if (!record || !tt_events_valid(s) || !record->serial ||
        record->serial==UINT32_MAX || !record->epoch ||
        record->epoch==UINT32_MAX || !record->code || record->code>7 ||
        record->serial!=s->active.serial || record->epoch!=s->active.epoch ||
        record->code!=s->active.code) return 0;
    s->active=(struct tt_reader_event){0};
    *record=(struct tt_reader_event){0};
    return 1;
}
#endif
