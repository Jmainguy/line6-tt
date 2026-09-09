/* Offline only. Private record reservation and independent quiescence proof
 * remain caller prerequisites. No stock hook or host command is registered. */
#include "tt-reader-events.h"
extern int tt_probe_completion_retire(struct tt_reader_event *,int);
__attribute__((section(".completion_retire_task")))
int tt_probe_completion_retire_task(void *context,struct tt_reader_event *record,
                                   int quiescent) {
    if ((uintptr_t)context!=0x100059c4u || (uintptr_t)record!=0x10004e5cu ||
        quiescent!=1) return 0;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if (ipsr || (control&1u)) return 0;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if (basepri || faultmask) return 0;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int ok=0;
    if (!mask) {
        uint32_t current=*(volatile const uint32_t *)0x10007744u;
        uint32_t usb=*(volatile const uint32_t *)0x10004b5cu;
        if (current<16 && current==usb) ok=tt_probe_completion_retire(record,quiescent);
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return ok;
}
