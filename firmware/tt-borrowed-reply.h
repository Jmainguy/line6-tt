/* Offline adapter for the specific completed receive at 10082fe8.
 * Caller owns coherent record[16] and the actual 512-byte stack payload,
 * establishes the global ID partition, and serializes lifecycle access.
 * base is the numeric address of payload, NOT a pointer taken from record.
 * No supplied pointer is retained; no stock completion is called here.
 * Required upstream gate: validate original owned scalar wire count == 1
 * before stock 10082698 shifts it left. Normalized length 4 cannot distinguish
 * count 1 from 0x40000001. Existing late-hook plumbing lacks that gate.
 */
#ifndef TT_BORROWED_REPLY_H
#define TT_BORROWED_REPLY_H
#include "tt-owned-reply.h"

static inline enum tt_reply_route tt_borrowed_reply_route(
    struct tt_read_lifecycle *state, uint32_t now, uint32_t context,
    const volatile uint8_t *record, uint32_t base,
    const volatile uint8_t *payload, uint32_t capacity) {
    if (context != 0x10003f60u) return TT_REPLY_STOCK;
    if (!record) return TT_REPLY_INVALID_RECORD;
    uint8_t copy[16];
    for (unsigned i = 0; i < 16; ++i) copy[i] = record[i];
    uint32_t id = tt_reply_word(copy);
    if (id < 0x80000000u || id == UINT32_MAX) return TT_REPLY_STOCK;
    if (!state) return TT_REPLY_OWNED_MALFORMED;
    if (id != state->request_id) return TT_REPLY_OWNED_IGNORED;
    uint32_t status = tt_reply_word(copy + 4), value = 0;
    int32_t error = 0;
    if (status & 0x80000000u) {
        error = -1 - (int32_t)(~status);
    } else {
        /* Stock sets this exact buffer/capacity before receiving, and the
         * inspected normalizer does not change them. Do not accept offsets
         * or follow record+8 even when a generic snapshot parser would.
         */
        if (status != 4 || capacity != 512 || !payload ||
            base > UINT32_MAX - 511u || tt_reply_word(copy + 8) != base ||
            tt_reply_word(copy + 12) != 512) return TT_REPLY_OWNED_MALFORMED;
        uint8_t scalar[4];
        for (unsigned i = 0; i < 4; ++i) scalar[i] = payload[i];
        value = tt_reply_word(scalar);
    }
    return tt_read_reply(state, now, id, error, value) ?
        TT_REPLY_OWNED_COMPLETED : TT_REPLY_OWNED_IGNORED;
}
#endif
