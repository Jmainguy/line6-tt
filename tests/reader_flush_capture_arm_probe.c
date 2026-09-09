/* Internal entry, NOT a guard/admission/quiescence producer. Trusted caller
 * holds lifecycle exclusion across readiness check and acknowledgement. */
#include "tt-reader-flush-capture.h"
extern struct tt_owned_flush tt_probe_flush_state;
extern int tt_probe_completion_ack(unsigned,struct tt_submission_token,int);
__attribute__((section(".flush_capture")))
int tt_probe_flush_capture(uint32_t current_epoch,uint32_t now,int quiescent) {
    if (!tt_owned_flush_capture_ready(&tt_probe_flush_state,current_epoch,now,quiescent))
        return TT_COMPLETION_ACK_ERROR;
    return tt_probe_completion_ack(tt_probe_flush_state.flush.direction,
                                   tt_probe_flush_state.owner,quiescent);
}
