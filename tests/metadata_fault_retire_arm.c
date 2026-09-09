/* Fixed task admission; provisional archive 2000d57c..2000d5a8.
 * Producer exclusion is an integrated caller obligation, never a host flag. */
#include "../firmware/tt-metadata-fault-retire.h"
#define AT(t,a) ((t *)(uintptr_t)(a))
extern int tt_out_fault_task_service(uint32_t,int);
static uint32_t read32(void *p,uintptr_t a) {
    (void)p;
    if(a!=0x400061ac && a!=0x400061b0 && a!=0x400061b4 &&
       a!=0x400061b8 && a!=0x400061bc)return UINT32_MAX;
    __asm__ volatile("dmb sy":::"memory");return *AT(volatile const uint32_t,a);
}
__attribute__((section(".fault_retire_entry")))
int tt_out_fault_retire_task(uint32_t epoch,int producers_excluded) {
    uint32_t ipsr,control,basepri,faultmask,mask;
    __asm__ volatile("mrs %0,ipsr\n mrs %1,control\n mrs %2,basepri\n mrs %3,faultmask"
        :"=r"(ipsr),"=r"(control),"=r"(basepri),"=r"(faultmask)::"memory");
    if(ipsr || (control&1) || basepri || faultmask)return 0;
    __asm__ volatile("mrs %0,primask\n cpsid i":"=r"(mask)::"memory");
    int result=0;uint32_t current=*AT(volatile const uint32_t,0x10007744);
    if(mask || current>=16 || current!=*AT(volatile const uint32_t,0x10004b5c))goto done;
    /* A separate outstanding cancellation attempt must not be erased. */
    for(unsigned i=0;i<36;++i)if(*AT(volatile const unsigned char,0x2000d694+i))goto done;
    const struct tt_cancel_io io={.read32=read32};
    if(!tt_metadata_finish_controller_idle(&io,0,AT(struct tt_setup_epoch,0x200023e8),
        epoch,producers_excluded,*AT(volatile const uint32_t,0x2000d4cc),0))goto done;
    struct tt_metadata_fault_retirement records={
        AT(struct tt_metadata_takeover,0x2000d48c),AT(struct tt_submission_state,0x20003cac),
        AT(struct tt_reader_events,0x2000384c),AT(struct tt_completion_bindings,0x20003ccc),
        AT(struct tt_metadata_out_fault,0x2000d500),AT(struct tt_metadata_fault_drain,0x2000d51c),
        AT(struct tt_fault_event_receipt,0x2000d56c),AT(struct tt_submission_token,0x2000d4d4),
        {AT(struct tt_metadata_completion_status,0x2000d4f4),AT(struct tt_metadata_completion_status,0x2000d480)},
        {AT(struct tt_metadata_prime_observer,0x2000d4dc),AT(struct tt_metadata_prime_observer,0x10017fd0)},
        AT(struct tt_metadata_publication,0x20003ff8),AT(struct tt_metadata_fault_archive,0x2000d57c)};
    result=tt_metadata_fault_retire(&records,epoch,1);
done:
    __asm__ volatile("dmb sy\n msr primask,%0"::"r"(mask):"memory");return result;
}
/* One task turn: pending already yields via timed sleep, completed service
 * proceeds to fresh retirement checks, and failures never dispatch events.
 * 3 recovered, 2 no fault, 0 retry after sleep, -1 retained failure.
 * The outer loop must re-enter after 0; it must not reuse stock mailbox data.
 */
__attribute__((section(".fault_turn_entry")))
int tt_out_fault_task_turn(uint32_t epoch,int producers_excluded) {
    int result=tt_out_fault_task_service(epoch,producers_excluded);
    if(result!=1)return result;
    return tt_out_fault_retire_task(epoch,producers_excluded)?3:-1;
}
