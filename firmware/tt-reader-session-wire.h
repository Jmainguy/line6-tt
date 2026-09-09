/* Offline preparation envelope; no USB dispatch or transaction execution. */
#ifndef TT_READER_SESSION_WIRE_H
#define TT_READER_SESSION_WIRE_H
#include "tt-reader-session.h"
#include "tt-read-prepare-wire.h"
#include "tt-read-result-wire.h"
#include "tt-read-receipt-wire.h"
/* Read-only coherent session snapshot, including UNBOUND/CLOSED. Caller
 * supplies 24 disjoint writable bytes and serializes against session changes.
 */
static inline int tt_session_status_encode(const struct tt_reader_session *s,
        uint8_t out[24]) {
    if (!s || !out || s->phase > TT_SESSION_CLOSED) return 0;
    const uint32_t words[2]={0x31534452u,s->phase};
    for(unsigned i=0;i<2;++i) for(unsigned j=0;j<4;++j)
        out[4*i+j]=(uint8_t)(words[i]>>(8*j));
    for(unsigned i=0;i<16;++i) out[8+i]=s->cookie[i];
    return 1;
}
/* Caller must serialize this check AND the ensuing preparation transaction
 * with session closure/policy revocation. No input pointer is retained.
 * Output must be disjoint from session/input; rejection leaves it unchanged.
 */
static inline int tt_session_prepare_decode(const struct tt_reader_session *s,
        const uint8_t *data, size_t length, struct tt_host_prepare_body *out) {
    if (length != 32 || !s || !data || !out) return 0;
    if (!tt_session_matches(s, data)) return 0;
    return tt_prepare_decode(data+16, 16, out);
}
/* Session and result/journal must be coherent under the same exclusion.
 * Output is 36 writable bytes, disjoint from inputs. Failed encodes leave
 * all output bytes unchanged; nothing retains a borrowed input pointer.
 */
static inline int tt_session_result_encode(const struct tt_reader_session *s,
        uint8_t out[36], const struct tt_read_result *result) {
    if (!s || !out || !result || s->phase != TT_SESSION_BOUND) return 0;
    if (!tt_read_result_encode(out+16, result)) return 0;
    for (unsigned i=0;i<16;++i) out[i]=s->cookie[i];
    return 1;
}
static inline int tt_session_receipt_encode(const struct tt_reader_session *s,
        uint8_t out[36], const struct tt_host_read_transaction *journal) {
    if (!s || !out || !journal || s->phase != TT_SESSION_BOUND) return 0;
    if (!tt_read_receipt_encode(out+16, journal)) return 0;
    for (unsigned i=0;i<16;++i) out[i]=s->cookie[i];
    return 1;
}
#endif
