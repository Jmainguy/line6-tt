/* Internal offline entry, NOT a public USB/task admission adapter.
 * Caller holds lifecycle exclusion and provides trusted timing samples.
 * No MMIO access, hook or permission to execute from unverified contexts.
 */
#include "tt-reader-owned-flush.h"
extern struct tt_owned_flush tt_probe_flush_state;
extern struct tt_submission_state tt_probe_submissions;
__attribute__((section(".flush_begin")))
int tt_probe_flush_begin(unsigned direction,struct tt_submission_token expected,
        uint32_t epoch,uint32_t now,uint32_t timeout,uint32_t steps) {
    return tt_owned_flush_begin(&tt_probe_flush_state,&tt_probe_submissions,
        direction,expected,epoch,now,timeout,steps);
}
