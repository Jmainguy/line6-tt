/* Offline orchestration. Sampler/context/source are trusted firmware values,
 * not host addresses. Caller serializes with software descriptor reuse and
 * proves source ownership and MMIO/DMA ordering. Sampler must be bounded.
 */
#ifndef TT_READER_OUT_SNAPSHOT_H
#define TT_READER_OUT_SNAPSHOT_H
#include <stddef.h>
#include "tt-reader-out-completion.h"
struct tt_out_sample {
    struct tt_out_observation completion;
    uint32_t generation;
    uintptr_t descriptor,buffer;
};
typedef int (*tt_out_sampler)(void *,struct tt_out_sample *);
static inline int tt_out_sample_matches(const struct tt_out_sample *s,
        uint32_t generation,uintptr_t descriptor,uintptr_t buffer) {
    return s->generation==generation && s->descriptor==descriptor && s->buffer==buffer;
}
/* out must be a private, nonaliasing 32-byte buffer. Always clears it on
 * failure; bytes beyond required remain zero on success. No backend called.
 * Equal samples are not proof against hardware ABA: admission still requires
 * the caller's capture/descriptor lifetime and exclusion contract.
 */
static inline int tt_reader_out_snapshot(uint32_t required,uint32_t generation,
        uintptr_t descriptor,const volatile uint8_t *source,
        tt_out_sampler sample,void *context,uint8_t out[32]) {
    if (!out) return 0;
    for(unsigned i=0;i<32;++i) out[i]=0;
    if (!generation || generation==UINT32_MAX || !descriptor || !source ||
        !sample || (required!=16 && required!=24 && required!=32)) return 0;
    struct tt_out_sample before,after;
    /* Volatile stores keep freestanding ARM builds independent of an
     * implicit __aeabi_memclr4 runtime call for aggregate initialization. */
    for(unsigned i=0;i<sizeof before;++i) {
        ((volatile uint8_t *)&before)[i]=0;
        ((volatile uint8_t *)&after)[i]=0;
    }
    if (!sample(context,&before) ||
        !tt_out_sample_matches(&before,generation,descriptor,(uintptr_t)source) ||
        !tt_out_observation_complete(&before.completion,required)) return 0;
    for(uint32_t i=0;i<required;++i) out[i]=source[i];
    uint32_t received;
    if (sample(context,&after) &&
        tt_out_sample_matches(&after,generation,descriptor,(uintptr_t)source) &&
        tt_reader_out_received(required,&before.completion,&after.completion,&received))
        return 1;
    for(unsigned i=0;i<32;++i) out[i]=0;
    return 0;
}
#endif
