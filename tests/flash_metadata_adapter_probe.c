/* Offline composition only. No stock hook or USB dispatch calls this.
 * Caller must independently establish callback provenance/buffer ownership.
 * OTHER and REJECT leave even the actual-length field untouched. */
#include "../firmware/tt-flash-metadata-request.h"
extern unsigned tt_flash_metadata_probe(uint8_t *, unsigned);
__attribute__((section(".metadata_adapter")))
int tt_flash_metadata_admit_probe(uintptr_t context, uint32_t setup0,
        uint32_t setup1, uint32_t phase, uint8_t *data, uint16_t *actual,
        uint32_t capacity, uint32_t received) {
    enum tt_flash_request decision = tt_flash_metadata_request(context,
        setup0, setup1, phase, (uintptr_t)data, (uintptr_t)actual,
        capacity, received);
    if (decision != TT_FLASH_ADMIT) return decision;
    if (tt_flash_metadata_probe(data, TT_FLASH_METADATA_SIZE) !=
            TT_FLASH_METADATA_SIZE) return TT_FLASH_REJECT;
    *actual = TT_FLASH_METADATA_SIZE;
    return TT_FLASH_ADMIT;
}
