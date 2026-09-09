#include "../firmware/tt-metadata-transmit.h"
__attribute__((section(".transmit")))
int tt_metadata_transmit_probe(struct tt_metadata_publication *p,
        const struct tt_setup_capture *c,const struct tt_setup_epoch *e,
        struct tt_submission_state *s,struct tt_metadata_prime_observer *o,
        int owned,uint32_t timeout,uint32_t steps,
        const struct tt_metadata_transmit_io *io,void *context) {
    return tt_metadata_transmit_start(p,c,e,s,o,owned,timeout,steps,io,context);
}
