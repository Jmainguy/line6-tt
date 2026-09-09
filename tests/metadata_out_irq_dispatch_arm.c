/* Fixed-address dispatcher with real attribution and containment adapters.
 * Combined production placement and task scheduling remain obligations. */
#include "../firmware/tt-metadata-out-dispatch.h"
#include "../firmware/tt-metadata-out-contain.h"
#include "../firmware/tt-metadata-fault-drain.h"
#include "../firmware/tt-metadata-fault-reconcile.h"
#define AT(t,a) ((t *)(uintptr_t)(a))
extern int tt_out_irq_attribution(uint32_t serial,uint32_t epoch);
extern int tt_probe_event_signal_internal(void *);
extern void tt_stock_fault_sleep(uint32_t);
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern struct tt_metadata_completion_status tt_metadata_out_status;
extern struct tt_metadata_out_fault tt_metadata_out_fault_state;
extern struct tt_metadata_fault_drain tt_metadata_fault_drain_state;
extern struct tt_fault_event_receipt tt_metadata_fault_receipt;
extern struct tt_setup_epoch tt_metadata_epoch;
/* Freestanding compiler support for private queue snapshots (124 bytes).
 * No libc/stock copy dependency or hardware address supplied by this ABI. */
void __aeabi_memcpy4(void *destination,const void *source,unsigned length) {
    volatile unsigned char *out=destination;
    const volatile unsigned char *in=source;
    for(unsigned i=0;i<length;++i)out[i]=in[i];
}
/* Byte-wise implementation also satisfies the unaligned EABI variant. */
void __aeabi_memcpy(void *,const void *,unsigned) __attribute__((alias("__aeabi_memcpy4")));
static uint32_t enter(void *p) {
    (void)p;uint32_t mask;
    __asm__ volatile("mrs %0,primask\n cpsid i":"=r"(mask)::"memory");return mask;
}
static void leave(void *p,uint32_t mask) {
    (void)p;__asm__ volatile("dmb sy\n msr primask,%0"::"r"(mask):"memory");
}
static int read32(void *p,uintptr_t a,uint32_t *v) {
    (void)p;if(a!=0x400061bc && a!=0x2000d004)return 0;
    __asm__ volatile("dmb sy":::"memory");*v=*AT(volatile const uint32_t,a);return 1;
}
static int write32(void *p,uintptr_t a,uint32_t v) {
    (void)p;if(a!=0x400061bc || v!=1)return 0;
    *AT(volatile uint32_t,a)=v;__asm__ volatile("dsb sy":::"memory");return 1;
}
static int signal(void *p){return tt_probe_event_signal_internal(p);}
static int contain_write(void *p,uintptr_t a,uint32_t v) {
    if(a==0x400061b4 && v==1) {
        *AT(volatile uint32_t,a)=v;__asm__ volatile("dsb sy":::"memory");return 1;
    }
    return write32(p,a,v);
}
/* Fault storage at 2000d500 is isolated/provisional until combined reservation. */
__attribute__((section(".out_contain_entry")))
int tt_out_irq_contain(void) {
    uint32_t mask,ipsr,control;
    __asm__ volatile("mrs %0,primask\n mrs %1,ipsr\n mrs %2,control"
        :"=r"(mask),"=r"(ipsr),"=r"(control)::"memory");
    if(mask!=1 || (!ipsr && (control&1)))return 0;
    const struct tt_metadata_out_irq_ops ops={enter,leave,read32,contain_write,signal};
    return tt_metadata_out_contain(&tt_metadata_out_fault_state,
        AT(struct tt_metadata_takeover,0x2000d48c),&tt_probe_submissions,
        &tt_probe_events,
        *AT(volatile const uint32_t,0x2000d4cc),&ops,0);
}
__attribute__((section(".out_dispatch_entry")))
int tt_out_irq_dispatch(void) {
    uint32_t mask,ipsr,control;
    __asm__ volatile("mrs %0,primask\n mrs %1,ipsr\n mrs %2,control"
        :"=r"(mask),"=r"(ipsr),"=r"(control)::"memory");
    if(mask!=1 || (!ipsr && (control&1)))return TT_OUT_ROUTE_ERROR;
    struct tt_metadata_takeover *lease=AT(struct tt_metadata_takeover,0x2000d48c);
    struct tt_submission_token *saved=AT(struct tt_submission_token,0x2000d4d4);
    int proof=0;
    if(lease->phase==TT_TAKEOVER_CUSTOM)
        proof=tt_out_irq_attribution(saved->serial,saved->epoch);
    const struct tt_metadata_out_irq_ops ops={enter,leave,read32,write32,signal};
    return tt_metadata_out_dispatch(lease,&tt_probe_submissions,
        &tt_probe_events,&tt_probe_bindings,
        &tt_metadata_out_status,saved,
        AT(struct tt_metadata_prime_observer,0x2000d4dc),
        *AT(volatile const uint32_t,0x2000d4cc),proof,&ops,0);
}

