/* Stock completion drain under the same takeover/IRQ guard. Never publish an
 * old stock completion as a custom submission. Caller excludes stock IRQ ack
 * and proves that the claimed SETUP is the only outstanding software work.
 * READY is a fresh observation; lease stays held until guarded custom handoff.
 */
#ifndef TT_METADATA_TAKEOVER_DRAIN_H
#define TT_METADATA_TAKEOVER_DRAIN_H
#include "tt-metadata-takeover.h"
#include "tt-reader-completion.h"
enum tt_takeover_drain_result { TT_DRAIN_REJECT,TT_DRAIN_WAIT,TT_DRAIN_READY };
static inline enum tt_takeover_drain_result tt_takeover_drain(
        struct tt_metadata_takeover *s,struct tt_submission_state *sub,
        struct tt_reader_events *events,const struct tt_completion_bindings *bindings,
        const struct tt_reader_event *setup,uint32_t current_epoch,uint32_t writers,
        int software_excluded,const struct tt_cancel_io *io,void *context,
        uint32_t *acknowledged) {
    if(!s || s->phase!=TT_TAKEOVER_DRAIN || !acknowledged || !bindings || !setup ||
       !io || !io->now || !io->read32 || !io->write32 || software_excluded!=1 ||
       writers || s->epoch!=current_epoch || current_epoch<2 || current_epoch==UINT32_MAX ||
       !tt_submission_valid(sub) || !tt_events_valid(events)) return TT_DRAIN_REJECT;
    for(unsigned d=0;d<2;++d)
        if(sub->slot[d].phase!=TT_SUBMISSION_IDLE || bindings->event_serial[d] ||
           s->flush[d].result!=TT_FLUSH_DONE || s->flush[d].issued!=1 ||
           s->flush[d].epoch!=current_epoch || s->flush[d].direction!=d)
            return TT_DRAIN_REJECT;
    /* Keep queued work and the claimed SETUP intact. No blanket queue reset. */
    if(events->count || setup->code!=1 || events->active.code!=1 ||
       setup->epoch!=current_epoch || !tt_events_current(events,setup->serial,setup->epoch))
        return TT_DRAIN_REJECT;
    uint32_t now=io->now(context);
    for(unsigned d=0;d<2;++d) {
        struct tt_flush_state *f=&s->flush[d];
        if(!f->remaining || !f->timeout || f->timeout>=0x80000000u ||
           (uint32_t)(now-f->started)>=f->timeout) goto failed;
    }
    --s->flush[0].remaining;--s->flush[1].remaining;
    if(io->read32(context,0x400061acu) ||
       ((io->read32(context,0x400061b0u)|io->read32(context,0x400061b4u)|
         io->read32(context,0x400061b8u))&0x10001u)) goto failed;
    uint32_t bits=io->read32(context,0x400061bcu)&0x10001u;
    *acknowledged=0;
    if(bits) {
        if(!io->write32(context,0x400061bcu,bits)) goto failed;
        *acknowledged=bits; /* issued W1C, not proof of physical clearing */
    }
    if(io->read32(context,0x400061bcu)&0x10001u) return TT_DRAIN_WAIT;
    if(io->read32(context,0x400061acu)) goto failed;
    now=io->now(context);
    for(unsigned d=0;d<2;++d)
        if((uint32_t)(now-s->flush[d].started)>=s->flush[d].timeout) goto failed;
    return TT_DRAIN_READY;
failed:
    s->phase=TT_TAKEOVER_FAILED;
    return TT_DRAIN_REJECT;
}
#endif
