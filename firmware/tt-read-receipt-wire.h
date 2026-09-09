/* Offline receipt encoder. Caller supplies a coherent copied journal under
 * reader exclusion. A receipt acknowledges preparation, never publication.
 */
#ifndef TT_READ_RECEIPT_WIRE_H
#define TT_READ_RECEIPT_WIRE_H
#include "tt-read-host-transaction.h"
static inline int tt_read_receipt_encode(uint8_t out[20],
    const struct tt_host_read_transaction *j) {
    if (!j->token || j->selector >= 16 || !j->timeout || j->timeout >= 0x80000000u ||
        j->request_id < 0x80000000u || j->request_id == UINT32_MAX) return 0;
    uint32_t words[5]={0x31414452u,j->token,j->selector,j->timeout,j->request_id};
    for(unsigned i=0;i<5;++i) for(unsigned k=0;k<4;++k)
        out[4*i+k]=(uint8_t)(words[i]>>(8*k));
    return 1;
}
#endif
