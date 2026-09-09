/* Offline metadata-only transmit orchestration; NOT a stock callback ABI.
 * Caller proves exclusive EP0 IN/dTD/QH/buffer ownership and quiescence,
 * including retirement of old completion/SETUP traffic, before entry, and
 * holds the common guard through return. Register samples alone do not prove
 * those conditions. Bounded trusted callbacks must not reenter this code.
 * No real MMIO adapter/installation is supplied here.
 */
#ifndef TT_METADATA_TRANSMIT_H
#define TT_METADATA_TRANSMIT_H
#include "tt-metadata-publication.h"
#include "tt-metadata-descriptor.h"
#include "tt-metadata-prime-observer.h"
struct tt_metadata_transmit_io {
    struct tt_cancel_io controller;
    void (*barrier)(void *);
};
enum tt_metadata_transmit_result {
    TT_META_TX_REJECT=-2, TT_META_TX_CANCEL=-1,
    TT_META_TX_WAIT=0, TT_META_TX_ACTIVE=1, TT_META_TX_COMPLETION=2
};
static inline int tt_metadata_transmit_start(
        struct tt_metadata_publication *publication,
        const struct tt_setup_capture *capture, const struct tt_setup_epoch *epoch,
        struct tt_submission_state *sub, struct tt_metadata_prime_observer *observer,
        int owned_quiescent, uint32_t timeout, uint32_t steps,
        const struct tt_metadata_transmit_io *io, void *context) {
    if (!publication || !epoch || !observer || !io || !io->barrier ||
        !io->controller.read32 || !io->controller.write32 || !io->controller.now ||
        owned_quiescent!=1 || !timeout || timeout>=0x80000000u || !steps ||
        observer->owner.serial || observer->owner.epoch || observer->started ||
        observer->timeout || observer->remaining || observer->result)
        return TT_META_TX_REJECT;
    const struct tt_cancel_io *ops=&io->controller;
    uint32_t started=ops->now(context), generation=publication->generation;
    uint32_t pending=ops->read32(context,0x400061acu);
    if (!tt_metadata_publication_take(publication,capture,epoch,pending,
            TT_USB_CONTEXT,0x80,TT_USB_EP0_IN_BUFFER,TT_FLASH_METADATA_SIZE))
        return TT_META_TX_REJECT;
    /* Reject busy hardware; never spin, clear an event or flush here. */
    uint32_t prime=ops->read32(context,0x400061b0u);
    uint32_t active=ops->read32(context,0x400061b8u);
    uint32_t flush=ops->read32(context,0x400061b4u);
    uint32_t complete=ops->read32(context,0x400061bcu);
    if ((prime | active | flush | complete) & 0x10000u)
        return TT_META_TX_REJECT;
    if (ops->read32(context,TT_USB_CONTEXT+0x148u)!=0x2000d000u ||
        ops->read32(context,TT_USB_CONTEXT+0x14cu)!=0x2000c800u)
        return TT_META_TX_REJECT;
    struct tt_submission_token token;
    if (!tt_submission_reserve(sub,1,generation,owned_quiescent,&token))
        return TT_META_TX_REJECT;
    uint32_t descriptor[8];
    if (tt_metadata_descriptor_prepare(descriptor,8)!=TT_FLASH_METADATA_SIZE)
        return TT_META_TX_CANCEL;
    pending=ops->read32(context,0x400061acu);
    if (!tt_setup_matches(epoch,generation) ||
        !tt_setup_capture_matches(capture,epoch,pending,0x002a69c0u,20u<<16))
        return TT_META_TX_CANCEL;
    /* All post-reservation failures retain this exact owner for cancellation.
     * Private stack staging is copied; its address is never sent to DMA. */
    for (unsigned i=0;i<8;++i)
        if (!ops->write32(context,0x2000d020u+4u*i,descriptor[i]))
            return TT_META_TX_CANCEL;
    if (!ops->write32(context,0x2000c848u,0x2000d020u)) return TT_META_TX_CANCEL;
    uint32_t overlay=ops->read32(context,0x2000c84cu);
    if (!ops->write32(context,0x2000c84cu,overlay&~0xc0u)) return TT_META_TX_CANCEL;
    io->barrier(context);
    pending=ops->read32(context,0x400061acu);
    if ((uint32_t)(ops->now(context)-started)>=timeout ||
        !tt_setup_matches(epoch,generation) ||
        !tt_setup_capture_matches(capture,epoch,pending,0x002a69c0u,20u<<16) ||
        !tt_submission_arm(sub,1,token,epoch->current)) return TT_META_TX_CANCEL;
    if (!tt_metadata_prime_observer_begin(observer,sub,token,started,timeout,steps))
        return TT_META_TX_CANCEL;
    /* Write only our endpoint bit; do not replay other bits from a read/OR. */
    if (!ops->write32(context,0x400061b0u,0x10000u)) {
        observer->result=TT_META_PRIME_FAILED;
        return TT_META_TX_CANCEL;
    }
    io->barrier(context);
    switch (tt_metadata_prime_observer_step(observer,sub,epoch->current,ops,context)) {
        case TT_META_PRIME_WAIT: return TT_META_TX_WAIT;
        case TT_META_PRIME_ACTIVE: return TT_META_TX_ACTIVE;
        case TT_META_PRIME_COMPLETION: return TT_META_TX_COMPLETION;
        default: return TT_META_TX_CANCEL;
    }
}
#endif
