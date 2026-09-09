/* Offline capture ABI: original token value, saved serial, saved epoch,
 * independently attributed flag. This flag is NOT sourced from USB input.
 * Caller retains IRQ/task exclusion through the following completion publish.
 * No hardware identity proof, register reads, acknowledgement or wake here. */
#include "../firmware/tt-metadata-completion-status.h"
extern struct tt_submission_state tt_probe_submissions;
extern struct tt_metadata_completion_status tt_metadata_original_status;
int tt_metadata_status_capture_probe(uint32_t original,uint32_t serial,
        uint32_t epoch,int independently_attributed) {
    uint32_t mask,ipsr,control;
    __asm__ volatile("mrs %0, primask\n mrs %1, ipsr\n mrs %2, control"
                     :"=r"(mask),"=r"(ipsr),"=r"(control)::"memory");
    if(mask!=1 || (!ipsr && (control&1u))) return 0;
    return tt_metadata_status_capture(&tt_metadata_original_status,&tt_probe_submissions,
        (struct tt_submission_token){serial,epoch},original,independently_attributed);
}
