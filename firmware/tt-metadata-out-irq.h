/* Owned OUT-status IRQ orchestration. Must replace stock processing, not run
 * beside it. Trusted bounded callbacks; proof is external descriptor/producer
 * attribution, never inferred from ENDPTCOMPLETE or supplied by a USB client.
 * ERROR retains ownership and requires caller quarantine/cancellation: do not
 * repeatedly retry a pending bit after failed publication/acknowledgement.
 */
#ifndef TT_METADATA_OUT_IRQ_H
#define TT_METADATA_OUT_IRQ_H
#include "tt-metadata-out-completion.h"
struct tt_metadata_out_irq_ops {
    uint32_t (*enter)(void *);
    void (*leave)(void *,uint32_t);
    int (*read32)(void *,uintptr_t,uint32_t *);
    int (*write32)(void *,uintptr_t,uint32_t);
    int (*signal)(void *);
};
enum tt_metadata_out_irq_result {TT_OUT_IRQ_ERROR,TT_OUT_IRQ_NONE,TT_OUT_IRQ_POSTED};
static inline enum tt_metadata_out_irq_result tt_metadata_out_irq(
        const struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_reader_events *events,struct tt_completion_bindings *binding,
        struct tt_metadata_completion_status *status,struct tt_submission_token saved,
        int attributed,const struct tt_metadata_out_irq_ops *ops,void *context) {
    if(!lease || !sub || !events || !binding || !status || attributed!=1 ||
       !ops || !ops->enter || !ops->leave || !ops->read32 || !ops->write32 || !ops->signal)
        return TT_OUT_IRQ_ERROR;
    uint32_t mask=ops->enter(context),bits,original;
    enum tt_metadata_out_irq_result result=TT_OUT_IRQ_ERROR;
    if(lease->phase!=TT_TAKEOVER_CUSTOM || lease->epoch!=saved.epoch)goto finish;
    if(!ops->read32(context,0x400061bc,&bits))goto fail;
    if(!(bits&1u)) {result=TT_OUT_IRQ_NONE;goto finish;}
    if(!ops->read32(context,0x2000d004,&original) ||
       !tt_metadata_out_completion_publish(lease,sub,events,binding,status,saved,original,attributed))goto fail;
    if(!ops->write32(context,0x400061bc,1u))goto fail;
    result=TT_OUT_IRQ_POSTED;
    goto finish;
fail:
    sub->failed=events->failed=1;
finish:
    ops->leave(context,mask);
    /* Signal after releasing our guard, restoring any inherited mask. A wake
     * adapter must therefore be safe in the caller's IRQ context too. */
    if(result!=TT_OUT_IRQ_NONE && !ops->signal(context)) {
        mask=ops->enter(context);sub->failed=events->failed=1;ops->leave(context,mask);
        result=TT_OUT_IRQ_ERROR;
    }
    return result;
}
#endif
