/* Offline RDR1 result encoding. Not bound to an installed USB command. */
#ifndef TT_READ_RESULT_WIRE_H
#define TT_READ_RESULT_WIRE_H
#include "tt-read-snapshot.h"
static inline int tt_read_result_encode(uint8_t out[20], const struct tt_read_result *r) {
    if (r->phase > TT_READ_DISCONNECTED || r->request_id < 0x80000000u ||
        r->request_id == UINT32_MAX || r->error > 0 ||
        (r->phase != TT_READ_COMPLETE && (r->error || r->value_bits)) ||
        (r->error && r->value_bits)) return 0;
    uint32_t words[5] = {0x31524452u,r->phase,r->request_id,(uint32_t)r->error,r->value_bits};
    for (unsigned i=0;i<5;++i)
        for (unsigned j=0;j<4;++j) out[i*4+j]=(uint8_t)(words[i]>>(j*8));
    return 1;
}
#endif
