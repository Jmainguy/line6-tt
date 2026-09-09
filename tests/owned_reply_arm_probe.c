/* Offline sizing wrapper; no stock receive hook calls this. */
#include "tt-owned-reply.h"
extern struct tt_read_lifecycle tt_probe_state;

enum tt_reply_route tt_probe_route(uint32_t now, const uint8_t *record,
        size_t record_length, uint32_t buffer_base,
        const uint8_t *snapshot, size_t snapshot_length) {
    return tt_owned_reply_route(&tt_probe_state, now, record, record_length,
                                buffer_base, snapshot, snapshot_length);
}
