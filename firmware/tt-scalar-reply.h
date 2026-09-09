/* Experimental offline-tested parser; not linked into device firmware.
 * Input is the original wire frame, NOT 0x10082666's normalized record.
 * Parsing does not reserve IDs, route replies or authorize a state change.
 */
#ifndef TT_SCALAR_REPLY_H
#define TT_SCALAR_REPLY_H
#include <stdint.h>
#include <stddef.h>
struct tt_scalar_reply { uint32_t id; int32_t error; uint32_t value; };
static inline uint32_t tt_reply_word(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 |
           (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static inline int tt_scalar_reply_parse(const uint8_t *data, size_t length,
                                        struct tt_scalar_reply *out) {
    if (!data || !out || (length != 8 && length != 12)) return 0;
    uint32_t id = tt_reply_word(data), status = tt_reply_word(data + 4);
    if (!id || id == UINT32_MAX) return 0;
    struct tt_scalar_reply parsed = {id, 0, 0};
    if (status & 0x80000000u) {
        if (length != 8) return 0;
        parsed.error = -1 - (int32_t)(~status);
    } else {
        if (status != 1 || length != 12) return 0;
        parsed.value = tt_reply_word(data + 8);
    }
    *out = parsed;
    return 1;
}

/* Validate a COPIED 16-byte LPC reply record against a separately supplied
 * bounded receive-buffer snapshot. Addresses are numbers, never dereferenced.
 * Caller must establish that record and snapshot belong to the same completed
 * receive and that base is the actual buffer address. Not a live hook adapter.
 */
static inline int tt_scalar_reply_normalized(const uint8_t *record, size_t length,
        uint32_t base, const uint8_t *snapshot, size_t snapshot_length,
        struct tt_scalar_reply *out) {
    if (!record || !out || length != 16 || snapshot_length > 512) return 0;
    uint32_t id = tt_reply_word(record), status = tt_reply_word(record + 4);
    if (!id || id == UINT32_MAX) return 0;
    struct tt_scalar_reply parsed = {id, 0, 0};
    if (status & 0x80000000u) {
        parsed.error = -1 - (int32_t)(~status);
    } else {
        uint32_t address = tt_reply_word(record + 8);
        uint32_t capacity = tt_reply_word(record + 12);
        if (status != 4 || !snapshot || address < base ||
            snapshot_length > (uint64_t)UINT32_MAX + 1 - base) return 0;
        uint32_t offset = address - base;
        if (offset > snapshot_length || capacity < 4 ||
            capacity > snapshot_length - offset) return 0;
        parsed.value = tt_reply_word(snapshot + offset);
    }
    *out = parsed;
    return 1;
}
#endif
