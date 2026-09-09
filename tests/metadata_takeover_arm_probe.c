/* Fixed task adapter, not yet called by the production scheduler. Proof is
 * supplied by the excluded-producer integration, never by a USB argument.
 * Returns -1 for rejected invocation, otherwise the retained takeover phase.
 * Ten raw ticks/four observations are provisional, not calibrated timing. */
#include "../firmware/tt-metadata-takeover-drain.h"
#include "../firmware/tt-reader-setup-epoch.h"
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_setup_epoch tt_metadata_epoch;
extern volatile uint32_t tt_stock_ep0_writers;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern uint32_t tt_takeover_acknowledged;
static uint32_t read32(void *ctx,uintptr_t a) {
    (void)ctx;
    if(a!=0x400061b0 && a!=0x400061b4 && a!=0x400061b8 && a!=0x400061ac && a!=0x400061bc) return UINT32_MAX;
    __asm__ volatile("dmb sy":::"memory");
    return *(volatile const uint32_t *)a;
}
static int write32(void *ctx,uintptr_t a,uint32_t value) {
    (void)ctx;
    if(a==0x400061b4) {if(value!=1 && value!=0x10000) return 0;}
    else if(a==0x400061bc) {if(!value || (value&~0x10001u)) return 0;}
    else return 0;
    __asm__ volatile("dmb sy":::"memory");
    *(volatile uint32_t *)a=value;
    __asm__ volatile("dsb sy":::"memory");
    return 1;
}
static uint32_t now(void *ctx) {
    (void)ctx;return *(volatile const uint32_t *)(uintptr_t)0x10000008;
}
static int takeover_action(uintptr_t context,unsigned action,int producers_excluded,
                           uint32_t saved_setup_serial,int inherited_guard) {
    if(context!=0x100059c4 || action>2 || producers_excluded!=1) return -1;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1)) return -1;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask) return -1;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    int result=-1;
    if(inherited_guard ? mask==1 : mask==0) {
        uint32_t current=*(volatile const uint32_t *)(uintptr_t)0x10007744;
        uint32_t usb=*(volatile const uint32_t *)(uintptr_t)0x10004b5c;
        if(current<16 && current==usb && tt_stock_ep0_writers==0) {
            uint32_t epoch=tt_metadata_epoch.current;
            const struct tt_cancel_io io={read32,write32,now};
            if(action==1) {
                if(tt_takeover_begin(&tt_metadata_takeover_state,&tt_probe_submissions,
                       epoch,now(0),10,4,producers_excluded)) result=TT_TAKEOVER_FLUSH;
            } else if(action==0 && tt_metadata_takeover_state.phase==TT_TAKEOVER_FLUSH) {
                result=tt_takeover_step(&tt_metadata_takeover_state,epoch,&io,0);
            } else if(action==2 && tt_metadata_takeover_state.phase==TT_TAKEOVER_DRAIN &&
                *(volatile const uint32_t *)(uintptr_t)0x10004b68==1 &&
                *(volatile const uint32_t *)(uintptr_t)0x10004b58==1) {
                /* The stock task must still be handling SETUP, not a different
                 * mailbox event. Never clear that mailbox here. */
                const struct tt_reader_event setup={saved_setup_serial,tt_metadata_takeover_state.epoch,1};
                result=tt_takeover_drain(&tt_metadata_takeover_state,&tt_probe_submissions,
                    &tt_probe_events,&tt_probe_bindings,&setup,epoch,tt_stock_ep0_writers,
                    producers_excluded,&io,0,&tt_takeover_acknowledged);
            }
        }
    }
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
__attribute__((section(".takeover_entry")))
int tt_metadata_takeover_probe(uintptr_t context,unsigned action,int proof,uint32_t serial) {
    return takeover_action(context,action,proof,serial,0);
}
int tt_metadata_takeover_drain_guarded(uintptr_t context,uint32_t serial,int proof) {
    return takeover_action(context,2,proof,serial,1);
}
