#ifndef TT_MODEL_REPLY_H
#define TT_MODEL_REPLY_H
#include <stdint.h>

enum tt_model_reply_result {
    TT_MODEL_REPLY_STOCK = 0,
    TT_MODEL_REPLY_COMPLETE = 1,
    TT_MODEL_REPLY_ERROR = 2,
    TT_MODEL_REPLY_IGNORED = 3,
    TT_MODEL_REPLY_MALFORMED = 4
};

/* Validate the normalized 16-byte receive record synchronously.  A successful
 * model-load acknowledgement has no payload.  Negative peer status is owned
 * and terminal; positive byte counts are malformed for this operation. */
static inline enum tt_model_reply_result tt_model_reply_route(
    uint32_t owned_id, uint32_t context, const volatile uint8_t *record,
    uint32_t payload_base, const volatile uint8_t *payload,
    uint32_t capacity, int32_t *error) {
    if (context != 0x10003f60u) return TT_MODEL_REPLY_STOCK;
    if (!record) return TT_MODEL_REPLY_MALFORMED;
    uint8_t copy[16];
    for (uint32_t i = 0; i < 16; ++i) copy[i] = record[i];
    uint32_t id = (uint32_t)copy[0] | (uint32_t)copy[1] << 8 |
        (uint32_t)copy[2] << 16 | (uint32_t)copy[3] << 24;
    if (id < 0x80000000u || id == UINT32_MAX) return TT_MODEL_REPLY_STOCK;
    if (id != owned_id) return TT_MODEL_REPLY_IGNORED;
    uint32_t status = (uint32_t)copy[4] | (uint32_t)copy[5] << 8 |
        (uint32_t)copy[6] << 16 | (uint32_t)copy[7] << 24;
    uint32_t base = (uint32_t)copy[8] | (uint32_t)copy[9] << 8 |
        (uint32_t)copy[10] << 16 | (uint32_t)copy[11] << 24;
    uint32_t cap = (uint32_t)copy[12] | (uint32_t)copy[13] << 8 |
        (uint32_t)copy[14] << 16 | (uint32_t)copy[15] << 24;
    if (!error || !payload || capacity != 512 ||
        payload_base > UINT32_MAX - 511u || base != payload_base || cap != 512)
        return TT_MODEL_REPLY_MALFORMED;
    if (status & 0x80000000u) {
        *error = (int32_t)status;
        return TT_MODEL_REPLY_ERROR;
    }
    if (status != 0) return TT_MODEL_REPLY_MALFORMED;
    *error = 0;
    return TT_MODEL_REPLY_COMPLETE;
}
#endif
