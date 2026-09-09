/* Offline fixed-response descriptor preparation, NOT descriptor publication.
 * out must be private, writable, naturally aligned storage for eight words.
 * Never call on a live/controller-owned dTD. Caller must separately prove
 * ownership, generation, barriers and controller SETUP interlock before
 * copying/linking this image or priming EP0. No QH or MMIO access here.
 */
#ifndef TT_METADATA_DESCRIPTOR_H
#define TT_METADATA_DESCRIPTOR_H
#include <stddef.h>
#include <stdint.h>
#include "tt-flash-metadata-request.h"

static inline int tt_metadata_descriptor_prepare(uint32_t *out, size_t words) {
    if (!out || words < 8 || ((uintptr_t)out & 3u)) return 0;
    out[0] = 1; /* terminate next-dTD link */
    out[1] = (TT_FLASH_METADATA_SIZE << 16) | 0x8080u; /* IOC, active */
    out[2] = TT_USB_EP0_IN_BUFFER;
    out[3] = (TT_USB_EP0_IN_BUFFER + 0x1000u) & ~0xfffu;
    out[4] = out[3];
    out[5] = out[3];
    out[6] = out[3];
    out[7] = 0;
    return TT_FLASH_METADATA_SIZE;
}
#endif
