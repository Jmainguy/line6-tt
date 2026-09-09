/* Offline bounded I/O orchestration. Caller owns EP0, serializes generation
 * and descriptor reuse, supplies barriers and bounded trusted callbacks.
 * READY is not permission to reuse/free a descriptor or prime new data.
 */
#ifndef TT_READER_CANCEL_IO_H
#define TT_READER_CANCEL_IO_H
#include "tt-reader-cancel.h"
struct tt_cancel_io {
    uint32_t (*read32)(void *,uintptr_t);
    int (*write32)(void *,uintptr_t,uint32_t);
    uint32_t (*now)(void *);
};
static inline enum tt_cancel_action tt_cancel_io_step(
        struct tt_reader_cancel_timed *s,uint32_t generation,
        const struct tt_cancel_io *io,void *context) {
    if (!s) return TT_CANCEL_FAILED;
    if (!io || !io->read32 || !io->write32 || !io->now ||
        !generation || generation==UINT32_MAX || generation!=s->decision.generation ||
        s->decision.terminal==TT_CANCEL_FAILED || !s->timeout ||
        s->timeout>=0x80000000u ||
        (!s->decision.remaining && s->decision.terminal!=TT_CANCEL_READY)) {
        s->decision.terminal=TT_CANCEL_FAILED;
        return TT_CANCEL_FAILED;
    }
    uint32_t before=io->now(context);
    if ((uint32_t)(before-s->started)>=s->timeout) {
        s->decision.terminal=TT_CANCEL_FAILED;
        return TT_CANCEL_FAILED;
    }
    unsigned prime=io->read32(context,0x400061b0u)&1u;
    unsigned flush=io->read32(context,0x400061b4u)&1u;
    unsigned active=io->read32(context,0x400061b8u)&1u;
    uint32_t after=io->now(context);
    enum tt_cancel_action action=tt_cancel_step_timed(s,generation,after,prime,flush,active);
    if (action==TT_CANCEL_FLUSH && !io->write32(context,0x400061b4u,1u)) {
        s->decision.terminal=TT_CANCEL_FAILED;
        return TT_CANCEL_FAILED;
    }
    /* At most one flush write. Never call the stock blocking flush helper. */
    return action;
}
#endif
