/* Integrated candidate entry, not yet installed at a stock task call site.
 * Caller supplies original SETUP serial and continuous software exclusion.
 * Never drop the outer guard between drain and custom descriptor publication.
 */
#include "../firmware/tt-metadata-task-accounting.h"
#include "../firmware/tt-metadata-takeover-drain.h"
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern const struct tt_metadata_transmit_io tt_metadata_fixed_io;
extern int tt_metadata_takeover_drain_guarded(uintptr_t,uint32_t,int);
extern int tt_metadata_task_start_probe(uintptr_t,int,const struct tt_metadata_transmit_io *,
                                       void *,uint32_t,uint32_t);
__attribute__((section(".takeover_handoff")))
int tt_metadata_takeover_handoff(uintptr_t context,uint32_t serial,int proof) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int result=TT_META_TASK_CANCEL;
    if(!mask) {
        int drain=tt_metadata_takeover_drain_guarded(context,serial,proof);
        if(drain==TT_DRAIN_WAIT) result=TT_META_TASK_WAIT;
        else if(drain==TT_DRAIN_READY) {
            tt_metadata_takeover_state.phase=TT_TAKEOVER_CUSTOM;
            result=tt_metadata_task_start_probe(context,1,&tt_metadata_fixed_io,(void *)context,10,4);
            if(result==TT_META_TASK_LEGACY) result=TT_META_TASK_CANCEL;
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
