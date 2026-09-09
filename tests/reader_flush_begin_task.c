/* Offline USB-task admission; no stock caller registered.
 * Future caller must provide eight-byte aligned AAPCS entry and trusted
 * lifecycle token/budgets, not host-controlled arguments. No pointer inputs.
 */
#include "tt-reader-submission.h"
extern volatile const uint32_t tt_flush_epoch;
extern int tt_probe_flush_begin(unsigned,struct tt_submission_token,uint32_t,
                                uint32_t,uint32_t,uint32_t);
__attribute__((section(".flush_begin_task")))
int tt_probe_flush_begin_task(unsigned direction,struct tt_submission_token owner,
                             uint32_t timeout,uint32_t steps) {
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if (direction>1 || ipsr || (control&1u)) return 0;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if (basepri || faultmask) return 0;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int result=0;
    if (!mask) {
        uint32_t current=*(volatile const uint32_t *)0x10007744u;
        uint32_t usb=*(volatile const uint32_t *)0x10004b5cu;
        if (current<16 && current==usb) {
            __asm__ volatile("dmb sy":::"memory");
            uint32_t epoch=tt_flush_epoch;
            uint32_t now=*(volatile const uint32_t *)0x10000008u;
            result=tt_probe_flush_begin(direction,owner,epoch,now,timeout,steps);
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
