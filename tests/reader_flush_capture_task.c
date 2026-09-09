/* Offline task adapter. Quiescent is a trusted lifecycle proof input, never a
 * host flag. No stock caller is registered. AAPCS-aligned entry required. */
#include "tt-reader-completion-ack.h"
extern volatile const uint32_t tt_flush_epoch;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern int tt_probe_flush_capture(uint32_t,uint32_t,int);
extern int tt_probe_event_signal_internal(void *);
__attribute__((section(".flush_capture_task")))
int tt_probe_flush_capture_task(int quiescent) {
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if (quiescent!=1 || ipsr || (control&1u)) return TT_COMPLETION_ACK_ERROR;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if (basepri || faultmask) return TT_COMPLETION_ACK_ERROR;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int result=TT_COMPLETION_ACK_ERROR,attempted=0;
    if (!mask) {
        uint32_t current=*(volatile const uint32_t *)0x10007744u;
        uint32_t usb=*(volatile const uint32_t *)0x10004b5cu;
        if (current<16 && current==usb) {
            __asm__ volatile("dmb sy":::"memory");
            attempted=1;
            result=tt_probe_flush_capture(tt_flush_epoch,
                *(volatile const uint32_t *)0x10000008u,quiescent);
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    /* An error may follow successful publication but failed W1C. Wake on
     * errors as well, not just PUBLISHED; retain all ownership on failure. */
    if (attempted && result!=TT_COMPLETION_ACK_NONE &&
        !tt_probe_event_signal_internal(0)) {
        __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
        tt_probe_submissions.failed=tt_probe_events.failed=1;
        __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
        return TT_COMPLETION_ACK_ERROR;
    }
    return result;
}
