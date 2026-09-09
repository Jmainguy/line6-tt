/* Candidate task entry; no installed phase-4 hook or hardware proof provider. */
#include "../firmware/tt-metadata-out-status.h"
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_completion_status tt_metadata_original_status;
extern struct tt_setup_capture tt_metadata_capture;
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_submission_token tt_metadata_out_owner;
extern volatile uint32_t tt_stock_ep0_writers;
extern struct tt_metadata_prime_observer tt_metadata_out_observer;
static uint32_t read32(void *p,uintptr_t a) {
    (void)p;
    switch(a) {
    case 0x400061ac:case 0x400061b0:case 0x400061b4:case 0x400061b8:case 0x400061bc:
    case TT_USB_CONTEXT+0x148:case TT_USB_CONTEXT+0x14c:case 0x2000c80c:break;
    default:return UINT32_MAX;
    }
    __asm__ volatile("dmb sy":::"memory");
    return *(volatile const uint32_t *)a;
}
static int write32(void *p,uintptr_t a,uint32_t v) {
    (void)p;
    if(a==0x2000d000) {if(v!=1)return 0;}
    else if(a==0x2000d004) {if(v!=0x8080)return 0;}
    else if(a>=0x2000d008 && a<=0x2000d01c && !(a&3)) {if(v)return 0;}
    else if(a==0x2000c808) {if(v!=0x2000d000)return 0;}
    else if(a==0x2000c80c) {if(v&0xc0)return 0;}
    else if(a==0x400061b0) {if(v!=1)return 0;}
    else return 0;
    __asm__ volatile("dmb sy":::"memory");
    *(volatile uint32_t *)a=v;
    __asm__ volatile("dsb sy":::"memory");return 1;
}
static uint32_t now(void *p){(void)p;return *(volatile const uint32_t *)(uintptr_t)0x10000008;}
static void barrier(void *p){(void)p;__asm__ volatile("dmb sy":::"memory");}
__attribute__((section(".out_status_entry")))
int tt_metadata_out_status_probe(uintptr_t context,uint32_t serial,uint32_t epoch,int proof) {
    if(context!=TT_USB_CONTEXT || proof!=1)return TT_META_TX_REJECT;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0,ipsr\n mrs %1,control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1))return TT_META_TX_REJECT;
    __asm__ volatile("mrs %0,basepri\n mrs %1,faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask)return TT_META_TX_REJECT;
    __asm__ volatile("mrs %0,primask\n cpsid i":"=r"(mask)::"memory");
    int result=TT_META_TX_REJECT;
    uint32_t current=*(volatile const uint32_t *)(uintptr_t)0x10007744;
    if(!mask && current<16 && current==*(volatile const uint32_t *)(uintptr_t)0x10004b5c &&
       !tt_stock_ep0_writers) {
        const struct tt_metadata_transmit_io io={{read32,write32,now},barrier};
        result=tt_metadata_out_status_start(&tt_metadata_takeover_state,&tt_probe_submissions,
            (struct tt_submission_token){serial,epoch},&tt_metadata_original_status,
            &tt_metadata_capture,&tt_metadata_epoch,proof,10,&io,(void *)context,&tt_metadata_out_owner,&tt_metadata_out_observer);
    }
    __asm__ volatile("dmb sy\n msr primask,%0"::"r"(mask):"memory");return result;
}
