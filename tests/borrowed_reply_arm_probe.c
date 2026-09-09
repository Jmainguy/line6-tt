/* Offline sizing only. now must come from a verified clock in the same units
 * as submit/timeout. Caller serializes the whole call. Neither requirement
 * is supplied by this wrapper, which is not connected to the receive hook.
 */
#include "tt-borrowed-reply.h"
extern struct tt_read_lifecycle tt_probe_state;

enum tt_reply_route tt_probe_borrowed_route(uint32_t now, uint32_t context,
        const volatile uint8_t *record, const volatile uint8_t *payload,
        uint32_t capacity) {
    return tt_borrowed_reply_route(&tt_probe_state, now, context, record,
                                  (uint32_t)(uintptr_t)payload, payload, capacity);
}
