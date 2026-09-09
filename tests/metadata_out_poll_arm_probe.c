/* Bounded, read-only controller observation. No prime, ack, sleep or release.
 * Saved OUT identity is caller-owned; never infer it from the current slot. */
#include "../firmware/tt-metadata-prime-observer.h"
#include "../firmware/tt-metadata-takeover.h"
#include "../firmware/tt-reader-setup-epoch.h"
extern struct tt_metadata_prime_observer tt_metadata_out_observer;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern struct tt_setup_epoch tt_metadata_epoch;
extern volatile uint32_t tt_stock_ep0_writers;
static uint32_t read32(void *p,uintptr_t a) {
    (void)p;
    switch(a) {case 0x400061ac:case 0x400061b0:case 0x400061b8:case 0x400061bc:break;
        default:return UINT32_MAX;}
    __asm__ volatile("dmb sy":::"memory");return *(volatile const uint32_t *)a;
}
static uint32_t now(void *p){(void)p;return *(volatile const uint32_t *)(uintptr_t)0x10000008;}
__attribute__((section(".out_poll_core"),noinline))
static int observe(uint32_t serial,uint32_t epoch) {
    if(tt_metadata_takeover_state.phase!=TT_TAKEOVER_CUSTOM || tt_stock_ep0_writers ||
       tt_metadata_out_observer.owner.serial!=serial || tt_metadata_out_observer.owner.epoch!=epoch)
        return -1;
    const struct tt_cancel_io io={read32,0,now};
    return tt_metadata_prime_observer_step_direction(&tt_metadata_out_observer,&tt_probe_submissions,
        tt_metadata_epoch.current,&io,0,0);
}
__attribute__((section(".out_poll_entry")))
int tt_metadata_out_poll(uintptr_t context,uint32_t serial,uint32_t epoch) {
    if(context!=0x100059c4 || !serial || serial==UINT32_MAX || epoch<2 || epoch==UINT32_MAX)return -1;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0,ipsr\n mrs %1,control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1))return -1;
    __asm__ volatile("mrs %0,basepri\n mrs %1,faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask)return -1;
    __asm__ volatile("mrs %0,primask\n cpsid i":"=r"(mask)::"memory");
    int result=-1;
    uint32_t current=*(volatile const uint32_t *)(uintptr_t)0x10007744;
    if(!mask && current<16 && current==*(volatile const uint32_t *)(uintptr_t)0x10004b5c)
        result=observe(serial,epoch);
    __asm__ volatile("dmb sy\n msr primask,%0"::"r"(mask):"memory");return result;
}
