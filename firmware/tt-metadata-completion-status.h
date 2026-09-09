/* Original dTD token captured BEFORE stock 10012100 mutates it.
 * Common guard, exclusive descriptor ownership, hardware completion attribution
 * and coherent status read are caller prerequisites. This record does not
 * produce them. Private zero-initialized storage, retained until retirement.
 */
#ifndef TT_METADATA_COMPLETION_STATUS_H
#define TT_METADATA_COMPLETION_STATUS_H
#include "tt-reader-submission.h"
struct tt_metadata_completion_status {
    struct tt_submission_token owner;
    uint32_t original;
};
static inline int tt_metadata_status_capture_direction(struct tt_metadata_completion_status *out,
        struct tt_submission_state *sub,struct tt_submission_token expected,
        uint32_t original,int independently_attributed,unsigned direction) {
    if(direction>1 || !out || independently_attributed!=1 || out->owner.serial ||
        out->owner.epoch || out->original || !tt_submission_valid(sub)) return 0;
    const struct tt_submission_slot *slot=&sub->slot[direction];
    if(slot->phase!=TT_SUBMISSION_ARMED || slot->token.serial!=expected.serial ||
        slot->token.epoch!=expected.epoch) return 0;
    *out=(struct tt_metadata_completion_status){expected,original};
    return 1;
}
static inline int tt_metadata_status_capture(struct tt_metadata_completion_status *out,
        struct tt_submission_state *sub,struct tt_submission_token expected,
        uint32_t original,int independently_attributed) {
    return tt_metadata_status_capture_direction(out,sub,expected,original,independently_attributed,1);
}
/* Called only with identity from an independently resolved DONE completion.
 * NXP UM10430 23.10.11.4: success needs no Active/Halted/transaction/buffer
 * error and, for IN, zero remaining bytes. IOC is not an error. An error
 * record is still retained for cleanup; missing status never means success.
 */
static inline int tt_metadata_status_success(const struct tt_metadata_completion_status *s,
        struct tt_submission_token expected) {
    return s && expected.serial && expected.serial!=UINT32_MAX &&
        expected.epoch>=2 && expected.epoch!=UINT32_MAX &&
        s->owner.serial==expected.serial && s->owner.epoch==expected.epoch &&
        !(s->original&0x7fff00e8u);
}
#endif
