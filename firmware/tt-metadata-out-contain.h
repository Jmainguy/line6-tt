/* Bounded IRQ failure containment, NOT DMA retirement or recovery.
 * Caller replaces stock OUT processing and excludes new EP0 producers.
 * stock_writers must be sampled under the caller's common exclusion guard.
 * Existing writers defer FLUSH/ACK; task service must revisit after exit.
 * Retain owners, binding, original status and queue contents. A task must
 * finish the NXP flush/status protocol; issuing FLUSH alone proves nothing.
 */
#ifndef TT_METADATA_OUT_CONTAIN_H
#define TT_METADATA_OUT_CONTAIN_H
#include "tt-metadata-out-irq.h"
struct tt_metadata_out_fault {
    uint32_t latched,initial_complete,flush_attempted,wake_attempted,errors;
    struct tt_submission_token owner;
};
static inline int tt_metadata_out_contain(struct tt_metadata_out_fault *fault,
        struct tt_metadata_takeover *lease,struct tt_submission_state *sub,
        struct tt_reader_events *events,uint32_t stock_writers,
        const struct tt_metadata_out_irq_ops *ops,void *io) {
    if(!fault || !lease || !sub || !events || !ops || !ops->enter || !ops->leave ||
       !ops->read32 || !ops->write32 || !ops->signal)return 0;
    uint32_t mask=ops->enter(io),bits=0;
    lease->phase=TT_TAKEOVER_FAILED;sub->failed=events->failed=1;
    int first=!fault->latched;
    if(first) {fault->latched=1;fault->owner=sub->slot[0].token;}
    int read_ok=ops->read32(io,0x400061bc,&bits);
    if(first && read_ok)fault->initial_complete=bits;
    if(!read_ok)fault->errors|=1u;
    if(!stock_writers && !fault->flush_attempted) {
        /* Latch before the write, including ambiguous hardware write failure.
         * Never restart a deadline or reissue FLUSH on interrupt re-entry. */
        fault->flush_attempted=1;
        if(!ops->write32(io,0x400061b4,1u))fault->errors|=2u;
    }
    /* The diagnostic latch is the durable notification on queue overflow.
     * Acknowledge only the observed failed OUT bit, never another endpoint. */
    if(!stock_writers && read_ok && (bits&1u) && !ops->write32(io,0x400061bc,1u))fault->errors|=4u;
    int wake=!fault->wake_attempted;
    fault->wake_attempted=1;
    ops->leave(io,mask);
    if(wake && !ops->signal(io)) {
        mask=ops->enter(io);fault->errors|=8u;ops->leave(io,mask);
    }
    return !stock_writers && fault->errors==0;
}
#endif
