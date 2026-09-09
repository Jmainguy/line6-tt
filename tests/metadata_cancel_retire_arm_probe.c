/* Isolated offline adapter. The fifth argument is an external proof from a
 * caller holding exclusion across this call, NOT a host-controlled flag.
 * Register reads only veto: they cannot establish attribution or no-reprime.
 * No production caller currently supplies this proof. */
#include "../firmware/tt-metadata-cancel-finish.h"
#ifdef TT_CANCEL_LEASE_GUARD
#include "../firmware/tt-metadata-takeover.h"
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern volatile uint32_t tt_stock_ep0_writers;
#endif
extern struct tt_metadata_completion_status tt_metadata_original_status;
extern struct tt_metadata_publication tt_metadata_publication;
extern struct tt_metadata_prime_observer tt_metadata_observer_state;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern struct tt_owned_flush tt_probe_flush_state;
extern struct tt_setup_epoch tt_metadata_epoch;
int tt_metadata_cancel_retire_probe(uint32_t status,uintptr_t context,
        uint32_t serial,uint32_t epoch,int independently_quiescent) {
    if(status!=TT_FLUSH_DONE || context!=TT_USB_CONTEXT || independently_quiescent!=1)
        return 0;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1u)) return 0;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask) return 0;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int ok=0;
    if(!mask) {
        uint32_t current=*(volatile const uint32_t *)(uintptr_t)0x10007744;
        uint32_t usb=*(volatile const uint32_t *)(uintptr_t)0x10004b5c;
        if(current<16 && current==usb) {
#ifdef TT_CANCEL_LEASE_GUARD
            /* Necessary software vetoes, not a source of independent proof.
             * Reservation belongs to the saved transfer epoch, even if the
             * bus has since advanced and triggered cancellation. */
            if(tt_stock_ep0_writers ||
               tt_metadata_takeover_state.phase!=TT_TAKEOVER_CUSTOM ||
               tt_metadata_takeover_state.epoch!=epoch) goto done;
#endif
#ifdef TT_TASK_PRIVATE_EVENT
            struct tt_reader_event *record=(struct tt_reader_event *)(uintptr_t)0x10004e5c;
            if(record->serial!=serial || record->epoch!=epoch || record->code!=3)
                goto done;
#endif
            uint32_t pending=*(volatile const uint32_t *)(uintptr_t)0x400061b0;
            pending|=*(volatile const uint32_t *)(uintptr_t)0x400061b4;
            pending|=*(volatile const uint32_t *)(uintptr_t)0x400061b8;
            pending|=*(volatile const uint32_t *)(uintptr_t)0x400061bc;
            if(!(pending&0x10000u))
                ok=tt_metadata_cancel_finish(context,status,serial,epoch,
                    &tt_metadata_publication,&tt_metadata_observer_state,&tt_probe_submissions,
                    &tt_probe_events,&tt_probe_bindings,&tt_probe_flush_state,
                    &tt_metadata_original_status,tt_metadata_epoch.current,independently_quiescent);
#ifdef TT_TASK_PRIVATE_EVENT
            if(ok) tt_metadata_cancel_clear(record,sizeof(*record));
#endif
        }
    }
#if defined(TT_TASK_PRIVATE_EVENT) || defined(TT_CANCEL_LEASE_GUARD)
done:
#endif
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return ok;
}
