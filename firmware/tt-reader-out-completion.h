/* Offline fixed-stock EP0 OUT descriptor validation. This does not acquire
 * DMA ownership or establish transfer identity. Caller must bind both samples
 * and the intervening payload copy to the same captured SETUP/descriptor.
 */
#ifndef TT_READER_OUT_COMPLETION_H
#define TT_READER_OUT_COMPLETION_H
#include <stdint.h>
struct tt_out_observation {
    uint32_t programmed, token;
    unsigned prime, flush, active, pending_setup;
};
static inline int tt_out_observation_complete(const struct tt_out_observation *o,
        uint32_t required) {
    /* Stock starts from zeroed dTD, sets IOC and ACTIVE and no MultO.
     * Successful full receive must leave IOC alone: zero residual/status,
     * reserved and non-ISO multiplier bits. A generic dTD is not accepted.
     */
    return o && o->programmed==required && o->token==0x8000u &&
        !o->prime && !o->flush && !o->active && !o->pending_setup;
}
static inline int tt_reader_out_received(uint32_t required,
        const struct tt_out_observation *before,
        const struct tt_out_observation *after, uint32_t *received) {
    if (!received || (required!=16 && required!=24 && required!=32) ||
        !tt_out_observation_complete(before,required) ||
        !tt_out_observation_complete(after,required)) return 0;
    *received=required;
    return 1;
}
#endif
