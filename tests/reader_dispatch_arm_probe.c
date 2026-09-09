/* Offline routing to real guarded backends. NOT the stock EP0 hook ABI:
 * received/capacity/phase provenance must be established by its future shim.
 */
#include "tt-reader-dispatch.h"
extern int tt_probe_session_open(const uint8_t *,uint32_t);
extern int tt_probe_session_status(uint8_t *);
extern int tt_probe_policy_prepare(const uint8_t *,uint32_t,uint32_t *);
extern int tt_probe_session_receipt(uint8_t *);
extern int tt_probe_submit_and_kick(const uint8_t *,uint32_t);
extern int tt_probe_session_latest_result(uint8_t *);
static const struct tt_reader_backend backend={
    tt_probe_session_open,tt_probe_session_status,tt_probe_policy_prepare,
    tt_probe_session_receipt,tt_probe_submit_and_kick,tt_probe_session_latest_result
};
int tt_probe_reader_dispatch(uint32_t setup0,uint32_t setup1,uint32_t phase,
        uint8_t *data,size_t received,size_t capacity,uint16_t *actual) {
    return tt_reader_dispatch(&backend,setup0,setup1,phase,data,received,capacity,actual);
}
