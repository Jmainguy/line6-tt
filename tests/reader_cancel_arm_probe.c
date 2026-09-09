/* Offline ARM cost/ABI adapters; caller owns and serializes the state.
 * No MMIO, interrupt installation or persistent state allocation here.
 */
#include "tt-reader-cancel.h"
_Static_assert(sizeof(struct tt_reader_cancel_timed)==20,"timed state layout");
void tt_probe_cancel_begin(struct tt_reader_cancel_timed *s,
        uint32_t generation, uint32_t observations, uint32_t now,
        uint32_t timeout) {
    tt_cancel_begin_timed(s,generation,observations,now,timeout);
}
enum tt_cancel_action tt_probe_cancel_step(struct tt_reader_cancel_timed *s,
        uint32_t generation, uint32_t now, unsigned prime, unsigned flush,
        unsigned active) {
    return tt_cancel_step_timed(s,generation,now,prime,flush,active);
}
