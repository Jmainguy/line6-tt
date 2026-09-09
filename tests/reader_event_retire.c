/* Offline only. Requires the private reservation made by event_frame_entry.
 * No registration/stock task-tail patch is installed by linking this code. */
#include "tt-reader-events.h"
extern struct tt_reader_events tt_probe_events;
#ifdef TT_RETIRE_STALE_SOFTWARE
extern volatile const uint32_t tt_event_epoch;
#endif
#ifndef TT_RETIRE_NAME
#define TT_RETIRE_NAME tt_probe_event_retire
#define TT_RETIRE_SECTION ".event_retire"
#endif
__attribute__((section(TT_RETIRE_SECTION)))
int TT_RETIRE_NAME(void *context,struct tt_reader_event *record) {
    if ((uintptr_t)context!=0x100059c4u || (uintptr_t)record!=0x10004e5cu) return 0;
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
        if (current<16 && current==usb) {
#ifdef TT_RETIRE_STALE_SOFTWARE
            /* Software-only stale notifications. Setup/completion claims
             * need separate lifecycle decisions; never infer DMA release. */
            uint32_t epoch=tt_event_epoch;
            if(epoch>1 && epoch!=UINT32_MAX && record->epoch>1 &&
               record->epoch<epoch && record->code>=4 && record->code<=7)
#endif
#ifdef TT_BOUND_COMPLETIONS
            /* Bound completions require submission+binding retirement too.
             * Check under the same exclusion as event retirement. */
            if (record->code!=2 && record->code!=3)
#endif
                ok=tt_events_retire(&tt_probe_events,record);
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return ok;
}
