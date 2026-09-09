/* Offline fixed-address accounting adapter, no task hook or scheduler.
 * Local mask preservation does not prove continuous ownership from TX start;
 * production caller must keep the shared guard across TX and this call. */
#include "../firmware/tt-metadata-task-accounting.h"
extern struct tt_metadata_publication tt_metadata_publication;
extern struct tt_setup_capture tt_metadata_capture;
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_prime_observer tt_metadata_observer_state;
_Static_assert(offsetof(struct tt_metadata_task_fields,remaining)==4,"stock field ABI");
__attribute__((section(".task_account")))
int tt_metadata_task_account_probe(uintptr_t context,int result) {
    if(context!=TT_USB_CONTEXT) return TT_META_TASK_CANCEL;
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    uint32_t setup0=*(volatile const uint32_t *)(context+0x128);
    uint32_t setup1=*(volatile const uint32_t *)(context+0x12c);
    uint32_t pending=*(volatile const uint32_t *)(uintptr_t)0x400061ac;
    int action=tt_metadata_task_account(context,setup0,setup1,&tt_metadata_publication,
        &tt_metadata_capture,&tt_metadata_epoch,pending,&tt_probe_submissions,
        &tt_metadata_observer_state,result,(struct tt_metadata_task_fields *)(context+0x120));
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return action;
}
