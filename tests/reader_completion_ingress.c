/* Offline admitted completion callback. Not registered with stock IRQs.
 * Hardware attribution and submission hooks remain prerequisites. */
#include "tt-reader-submission.h"
#include "tt-reader-events.h"
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern int tt_probe_completion_publish(unsigned);
extern int tt_probe_event_signal_internal(void *);
__attribute__((section(".completion_ingress")))
int tt_probe_completion_ingress(void *context,uint32_t event,void *user) {
    if ((uintptr_t)context!=0x100059c4u || user || event<2 || event>3) return 0;
    uint32_t ipsr,control,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if (!ipsr && (control&1u)) return 0;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int ok=tt_probe_completion_publish(event-2);
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    if (!tt_probe_event_signal_internal(0)) {
        __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
        tt_probe_submissions.failed=tt_probe_events.failed=1;
        __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
        return 0;
    }
    return ok;
}
