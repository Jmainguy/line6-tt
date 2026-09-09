/* Capture/publish ABI under an already-held common guard. Original status
 * and saved identity come from the owned IRQ path, never USB input. No MMIO,
 * acknowledgement or wake; the production caller still must provide those. */
#include "../firmware/tt-metadata-out-completion.h"
extern struct tt_metadata_takeover tt_metadata_takeover_state;
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_reader_events tt_probe_events;
extern struct tt_completion_bindings tt_probe_bindings;
extern struct tt_metadata_completion_status tt_metadata_out_status;
__attribute__((section(".out_completion_entry")))
int tt_metadata_out_completion_probe(uint32_t original,uint32_t serial,
        uint32_t epoch,int attributed) {
    uint32_t mask,ipsr,control;
    __asm__ volatile("mrs %0,primask\n mrs %1,ipsr\n mrs %2,control"
        :"=r"(mask),"=r"(ipsr),"=r"(control)::"memory");
    if(mask!=1 || (!ipsr && (control&1u)))return 0;
    return tt_metadata_out_completion_publish(&tt_metadata_takeover_state,
        &tt_probe_submissions,&tt_probe_events,&tt_probe_bindings,
        &tt_metadata_out_status,(struct tt_submission_token){serial,epoch},original,attributed);
}
