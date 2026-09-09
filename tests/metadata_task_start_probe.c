/* Offline joined entry, not a stock call-site patch. Caller must establish
 * owned quiescence and bounded I/O; task action still needs lifecycle routing. */
#include "../firmware/tt-metadata-task-accounting.h"
extern struct tt_metadata_publication tt_metadata_publication;
extern struct tt_setup_capture tt_metadata_capture;
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_prime_observer tt_metadata_observer_state;
extern int tt_metadata_transmit_probe(struct tt_metadata_publication *,
    const struct tt_setup_capture *,const struct tt_setup_epoch *,
    struct tt_submission_state *,struct tt_metadata_prime_observer *,int,
    uint32_t,uint32_t,const struct tt_metadata_transmit_io *,void *);
extern int tt_metadata_task_account_probe(uintptr_t,int);
__attribute__((section(".task_start")))
int tt_metadata_task_start_probe(uintptr_t context,int owned,
        const struct tt_metadata_transmit_io *io,void *io_context,
        uint32_t timeout,uint32_t steps) {
    if(context!=TT_USB_CONTEXT) return TT_META_TASK_CANCEL;
    uint32_t ipsr,control,basepri,faultmask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1u)) return TT_META_TASK_CANCEL;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask) return TT_META_TASK_CANCEL;
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int action=TT_META_TASK_CANCEL;
    uint32_t current=*(volatile const uint32_t *)(uintptr_t)0x10007744;
    uint32_t usb=*(volatile const uint32_t *)(uintptr_t)0x10004b5c;
    if(current>=16 || current!=usb) goto done;
    uint32_t setup0=*(volatile const uint32_t *)(context+0x128);
    action=TT_META_TASK_LEGACY;
    if (((setup0>>8)&255u)==0x69u && setup0>>16==0x2au) {
        action=TT_META_TASK_CANCEL;
        if(setup0==0x002a69c0u && *(volatile const uint32_t *)(context+0x12c)==(20u<<16) &&
            *(volatile const uint32_t *)(context+0x120)==TT_USB_EP0_IN_BUFFER &&
            *(volatile const uint16_t *)(context+0x124)==20) {
            int result=tt_metadata_transmit_probe(&tt_metadata_publication,&tt_metadata_capture,
                &tt_metadata_epoch,&tt_probe_submissions,&tt_metadata_observer_state,
                owned,timeout,steps,io,io_context);
            action=tt_metadata_task_account_probe(context,result);
            /* Never turn a claimed transfer into legacy fallback, even if a
             * broken/reentrant callback changes task setup fields. */
            if(action==TT_META_TASK_LEGACY) action=TT_META_TASK_CANCEL;
        }
    }
done:
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return action;
}
