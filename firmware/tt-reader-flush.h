/* Bounded implementation of UM10430 23.10.11.5, one step per task turn.
 * Caller holds lifecycle ownership/exclusion, never invokes stock polling.
 * DONE proves only this commanded flush sequence under trusted callbacks;
 * pending completion attribution/acknowledgement and reuse remain separate.
 */
#ifndef TT_READER_FLUSH_H
#define TT_READER_FLUSH_H
#include "tt-reader-cancel-io.h"
enum tt_flush_result { TT_FLUSH_PENDING,TT_FLUSH_DONE,TT_FLUSH_FAILED };
struct tt_flush_state {
    uint32_t epoch,started,timeout,remaining,issued,direction;
    enum tt_flush_result result;
};
#if defined(TT_SHARED_FLUSH_STEP) && !defined(TT_DEFINE_FLUSH_STEP)
enum tt_flush_result tt_flush_step(struct tt_flush_state *,unsigned,uint32_t,const struct tt_cancel_io *,void *);
#else
#if defined(TT_DEFINE_FLUSH_STEP)
enum tt_flush_result
#else
static inline enum tt_flush_result
#endif
tt_flush_step(struct tt_flush_state *s,
        unsigned direction,uint32_t epoch,const struct tt_cancel_io *io,void *context) {
    if (!s) return TT_FLUSH_FAILED;
    if (s->result==TT_FLUSH_FAILED) return TT_FLUSH_FAILED;
    if (direction>1 || direction!=s->direction || !io || !io->read32 || !io->write32 || !io->now ||
        epoch<2 || epoch==UINT32_MAX || epoch!=s->epoch ||
        !s->timeout || s->timeout>=0x80000000u || !s->remaining || s->issued>1 ||
        s->result>TT_FLUSH_FAILED) goto fail;
    uint32_t now=io->now(context);
    if ((uint32_t)(now-s->started)>=s->timeout) goto fail;
    --s->remaining;
    uint32_t bit=1u<<(direction*16u);
    if (!s->issued) {
        if (s->result!=TT_FLUSH_PENDING) goto fail;
        if (!io->write32(context,0x400061b4u,bit)) goto fail;
        s->issued=1;
        return TT_FLUSH_PENDING; /* never infer completion from issuing write */
    }
    uint32_t flush=io->read32(context,0x400061b4u)&bit;
    uint32_t active=io->read32(context,0x400061b8u)&bit;
    uint32_t prime=io->read32(context,0x400061b0u)&bit;
    now=io->now(context);
    if ((uint32_t)(now-s->started)>=s->timeout) goto fail;
    if (s->result==TT_FLUSH_DONE && (flush || active || prime)) goto fail;
    if (flush || prime) return TT_FLUSH_PENDING;
    if (active) {
        if (!io->write32(context,0x400061b4u,bit)) goto fail;
        return TT_FLUSH_PENDING;
    }
    s->result=TT_FLUSH_DONE;
    return TT_FLUSH_DONE;
fail:
    s->result=TT_FLUSH_FAILED;
    return TT_FLUSH_FAILED;
}
#endif
#endif
