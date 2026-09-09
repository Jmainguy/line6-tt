/* Deferred containment flush verification, one bounded step per task turn.
 * Does not clear failures, acknowledge completions, drain events or release
 * owners. Common guard/exclusion required. Initialize private storage once.
 */
#ifndef TT_METADATA_FAULT_DRAIN_H
#define TT_METADATA_FAULT_DRAIN_H
#include "tt-metadata-out-contain.h"
struct tt_metadata_fault_drain {
    struct tt_submission_token owner[2];
    struct tt_flush_state flush[2];
    uint32_t initialized,failed;
};
static inline int tt_metadata_fault_drain_begin(struct tt_metadata_fault_drain *s,
        const struct tt_metadata_out_fault *fault,const struct tt_metadata_takeover *lease,
        const struct tt_submission_state *sub,uint32_t epoch,uint32_t now,
        uint32_t timeout,uint32_t steps) {
    if(!s || !fault || !lease || !sub || fault->latched!=1 || fault->flush_attempted!=1 ||
       lease->phase!=TT_TAKEOVER_FAILED || lease->epoch!=epoch || !sub->failed ||
       epoch<2 || epoch==UINT32_MAX || !timeout || timeout>=0x80000000u || steps<2)
        return 0;
    const unsigned char *bytes=(const unsigned char *)s;
    for(unsigned i=0;i<sizeof(*s);++i)if(bytes[i])return 0;
    for(unsigned d=0;d<2;++d) {
        const struct tt_submission_slot *slot=&sub->slot[d];
        if(slot->phase<TT_SUBMISSION_PREPARED || slot->phase>TT_SUBMISSION_DONE ||
           !slot->token.serial || slot->token.serial==UINT32_MAX ||
           slot->token.serial>sub->serial || slot->token.epoch!=epoch)return 0;
    }
    if(fault->owner.serial!=sub->slot[0].token.serial || fault->owner.epoch!=epoch)return 0;
    for(unsigned d=0;d<2;++d) {
        s->owner[d]=sub->slot[d].token;
        s->flush[d]=(struct tt_flush_state){.epoch=epoch,.started=now,.timeout=timeout,
            .remaining=steps,.issued=d==0,.direction=d};
    }
    s->initialized=1;return 1;
}
static inline enum tt_flush_result tt_metadata_fault_drain_step(
        struct tt_metadata_fault_drain *s,const struct tt_metadata_takeover *lease,
        const struct tt_submission_state *sub,uint32_t epoch,
        const struct tt_cancel_io *ops,void *io) {
    if(!s)return TT_FLUSH_FAILED;
    if(s->failed)return TT_FLUSH_FAILED;
    if(s->initialized!=1 || !lease || !sub || lease->phase!=TT_TAKEOVER_FAILED ||
       lease->epoch!=epoch || !sub->failed)goto fail;
    for(unsigned d=0;d<2;++d)
        if(sub->slot[d].token.serial!=s->owner[d].serial ||
           sub->slot[d].token.epoch!=s->owner[d].epoch ||
           sub->slot[d].phase<TT_SUBMISSION_PREPARED || sub->slot[d].phase>TT_SUBMISSION_DONE)
            goto fail;
    enum tt_flush_result out=tt_flush_step(&s->flush[0],0,epoch,ops,io);
    if(out==TT_FLUSH_FAILED)goto fail;
    enum tt_flush_result in=tt_flush_step(&s->flush[1],1,epoch,ops,io);
    if(in==TT_FLUSH_FAILED)goto fail;
    return out==TT_FLUSH_DONE && in==TT_FLUSH_DONE?TT_FLUSH_DONE:TT_FLUSH_PENDING;
fail:
    s->failed=1;return TT_FLUSH_FAILED;
}
#endif
