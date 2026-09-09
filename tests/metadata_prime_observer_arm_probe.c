#include "../firmware/tt-metadata-prime-observer.h"
#ifdef TT_METADATA_OBSERVER_STATE
struct tt_metadata_prime_observer tt_metadata_observer_state
    __attribute__((section(".metadata_observer_state"))) = {0};
#endif
__attribute__((section(".observer_begin")))
int tt_observer_begin_probe(struct tt_metadata_prime_observer *s,
        struct tt_submission_state *sub, struct tt_submission_token token,
        uint32_t now, uint32_t timeout, uint32_t steps) {
    return tt_metadata_prime_observer_begin(s,sub,token,now,timeout,steps);
}
__attribute__((section(".observer_step")))
int tt_observer_step_probe(struct tt_metadata_prime_observer *s,
        struct tt_submission_state *sub, uint32_t epoch,
        const struct tt_cancel_io *io, void *context) {
    return tt_metadata_prime_observer_step(s,sub,epoch,io,context);
}
