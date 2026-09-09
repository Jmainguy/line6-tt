/* Offline cancellation decision core. No MMIO or stock calls.
 * Caller must serialize observations/actions and supply EP0-only flag bits.
 * READY is a quiescence observation, not permission to prime a replacement:
 * descriptor ownership and a fresh SETUP check remain the caller's duty.
 */
#ifndef TT_READER_CANCEL_H
#define TT_READER_CANCEL_H
#include <stdint.h>
enum tt_cancel_action { TT_CANCEL_WAIT, TT_CANCEL_FLUSH,
                        TT_CANCEL_READY, TT_CANCEL_FAILED };
struct tt_reader_cancel {
    uint32_t generation, remaining;
    enum tt_cancel_action terminal;
};
static inline void tt_cancel_begin(struct tt_reader_cancel *s,
        uint32_t generation, uint32_t observations) {
    s->generation=generation;
    s->remaining=observations;
    s->terminal=TT_CANCEL_WAIT;
}
/* One bounded step. A generation change invalidates this attempt, even if
 * hardware is idle; caller must not reuse an old SETUP's completion/data.
 * Timeout leaves DMA ownership unresolved: never free or reuse on FAILED.
 * A watchdog/deadline outside this core must bound time between observations.
 */
static inline enum tt_cancel_action tt_cancel_step(struct tt_reader_cancel *s,
        uint32_t generation, unsigned prime, unsigned flush, unsigned active) {
    if (generation!=s->generation || prime>1 || flush>1 || active>1) {
        s->terminal=TT_CANCEL_FAILED;
        return s->terminal;
    }
    if (s->terminal==TT_CANCEL_READY && (prime || flush || active))
        s->terminal=TT_CANCEL_FAILED;
    if (s->terminal==TT_CANCEL_READY || s->terminal==TT_CANCEL_FAILED)
        return s->terminal;
    if (!s->remaining) {
        s->terminal=TT_CANCEL_FAILED;
        return s->terminal;
    }
    --s->remaining;
    if (prime || flush) return TT_CANCEL_WAIT;
    if (active) return TT_CANCEL_FLUSH;
    s->terminal=TT_CANCEL_READY;
    return s->terminal;
}

/* Integration-facing wrapper: raw monotonic ticks, never presumed ms.
 * Call at least once per half clock range while pending; otherwise wrap can
 * hide expiration. This does not schedule calls or guarantee clock progress.
 */
struct tt_reader_cancel_timed {
    struct tt_reader_cancel decision;
    uint32_t started, timeout;
};
static inline void tt_cancel_begin_timed(struct tt_reader_cancel_timed *s,
        uint32_t generation, uint32_t observations, uint32_t now,
        uint32_t timeout) {
    tt_cancel_begin(&s->decision,generation,observations);
    s->started=now;
    s->timeout=timeout;
    if (!timeout || timeout>=0x80000000u)
        s->decision.terminal=TT_CANCEL_FAILED;
}
static inline enum tt_cancel_action tt_cancel_step_timed(
        struct tt_reader_cancel_timed *s, uint32_t generation, uint32_t now,
        unsigned prime, unsigned flush, unsigned active) {
    /* Deadline wins over idle hardware and over a previously READY sample. */
    if (!s->timeout || s->timeout>=0x80000000u ||
        (uint32_t)(now-s->started)>=s->timeout)
        s->decision.terminal=TT_CANCEL_FAILED;
    return tt_cancel_step(&s->decision,generation,prime,flush,active);
}
#endif
