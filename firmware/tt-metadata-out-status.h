/* Owned zero-byte EP0 OUT status submission; no stock-wrapper bypass.
 * Caller holds common guard, proves OUT ownership/quiescence and excludes
 * all other producers. IN completion must already have attributed status.
 * No result releases either owner. Fixed zero-length dTD has no data payload.
 */
#ifndef TT_METADATA_OUT_STATUS_H
#define TT_METADATA_OUT_STATUS_H
#include "tt-metadata-transmit.h"
#include "tt-metadata-takeover.h"
#include "tt-metadata-completion-status.h"
static inline int tt_metadata_out_status_start(
        const struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_submission_token in_owner,const struct tt_metadata_completion_status *status,
        const struct tt_setup_capture *capture,const struct tt_setup_epoch *epoch,
        int out_quiescent,uint32_t timeout,const struct tt_metadata_transmit_io *io,
        void *context,struct tt_submission_token *out_owner,struct tt_metadata_prime_observer *observer) {
    if(!lease || lease->phase!=TT_TAKEOVER_CUSTOM || !epoch ||
       lease->epoch!=epoch->current || out_quiescent!=1 || !timeout || timeout>=0x80000000u ||
       !io || !io->barrier || !io->controller.read32 || !io->controller.write32 ||
       !io->controller.now || !out_owner || out_owner->serial || out_owner->epoch ||
       !observer || observer->owner.serial || observer->owner.epoch || observer->started ||
       observer->timeout || observer->remaining || observer->result ||
       !tt_submission_valid(sub) || sub->slot[1].phase!=TT_SUBMISSION_DONE ||
       sub->slot[1].token.serial!=in_owner.serial || sub->slot[1].token.epoch!=in_owner.epoch ||
       in_owner.epoch!=epoch->current || !tt_metadata_status_success(status,in_owner))
        return TT_META_TX_REJECT;
    const struct tt_cancel_io *ops=&io->controller;
    uint32_t start=ops->now(context);
    if(!tt_setup_capture_matches(capture,epoch,ops->read32(context,0x400061ac),
           0x002a69c0u,20u<<16)) return TT_META_TX_REJECT;
    if((ops->read32(context,0x400061b0)|ops->read32(context,0x400061b4)|
        ops->read32(context,0x400061b8)|ops->read32(context,0x400061bc))&1u)
        return TT_META_TX_REJECT;
    if(ops->read32(context,TT_USB_CONTEXT+0x148)!=0x2000d000 ||
       ops->read32(context,TT_USB_CONTEXT+0x14c)!=0x2000c800) return TT_META_TX_REJECT;
    if(!tt_submission_reserve(sub,0,epoch->current,out_quiescent,out_owner)) return TT_META_TX_REJECT;
    /* Retain the exact OUT reservation on every subsequent failure. */
    for(unsigned i=0;i<8;++i) {
        uint32_t value=i==0?1:i==1?0x8080:0;
        if(!ops->write32(context,0x2000d000+4u*i,value)) return TT_META_TX_CANCEL;
    }
    if(!ops->write32(context,0x2000c808,0x2000d000) ||
       !ops->write32(context,0x2000c80c,ops->read32(context,0x2000c80c)&~0xc0u))
        return TT_META_TX_CANCEL;
    io->barrier(context);
    if((uint32_t)(ops->now(context)-start)>=timeout ||
       !tt_setup_capture_matches(capture,epoch,ops->read32(context,0x400061ac),
           0x002a69c0u,20u<<16) ||
       !tt_submission_arm(sub,0,*out_owner,epoch->current)) return TT_META_TX_CANCEL;
    if(!tt_metadata_prime_observer_begin_direction(observer,sub,*out_owner,start,timeout,4,0))
        return TT_META_TX_CANCEL;
    if(!ops->write32(context,0x400061b0,1)) {observer->result=TT_META_PRIME_FAILED;return TT_META_TX_CANCEL;}
    io->barrier(context);
    unsigned result=tt_metadata_prime_observer_step_direction(observer,sub,epoch->current,ops,context,0);
    return result<=TT_META_PRIME_COMPLETION?(int)result:TT_META_TX_CANCEL;
}
#endif
