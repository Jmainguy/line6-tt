/* Offline preflight for the pinned stock scheduler list. Caller must keep
 * the list unchanged through preflight AND use (including NMI/DMA exclusions).
 * This validates termination, not task semantics or scheduling latency.
 */
#ifndef TT_READER_TASK_LIST_H
#define TT_READER_TASK_LIST_H
#include <stdint.h>
#define TT_TASK_POOL 0x10007748u
#define TT_TASK_STRIDE 0x2cu
#define TT_TASK_COUNT 16u
typedef uint32_t (*tt_task_read32)(void *,uintptr_t);
static inline int tt_reader_task_list_validate(uintptr_t head,
        tt_task_read32 read32,void *io,uint32_t *count) {
    if (!read32 || !count) return 0;
    *count=0;
    uint32_t visited=0,n=0;
    while (head) {
        if (n==TT_TASK_COUNT || head<TT_TASK_POOL ||
            head>=TT_TASK_POOL+TT_TASK_STRIDE*TT_TASK_COUNT) return 0;
        uint32_t offset=(uint32_t)(head-TT_TASK_POOL);
        if (offset%TT_TASK_STRIDE) return 0;
        uint32_t index=offset/TT_TASK_STRIDE,bit=1u<<index;
        if (visited&bit) return 0;
        visited|=bit;
        ++n;
        /* Reconstruct an allowed address; never dereference raw input. */
        head=read32(io,TT_TASK_POOL+index*TT_TASK_STRIDE+0x28u);
    }
    *count=n;
    return 1;
}
#endif
