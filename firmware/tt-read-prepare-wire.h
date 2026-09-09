/* Offline exact-length command body decoder, not a USB/session gate. */
#ifndef TT_READ_PREPARE_WIRE_H
#define TT_READ_PREPARE_WIRE_H
#include <stdint.h>
#include <stddef.h>
struct tt_host_prepare_body { uint32_t token, selector, timeout; };
static inline uint32_t tt_prepare_le32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static inline int tt_prepare_decode(const uint8_t *data, size_t length,
                                    struct tt_host_prepare_body *out) {
    if (length != 16 || !data || tt_prepare_le32(data) != 0x31504452u) return 0;
    struct tt_host_prepare_body next = {tt_prepare_le32(data+4),
        tt_prepare_le32(data+8),tt_prepare_le32(data+12)};
    if (!next.token || next.selector >= 16 || !next.timeout || next.timeout >= 0x80000000u)
        return 0;
    *out = next;
    return 1;
}
#endif
