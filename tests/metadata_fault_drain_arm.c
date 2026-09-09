/* Isolated task adapter; provisional drain state 2000d51c..2000d56c.
 * No scheduling, completion acknowledgement or ownership release. */
#include "../firmware/tt-metadata-fault-drain.h"
#define AT(t,a) ((t *)(uintptr_t)(a))
static uint32_t now(void *p){(void)p;return *AT(volatile const uint32_t,0x10000008);}
static uint32_t read32(void *p,uintptr_t a){
    (void)p;if(a!=0x400061b0 && a!=0x400061b4 && a!=0x400061b8)return UINT32_MAX;
    __asm__ volatile("dmb sy":::"memory");return *AT(volatile const uint32_t,a);
}
static int write32(void *p,uintptr_t a,uint32_t v){
    (void)p;if(a!=0x400061b4 || (v!=1 && v!=0x10000))return 0;
    *AT(volatile uint32_t,a)=v;__asm__ volatile("dsb sy":::"memory");return 1;
}
__attribute__((section(".fault_drain_entry")))
int tt_metadata_fault_drain_probe(uintptr_t context,unsigned action,uint32_t epoch) {
    if(context!=0x100059c4 || action>1)return -1;
    uint32_t mask,ipsr,control,basepri,faultmask;
    __asm__ volatile("mrs %0,ipsr\n mrs %1,control\n mrs %2,basepri\n mrs %3,faultmask"
        :"=r"(ipsr),"=r"(control),"=r"(basepri),"=r"(faultmask)::"memory");
    if(ipsr || (control&1) || basepri || faultmask)return -1;
    __asm__ volatile("mrs %0,primask\n cpsid i":"=r"(mask)::"memory");
    int result=-1;uint32_t current=*AT(volatile const uint32_t,0x10007744);
    if(!mask && current<16 && current==*AT(volatile const uint32_t,0x10004b5c) &&
       !*AT(volatile const uint32_t,0x2000d4cc) &&
       epoch==*AT(volatile const uint32_t,0x200023e8)) {
        struct tt_metadata_fault_drain *s=AT(struct tt_metadata_fault_drain,0x2000d51c);
        struct tt_metadata_takeover *lease=AT(struct tt_metadata_takeover,0x2000d48c);
        struct tt_submission_state *sub=AT(struct tt_submission_state,0x20003cac);
        if(!action)result=tt_metadata_fault_drain_begin(s,AT(struct tt_metadata_out_fault,0x2000d500),lease,sub,epoch,now(0),10,4);
        else {const struct tt_cancel_io io={read32,write32,now};result=tt_metadata_fault_drain_step(s,lease,sub,epoch,&io,0);}
    }
    __asm__ volatile("dmb sy\n msr primask,%0"::"r"(mask):"memory");return result;
}
