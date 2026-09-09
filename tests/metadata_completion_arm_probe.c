/* Isolated decision probe, NOT a stock callback. Numeric CANCEL must be
 * consumed by a future task adapter. Caller owns the shared IRQ/task guard
 * continuously through routing; this probe neither acquires nor releases it. */
#include "../firmware/tt-metadata-completion-decision.h"
extern struct tt_metadata_publication tt_metadata_publication;
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_setup_capture tt_metadata_capture;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern struct tt_metadata_prime_observer tt_metadata_observer_state;
extern struct tt_metadata_completion_status tt_metadata_original_status;
__attribute__((section(".completion_decision")))
int tt_metadata_completion_probe(uintptr_t context,uint32_t phase) {
    uint32_t mask;
    __asm__ volatile("mrs %0, primask":"=r"(mask)::"memory");
    if(context!=TT_USB_CONTEXT || mask!=1) return TT_META_COMPLETION_CANCEL;
    uint32_t ipsr,control,basepri,faultmask;
    __asm__ volatile("mrs %0, ipsr\n mrs %1, control":"=r"(ipsr),"=r"(control)::"memory");
    if(ipsr || (control&1u)) return TT_META_COMPLETION_CANCEL;
    __asm__ volatile("mrs %0, basepri\n mrs %1, faultmask":"=r"(basepri),"=r"(faultmask)::"memory");
    if(basepri || faultmask) return TT_META_COMPLETION_CANCEL;
    uint32_t current=*(volatile const uint32_t *)(uintptr_t)0x10007744;
    uint32_t usb=*(volatile const uint32_t *)(uintptr_t)0x10004b5c;
    if(current>=16 || current!=usb) return TT_META_COMPLETION_CANCEL;
    uint32_t setup0=*(volatile const uint32_t *)(context+0x128);
    uint32_t setup1=*(volatile const uint32_t *)(context+0x12c);
    struct tt_metadata_task_fields fields={
        *(volatile const uint32_t *)(context+0x120),
        *(volatile const uint16_t *)(context+0x124)};
    uint32_t pending=*(volatile const uint32_t *)(uintptr_t)0x400061ac;
    return tt_metadata_completion_decide(context,setup0,setup1,phase,
        &tt_metadata_publication,&tt_metadata_capture,&tt_metadata_epoch,pending,
        &tt_probe_submissions,&tt_probe_events,&tt_probe_bindings,
        &tt_probe_events.active,&tt_metadata_observer_state,&fields,&tt_metadata_original_status);
}
