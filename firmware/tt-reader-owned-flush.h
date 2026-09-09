/* Offline ownership wrapper. Hold the same guard across token validation and
 * flush I/O. A new bus epoch may cancel an older submission, but cannot
 * retarget the attempt to a different submission serial. No implicit release.
 */
#ifndef TT_READER_OWNED_FLUSH_H
#define TT_READER_OWNED_FLUSH_H
#include "tt-reader-flush.h"
#include "tt-reader-submission.h"
struct tt_owned_flush {
    struct tt_flush_state flush;
    struct tt_submission_token owner;
};
/* One-shot initialization of private, zero-initialized attempt storage. Hold
 * the shared lifecycle guard while obtaining current_epoch/now and calling.
 * expected is the caller's saved submission identity, NOT inferred anew from
 * whatever happens to occupy the slot. No MMIO or implicit retirement.
 * A started attempt cannot be reinitialized to extend a timeout or retarget it.
 * Storage may be reused only by a future separately proven retirement path.
 */
static inline int tt_owned_flush_begin(struct tt_owned_flush *s,
        struct tt_submission_state *sub,unsigned direction,
        struct tt_submission_token expected,uint32_t current_epoch,
        uint32_t now,uint32_t timeout,uint32_t steps) {
    if (!s || direction>1 || current_epoch<2 || current_epoch==UINT32_MAX ||
        !timeout || timeout>=0x80000000u || !steps) return 0;
    if (s->flush.epoch || s->flush.started || s->flush.timeout ||
        s->flush.remaining || s->flush.issued || s->flush.direction ||
        s->flush.result!=TT_FLUSH_PENDING || s->owner.serial || s->owner.epoch)
        return 0;
    if (!tt_submission_valid(sub) || sub->slot[direction].phase==TT_SUBMISSION_IDLE ||
        sub->slot[direction].token.serial!=expected.serial ||
        sub->slot[direction].token.epoch!=expected.epoch ||
        current_epoch<expected.epoch) return 0;
    *s=(struct tt_owned_flush){
        .flush={.epoch=current_epoch,.started=now,.timeout=timeout,
                .remaining=steps,.direction=direction,.result=TT_FLUSH_PENDING},
        .owner=expected};
    return 1;
}
static inline enum tt_flush_result tt_owned_flush_step(struct tt_owned_flush *s,
        struct tt_submission_state *sub,uint32_t current_epoch,
        const struct tt_cancel_io *io,void *context) {
    if (!s) return TT_FLUSH_FAILED;
    unsigned d=s->flush.direction;
    if (s->flush.result==TT_FLUSH_FAILED) return TT_FLUSH_FAILED;
    if (d>1 || !tt_submission_valid(sub) ||
        sub->slot[d].phase==TT_SUBMISSION_IDLE ||
        sub->slot[d].token.serial!=s->owner.serial ||
        sub->slot[d].token.epoch!=s->owner.epoch) {
        s->flush.result=TT_FLUSH_FAILED;
        return TT_FLUSH_FAILED;
    }
    return tt_flush_step(&s->flush,d,current_epoch,io,context);
}
#endif
