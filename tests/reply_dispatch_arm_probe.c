/* Offline integration only. Requires privileged hook execution, completed
 * borrowed receive storage and globally partitioned IDs. No NMI/HardFault
 * lifecycle producer. All lifecycle callers must share this exclusion.
 * Counter units are raw stock ticks, not a claimed wall-clock duration.
 */
#include "tt-borrowed-reply.h"
#include "tt-reader-critical.h"
extern struct tt_read_lifecycle tt_probe_state;

enum tt_reply_route tt_probe_reply_dispatch(uint32_t context,
        const volatile uint8_t *record, const volatile uint8_t *payload,
        uint32_t capacity) {
    uint32_t mask = tt_reader_enter();
    uint32_t now = tt_reader_now();
    enum tt_reply_route result = tt_borrowed_reply_route(&tt_probe_state,
        now, context, record, (uint32_t)(uintptr_t)payload, payload, capacity);
    tt_reader_leave(mask);
    return result;
}
