/* Offline standalone ABI/size probe. No USB entry or installed call site. */
#include "tt-reader-session-wire.h"
int tt_wire_status(const struct tt_reader_session *s, uint8_t *out) {
    return tt_session_status_encode(s,out);
}
int tt_wire_prepare(const struct tt_reader_session *s, const uint8_t *data,
        size_t length, struct tt_host_prepare_body *out) {
    return tt_session_prepare_decode(s,data,length,out);
}
int tt_wire_result(const struct tt_reader_session *s, uint8_t *out,
        const struct tt_read_result *result) {
    return tt_session_result_encode(s,out,result);
}
int tt_wire_receipt(const struct tt_reader_session *s, uint8_t *out,
        const struct tt_host_read_transaction *journal) {
    return tt_session_receipt_encode(s,out,journal);
}
