/* Offline software guard. Not a substitute for hardware setup-copy/prime
 * proof. Caller holds common exclusion from capture validation through the
 * backend call, and supplies trustworthy pending-SETUP observations.
 */
#ifndef TT_READER_CAPTURED_DISPATCH_H
#define TT_READER_CAPTURED_DISPATCH_H
#include "tt-reader-dispatch.h"
#include "tt-reader-setup-epoch.h"
struct tt_setup_capture { uint32_t generation, setup0, setup1; };
/* Clear old authority even on a failed new capture. The generation sampled
 * before the stock eight-byte copy must match the current generation after.
 * Caller must separately establish coherent copy and pending-SETUP reads.
 */
static inline int tt_setup_capture_commit(struct tt_setup_capture *capture,
        const struct tt_setup_epoch *epoch, uint32_t before,
        uint32_t setup0, uint32_t setup1, unsigned copied,
        unsigned pending_before, unsigned pending_after) {
    if (!capture) return 0;
    capture->generation=0;
    capture->setup0=capture->setup1=0;
    if (!epoch || copied!=8 || pending_before || pending_after ||
        !tt_setup_matches(epoch,before)) return 0;
    capture->setup0=setup0;
    capture->setup1=setup1;
    capture->generation=before;
    return 1;
}
static inline int tt_setup_capture_matches(const struct tt_setup_capture *capture,
        const struct tt_setup_epoch *epoch, unsigned pending_setup,
        uint32_t setup0,uint32_t setup1) {
    return capture && epoch && !pending_setup &&
        tt_setup_matches(epoch,capture->generation) &&
        capture->setup0==setup0 && capture->setup1==setup1;
}
static inline int tt_reader_dispatch_captured(
        const struct tt_reader_backend *backend,
        const struct tt_setup_capture *capture, const struct tt_setup_epoch *epoch,
        unsigned pending_setup, uint32_t setup0, uint32_t setup1,
        uint32_t phase, uint8_t *data, size_t received, size_t capacity,
        uint16_t *actual) {
    uint32_t command=setup0>>16;
    if (((setup0>>8)&255)!=0x69 || command<TT_USB_OPEN || command>TT_USB_RESULT)
        return 0;
    if (!tt_setup_capture_matches(capture,epoch,pending_setup,setup0,setup1)) {
        if (actual) *actual=0;
        return -1;
    }
    return tt_reader_dispatch(backend,setup0,setup1,phase,data,received,capacity,actual);
}
#endif
