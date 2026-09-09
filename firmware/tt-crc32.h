#ifndef TT_CRC32_H
#define TT_CRC32_H
#include <stdint.h>

/* Reflected CRC-32 state update; no implicit initial/final complement. */
#if defined(MONITOR_HOST_TEST) || defined(TT_CRC_IMPLEMENTATION)
#ifdef MONITOR_HOST_TEST
static
#endif
uint32_t
tt_crc_update(uint32_t crc, const uint8_t *p, uint32_t n) {
    while (n--) {
        crc ^= *p++;
        for (uint32_t bit = 0; bit != 8; ++bit)
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
    }
    return crc;
}
#else
uint32_t tt_crc_update(uint32_t crc, const uint8_t *p, uint32_t n);
#endif
#endif
