/* Trusted fixed-address sampler. Caller owns exclusion/barriers and supplies
 * a bounded read callback. No address comes from a host request.
 */
#ifndef TT_READER_USB_SAMPLE_H
#define TT_READER_USB_SAMPLE_H
#include "tt-reader-usb-layout.h"
#include "tt-reader-out-snapshot.h"
typedef uint32_t (*tt_usb_read32)(void *,uintptr_t);
static inline int tt_reader_usb_sample(tt_usb_read32 read32,void *io,
        uintptr_t context,uint32_t generation,struct tt_out_sample *out) {
    if (!read32 || !out || context!=TT_USB_CONTEXT || !generation ||
        generation==UINT32_MAX) return 0;
    uintptr_t dtd=read32(io,TT_USB_CONTEXT+0x148u);
    uintptr_t qh=read32(io,TT_USB_CONTEXT+0x14cu);
    uintptr_t buffer=read32(io,TT_USB_CONTEXT+0x118u);
    if (!tt_reader_usb_layout_matches(context,dtd,qh,buffer)) return 0;
    struct tt_out_sample s; /* Every member is assigned before publication. */
    s.generation=generation;s.descriptor=dtd;s.buffer=buffer;
    s.completion.programmed=read32(io,TT_USB_CONTEXT+0x130u);
    /* Use the constant even after validation; never follow an arbitrary dtd. */
    s.completion.token=read32(io,TT_USB_DTD_BASE+4u);
    s.completion.prime=read32(io,0x400061b0u)&1u;
    s.completion.flush=read32(io,0x400061b4u)&1u;
    s.completion.active=read32(io,0x400061b8u)&1u;
    s.completion.pending_setup=read32(io,0x400061acu);
    *out=s;
    return 1;
}
#endif