static uint32_t drain_read(void *p,uintptr_t a) {
    (void)p;
    if(a!=0x400061ac && a!=0x400061b0 && a!=0x400061b4 && a!=0x400061b8 && a!=0x400061bc)return UINT32_MAX;
    __asm__ volatile("dmb sy":::"memory");return *AT(volatile const uint32_t,a);
}
static int drain_write(void *p,uintptr_t a,uint32_t v) {
    (void)p;if(a!=0x400061b4 || (v!=1 && v!=0x10000))return 0;
    *AT(volatile uint32_t,a)=v;__asm__ volatile("dsb sy":::"memory");return 1;
}
static uint32_t drain_now(void *p) {(void)p;return *AT(volatile const uint32_t,0x10000008);}
/* Task-loop service BEFORE event wait. -1 rejected/failed, 0 pending,
 * 1 drained/events reconciled (not recovered), 2 no fault. Pending arms stock sleep(1) after
 * restoring interrupts; the owning loop must call again after rescheduling,
 * never fall through to the stale stock selector or indefinite event wait. */
__attribute__((section(".out_fault_service_entry")))
int tt_out_fault_task_service(uint32_t epoch,int producers_excluded) {
    uint32_t ipsr,control,basepri,faultmask;
    __asm__ volatile("mrs %0,ipsr\n mrs %1,control\n mrs %2,basepri\n mrs %3,faultmask"
        :"=r"(ipsr),"=r"(control),"=r"(basepri),"=r"(faultmask)::"memory");
    if(ipsr || (control&1) || basepri || faultmask)return -1;
    uint32_t mask=enter(0),current=*AT(volatile const uint32_t,0x10007744);
    int result=-1;
    if(mask || current>=16 || current!=*AT(volatile const uint32_t,0x10004b5c) ||
       epoch<2 || epoch==UINT32_MAX || epoch!=tt_metadata_epoch.current)goto done;
    struct tt_metadata_out_fault *fault=&tt_metadata_out_fault_state;
    struct tt_metadata_takeover *lease=AT(struct tt_metadata_takeover,0x2000d48c);
    struct tt_submission_state *sub=&tt_probe_submissions;
    struct tt_metadata_fault_drain *drain=&tt_metadata_fault_drain_state;
    /* Provisional nonaliasing receipt, to be reserved in the combined image.
     * Re-entry after successful reconciliation is rejected; the lifecycle
     * owner must advance to final retirement, not repeat this stage. */
    struct tt_fault_event_receipt *receipt=&tt_metadata_fault_receipt;
    if(!fault->latched) {
        if(lease->phase!=TT_TAKEOVER_FAILED && !sub->failed &&
           !tt_probe_events.failed)result=2;
        goto done;
    }
    if(fault->latched!=1 || lease->phase!=TT_TAKEOVER_FAILED || lease->epoch!=epoch ||
       sub->failed!=1 || tt_probe_events.failed!=1)goto done;
    if(receipt->epoch || receipt->removed || receipt->active_serial || receipt->high_water)goto done;
    if(*AT(volatile const uint32_t,0x2000d4cc)) {result=0;goto done;}
    /* Fault evidence is retained even when an earlier wake attempt failed.
     * Drain verification, not the containment return, establishes idle. */
    tt_out_irq_contain();
    if(!drain->initialized && !tt_metadata_fault_drain_begin(drain,fault,lease,sub,
            epoch,drain_now(0),10,4))goto done;
    const struct tt_cancel_io io={drain_read,drain_write,drain_now};
    enum tt_flush_result step=tt_metadata_fault_drain_step(drain,lease,sub,epoch,&io,0);
    result=step==TT_FLUSH_FAILED?-1:(step==TT_FLUSH_DONE?1:0);
    if(step==TT_FLUSH_DONE && !tt_metadata_fault_reconcile(drain,lease,sub,
        &tt_probe_events,&tt_probe_bindings,
        receipt,&tt_metadata_epoch,epoch,producers_excluded,
        *AT(volatile const uint32_t,0x2000d4cc),&io,0))result=-1;
done:
    leave(0,mask);
    if(result==0)tt_stock_fault_sleep(1);
    return result;
}
