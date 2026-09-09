/* Offline task-side binding. Stack-range admission does not prove output
 * storage is disjoint from live frames: the future hook must reserve it. */
#include "tt-reader-event-pump.h"
extern volatile const uint32_t tt_event_epoch;
extern enum tt_event_next tt_probe_event_next_arm(struct tt_reader_event *,volatile const uint32_t *);
__attribute__((section(".event_task")))
enum tt_event_next tt_probe_event_task(void *context,struct tt_reader_event *out) {
    uintptr_t address=(uintptr_t)out;
    if ((uintptr_t)context!=0x100059c4u || (address&3u) ||
        address<0x10004b6cu || address>0x10004e6cu-sizeof(*out)) return TT_EVENT_ERROR;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if (ipsr || (control&1u)) return TT_EVENT_ERROR;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if (basepri || faultmask) return TT_EVENT_ERROR;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int valid=0;
    if (!mask) {
        uint32_t current=*(volatile const uint32_t *)0x10007744u;
        uint32_t usb=*(volatile const uint32_t *)0x10004b5cu;
        valid=current<16 && current==usb;
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    if (!valid) return TT_EVENT_ERROR;
    return tt_probe_event_next_arm(out,&tt_event_epoch);
}
