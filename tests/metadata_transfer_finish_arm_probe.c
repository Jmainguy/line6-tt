/* ARM probe, not an installable image. OUT original-status storage
 * at 2000d4f4 is reserved by the combined lifecycle linker.
 * proof is trusted software exclusion/attribution, never a host flag. */
#include "../firmware/tt-metadata-transfer-finish.h"
#include "../firmware/tt-metadata-finish-controller.h"
#define AT(type,address) ((type *)(uintptr_t)(address))
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
static uint32_t read32(void *unused,uintptr_t a) {
    (void)unused;
    switch(a) {case 0x400061ac:case 0x400061b0:case 0x400061b4:case 0x400061b8:case 0x400061bc:break;
        default:return UINT32_MAX;}
    __asm__ volatile("dmb sy":::"memory");
    return *AT(volatile const uint32_t,a);
}
__attribute__((section(".finish_entry")))
int tt_metadata_transfer_finish_probe(uintptr_t context,uint32_t event_serial,
        uint32_t in_serial,uint32_t out_serial,uint32_t epoch,int proof) {
    if(context!=TT_USB_CONTEXT || proof!=1)return 0;
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0,ipsr\n mrs %1,control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1))return 0;
    __asm__ volatile("mrs %0,basepri\n mrs %1,faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask)return 0;
    __asm__ volatile("mrs %0,primask\n cpsid i":"=r"(mask)::"memory");
    int result=0;
    uint32_t current=*AT(volatile const uint32_t,0x10007744);
    struct tt_submission_token *out=AT(struct tt_submission_token,0x2000d4d4);
    if(!mask && current<16 && current==*AT(volatile const uint32_t,0x10004b5c) &&
       out->serial==out_serial && out->epoch==epoch) {
        unsigned cancel=0;
        for(unsigned i=0;i<36;++i)cancel|=AT(volatile const unsigned char,0x2000d694)[i];
        const struct tt_cancel_io io={read32,0,0};
        if(tt_metadata_finish_controller_idle(&io,0,&tt_metadata_epoch,epoch,
            proof,*AT(volatile const uint32_t,0x2000d4cc),(int)cancel)) {
#ifdef TT_TASK_PRIVATE_EVENT
            /* Constructor-reserved task storage. Validate saved identity
             * before cleanup, then let the atomic finish clear this record. */
            struct tt_reader_event *event=AT(struct tt_reader_event,0x10004e5c);
            if(event->serial!=event_serial || event->epoch!=epoch || event->code!=2)
                goto done;
#else
            struct tt_reader_event local_event={event_serial,epoch,2};
            struct tt_reader_event *event=&local_event;
#endif
            result=tt_metadata_transfer_finish(AT(struct tt_metadata_takeover,0x2000d48c),
                &tt_probe_submissions,&tt_probe_events,
                &tt_probe_bindings,event,
                (struct tt_submission_token){in_serial,epoch},out,
                AT(struct tt_metadata_completion_status,0x2000d480),
                AT(struct tt_metadata_completion_status,0x2000d4f4),
                AT(struct tt_metadata_prime_observer,0x10017fd0),
                AT(struct tt_metadata_prime_observer,0x2000d4dc),
                AT(struct tt_metadata_publication,0x20003ff8),epoch,proof);
        }
    }
#ifdef TT_TASK_PRIVATE_EVENT
done:
#endif
    __asm__ volatile("dmb sy\n msr primask,%0"::"r"(mask):"memory");
    return result;
}
