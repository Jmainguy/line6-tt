/* Stock-to-custom reservation, distinct from a custom DMA submission.
 * Caller holds the shared guard and has excluded already-admitted producers.
 * Nonzero phase blocks BOTH stock EP0 directions. Never clear on timeout.
 * DRAIN means flush observed, not permission to reuse memory or prime.
 */
#ifndef TT_METADATA_TAKEOVER_H
#define TT_METADATA_TAKEOVER_H
#include "tt-reader-flush.h"
#include "tt-reader-submission.h"
enum tt_takeover_phase { TT_TAKEOVER_IDLE, TT_TAKEOVER_FLUSH,
                         TT_TAKEOVER_DRAIN, TT_TAKEOVER_FAILED, TT_TAKEOVER_CUSTOM };
struct tt_metadata_takeover {
    uint32_t phase,epoch;
    struct tt_flush_state flush[2];
};
static inline int tt_takeover_begin(struct tt_metadata_takeover *s,
        struct tt_submission_state *sub,uint32_t epoch,uint32_t now,
        uint32_t timeout,uint32_t steps,int producers_excluded) {
    if(!s || producers_excluded!=1 || epoch<2 || epoch==UINT32_MAX ||
       !timeout || timeout>=0x80000000u || steps<2 || !tt_submission_valid(sub)) return 0;
    const unsigned char *bytes=(const unsigned char *)s;
    for(unsigned i=0;i<sizeof(*s);++i) if(bytes[i]) return 0;
    for(unsigned d=0;d<2;++d) if(sub->slot[d].phase!=TT_SUBMISSION_IDLE) return 0;
    s->epoch=epoch;
    for(unsigned d=0;d<2;++d) s->flush[d]=(struct tt_flush_state){
        .epoch=epoch,.started=now,.timeout=timeout,.remaining=steps,.direction=d};
    s->phase=TT_TAKEOVER_FLUSH;
    return 1;
}
static inline enum tt_takeover_phase tt_takeover_step(struct tt_metadata_takeover *s,
        uint32_t epoch,const struct tt_cancel_io *io,void *context) {
    if(!s) return TT_TAKEOVER_FAILED;
    if(s->phase==TT_TAKEOVER_FAILED) return TT_TAKEOVER_FAILED;
    if(s->phase!=TT_TAKEOVER_FLUSH || epoch!=s->epoch || epoch<2 || epoch==UINT32_MAX)
        goto failed;
    /* Reobserve BOTH directions each step: OUT becoming active again must not
     * be hidden while IN completes. Each has its own fixed observation budget. */
    enum tt_flush_result out=tt_flush_step(&s->flush[0],0,epoch,io,context);
    if(out==TT_FLUSH_FAILED) goto failed;
    enum tt_flush_result in=tt_flush_step(&s->flush[1],1,epoch,io,context);
    if(in==TT_FLUSH_FAILED) goto failed;
    if(out==TT_FLUSH_DONE && in==TT_FLUSH_DONE) s->phase=TT_TAKEOVER_DRAIN;
    return (enum tt_takeover_phase)s->phase;
failed:
    s->phase=TT_TAKEOVER_FAILED;
    return TT_TAKEOVER_FAILED;
}
#endif
