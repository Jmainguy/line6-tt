/* Isolated admitted USB-task probe, never hooked. Zero state is invalid;
 * a future lifecycle owner must initialize it and bind a submission token.
 * Direct volatile access has no bus-fault recovery. */
#include "tt-reader-owned-flush.h"
extern struct tt_submission_state tt_probe_submissions;
extern volatile const uint32_t tt_flush_epoch;
extern void tt_stock_cancel_sleep(uint32_t);
struct tt_owned_flush tt_probe_flush_state __attribute__((section(".flush_state")))={0};
static uint32_t read32(void *unused,uintptr_t address) {
    (void)unused;
    __asm__ volatile("dmb sy":::"memory");
    uint32_t value=*(volatile const uint32_t *)address;
    __asm__ volatile("dmb sy":::"memory");
    return value;
}
static int write32(void *unused,uintptr_t address,uint32_t value) {
    (void)unused;
    __asm__ volatile("dmb sy":::"memory");
    *(volatile uint32_t *)address=value;
    __asm__ volatile("dsb sy":::"memory");
    return 1;
}
static uint32_t now(void *unused) { return read32(unused,0x10000008u); }
enum tt_flush_result tt_probe_flush_task(unsigned direction) {
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if (direction>1 || ipsr || (control&1u)) return TT_FLUSH_FAILED;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if (basepri || faultmask) return TT_FLUSH_FAILED;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    enum tt_flush_result result=TT_FLUSH_FAILED;
    if (!mask) {
        uint32_t current=*(volatile const uint32_t *)0x10007744u;
        uint32_t usb=*(volatile const uint32_t *)0x10004b5cu;
        if(current<16 && current==usb && direction==tt_probe_flush_state.flush.direction) {
            static const struct tt_cancel_io io={read32,write32,now};
            result=tt_owned_flush_step(&tt_probe_flush_state,&tt_probe_submissions,tt_flush_epoch,&io,0);
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    if(result==TT_FLUSH_PENDING) tt_stock_cancel_sleep(1);
    return result;
}
