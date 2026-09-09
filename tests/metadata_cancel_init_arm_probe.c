/* Offline task admission only: no controller access, sleep or retirement.
 * Provisional test budget: ten raw stock clock units, four flush observations.
 * This is not a measured wall-clock deadline or a production tuning choice. */
#include "../firmware/tt-metadata-cancel-admission.h"
extern struct tt_metadata_publication tt_metadata_publication;
extern struct tt_metadata_prime_observer tt_metadata_observer_state;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern struct tt_owned_flush tt_probe_flush_state;
extern struct tt_setup_epoch tt_metadata_epoch;
__attribute__((section(".cancel_init")))
int tt_metadata_cancel_init_probe(uintptr_t context,uint32_t reason,
                                  uint32_t serial,uint32_t epoch) {
    if(context!=TT_USB_CONTEXT || reason!=TT_META_COMPLETION_CANCEL) return 0;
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
            uint32_t now=*(volatile const uint32_t *)(uintptr_t)0x10000008;
            ok=tt_metadata_cancel_begin(context,reason,serial,epoch,&tt_metadata_publication,
                &tt_metadata_observer_state,&tt_probe_submissions,&tt_probe_events,
                &tt_probe_bindings,&tt_probe_flush_state,tt_metadata_epoch.current,now,10,4);
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return ok;
}
