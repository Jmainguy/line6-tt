/* Bounded read-only rejection filter, NOT a quiescence certificate.
 * CPU exclusion cannot freeze USB DMA. PRIME/STAT can transiently change
 * during hardware re-priming; two quiet samples do not establish ownership.
 * Trusted callbacks supply barriers, exclusion, and bounded fault handling.
 */
#ifndef TT_READER_SUBMISSION_OBSERVE_H
#define TT_READER_SUBMISSION_OBSERVE_H
#include <stdint.h>
struct tt_submission_observe_ops {
    int (*read32)(void *,uintptr_t,uint32_t *);
    uint32_t (*epoch)(void *);
};
enum tt_submission_observation {
    TT_SUBMISSION_OBSERVE_ERROR, TT_SUBMISSION_OBSERVE_BUSY,
    TT_SUBMISSION_OBSERVE_QUIET
};
static inline enum tt_submission_observation tt_submission_observe(
        unsigned direction,uint32_t expected_epoch,
        const struct tt_submission_observe_ops *ops,void *context) {
    if (direction>1 || expected_epoch<2 || expected_epoch==UINT32_MAX ||
        !ops || !ops->read32 || !ops->epoch) return TT_SUBMISSION_OBSERVE_ERROR;
    if (ops->epoch(context)!=expected_epoch) return TT_SUBMISSION_OBSERVE_ERROR;
    uint32_t mask=1u<<(direction*16u),busy=0;
    /* Each pass reads SETUP, PRIME, FLUSH, STAT, COMPLETE in that order.
     * Never acknowledge a bit here. Always retain any observed activity. */
    for (unsigned pass=0;pass<2;++pass) {
        for (unsigned index=0;index<5;++index) {
            uint32_t value;
            if (!ops->read32(context,0x400061acu+4u*index,&value))
                return TT_SUBMISSION_OBSERVE_ERROR;
            busy|=value & (index==0?1u:mask);
        }
    }
    if (ops->epoch(context)!=expected_epoch) return TT_SUBMISSION_OBSERVE_ERROR;
    return busy?TT_SUBMISSION_OBSERVE_BUSY:TT_SUBMISSION_OBSERVE_QUIET;
}
#endif
