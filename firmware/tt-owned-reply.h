/* Offline adapter component, not installed.
 * Invoke only after a coherent, complete stock receive and only when the
 * proposed ID partition has been established for every producer in a clean
 * epoch. Serialize with lifecycle operations; no locks are supplied here.
 * No device address is dereferenced: record and snapshot are owned copies.
 * Caller must also establish original scalar wire count == 1 before stock's
 * 32-bit shift at 10082698; normalized status == 4 alone is insufficient.
 */
#ifndef TT_OWNED_REPLY_H
#define TT_OWNED_REPLY_H
#include "tt-read-lifecycle.h"
#include "tt-scalar-reply.h"

enum tt_reply_route {
    TT_REPLY_INVALID_RECORD = -1,
    TT_REPLY_STOCK = 0,
    TT_REPLY_OWNED_IGNORED = 1,
    TT_REPLY_OWNED_COMPLETED = 2,
    TT_REPLY_OWNED_MALFORMED = 3
};

/* STOCK is the only result authorizing continuation to stock completion.
 * All owned IDs stay excluded even after timeout/disconnect/exhaustion.
 * Do not use this classifier before the global partition gate passes.
 */
static inline enum tt_reply_route tt_owned_reply_route(
        struct tt_read_lifecycle *state, uint32_t now,
        const uint8_t *record, size_t record_length,
        uint32_t buffer_base, const uint8_t *snapshot, size_t snapshot_length) {
    if (!record || record_length != 16) return TT_REPLY_INVALID_RECORD;
    uint32_t id = tt_reply_word(record);
    if (id < UINT32_C(0x80000000) || id == UINT32_MAX) return TT_REPLY_STOCK;
    if (!state) return TT_REPLY_OWNED_MALFORMED;
    struct tt_scalar_reply parsed;
    if (!tt_scalar_reply_normalized(record, record_length, buffer_base,
                                    snapshot, snapshot_length, &parsed))
        return TT_REPLY_OWNED_MALFORMED;
    if (id != state->request_id) return TT_REPLY_OWNED_IGNORED;
    return tt_read_reply(state, now, parsed.id, parsed.error, parsed.value)
        ? TT_REPLY_OWNED_COMPLETED : TT_REPLY_OWNED_IGNORED;
}
#endif
