/* Offline EP0 ownership bookkeeping, NOT controller quiescence proof.
 * Initialize once to zero. Every operation shares the IRQ/task guard.
 * Direction is 0=OUT, 1=IN. Never reset this state during a live USB lifetime.
 */
#ifndef TT_READER_SUBMISSION_H
#define TT_READER_SUBMISSION_H
#include <stdint.h>
enum tt_submission_phase { TT_SUBMISSION_IDLE, TT_SUBMISSION_PREPARED, TT_SUBMISSION_ARMED,
                           TT_SUBMISSION_DONE };
struct tt_submission_token { uint32_t serial,epoch; };
struct tt_submission_slot {
    struct tt_submission_token token;
    uint32_t phase;
};
struct tt_submission_state {
    struct tt_submission_slot slot[2];
    uint32_t serial,failed;
};
#if defined(TT_SHARED_SUBMISSION_VALID) && !defined(TT_DEFINE_SUBMISSION_VALID)
int tt_submission_valid(struct tt_submission_state *s);
#else
#if defined(TT_DEFINE_SUBMISSION_VALID)
int
#else
static inline int
#endif
tt_submission_valid(struct tt_submission_state *s) {
    if (!s || s->failed) return 0;
    for (unsigned d=0;d<2;++d) {
        const struct tt_submission_slot *slot=&s->slot[d];
        if (slot->phase>TT_SUBMISSION_DONE ||
            (slot->phase==TT_SUBMISSION_IDLE && (slot->token.serial || slot->token.epoch)) ||
            (slot->phase!=TT_SUBMISSION_IDLE &&
             (!slot->token.serial || slot->token.serial>s->serial ||
              slot->token.serial==UINT32_MAX || slot->token.epoch<2 ||
              slot->token.epoch==UINT32_MAX))) {
            s->failed=1; return 0;
        }
    }
    return 1;
}
#endif
/* Call BEFORE descriptor mutation, with private output and trusted coherent
 * quiescence evidence. Reserve identity before building; recheck epoch again
 * at PRIME. Reserving is not permission to issue PRIME. Hardware admission
 * must also handle pending completion/SETUP, DMA and concurrent controller use.
 */
static inline int tt_submission_reserve(struct tt_submission_state *s,unsigned direction,
        uint32_t epoch,int quiescent,struct tt_submission_token *out) {
    if (!out || direction>1 || !tt_submission_valid(s) || epoch<2 ||
        epoch==UINT32_MAX || quiescent!=1 ||
        s->slot[direction].phase!=TT_SUBMISSION_IDLE) return 0;
    if (s->serial>=UINT32_MAX-1) { s->failed=1; return 0; }
    *out=(struct tt_submission_token){++s->serial,epoch};
    s->slot[direction]=(struct tt_submission_slot){*out,TT_SUBMISSION_PREPARED};
    return 1;
}
/* Immediately before PRIME under the same guard as its hardware write.
 * A changed epoch leaves the reservation held for explicit cancellation. */
static inline int tt_submission_arm(struct tt_submission_state *s,unsigned direction,
        struct tt_submission_token token,uint32_t current_epoch) {
    if (direction>1 || !tt_submission_valid(s)) return 0;
    struct tt_submission_slot *slot=&s->slot[direction];
    if (slot->phase!=TT_SUBMISSION_PREPARED || slot->token.serial!=token.serial ||
        slot->token.epoch!=token.epoch || current_epoch!=token.epoch) return 0;
    slot->phase=TT_SUBMISSION_ARMED;
    return 1;
}
/* Snapshot the submission's epoch, not the IRQ-time epoch. A completion with
 * no outstanding owner, or duplicate completion before retirement, is fatal.
 * The caller must establish this notification belongs to that descriptor;
 * untagged hardware completion bits cannot establish serial identity alone.
 */
static inline int tt_submission_complete(struct tt_submission_state *s,unsigned direction,
        struct tt_submission_token *out) {
    if (!out || direction>1 || !tt_submission_valid(s)) return 0;
    if (s->slot[direction].phase!=TT_SUBMISSION_ARMED) { s->failed=1; return 0; }
    *out=s->slot[direction].token;
    s->slot[direction].phase=TT_SUBMISSION_DONE;
    return 1;
}
/* Both completed and cancelled reservations need quiescence + pending-bit
 * handling proof before release. A timeout is never quiescence. The supplied
 * token must match the slot even if SETUP/reset has advanced the bus epoch.
 */
static inline int tt_submission_release(struct tt_submission_state *s,unsigned direction,
        struct tt_submission_token token,int quiescent) {
    if (direction>1 || !tt_submission_valid(s) || quiescent!=1) return 0;
    struct tt_submission_slot *slot=&s->slot[direction];
    if (slot->phase==TT_SUBMISSION_IDLE || slot->token.serial!=token.serial ||
        slot->token.epoch!=token.epoch) return 0;
    *slot=(struct tt_submission_slot){0};
    return 1;
}
#endif
