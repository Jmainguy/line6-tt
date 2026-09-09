/* Offline eight-argument custom ABI, not the stock callback ABI.
 * uint64_t AAPCS return: r1=claimed, r0=stock result. The future assembly
 * dispatcher MUST branch on r1 before returning r0 or taking legacy fallback.
 * No writes through an untrusted actual pointer on rejection; stock clears
 * its own actual field after receiving zero. Buffer ownership remains external.
 */
#include <stdint.h>
extern int tt_flash_metadata_guard_probe(uintptr_t, uint32_t, uint32_t,
    uint32_t, uint8_t *, uint16_t *, uint32_t, uint32_t);
__attribute__((section(".metadata_result")))
uint64_t tt_flash_metadata_result_probe(uintptr_t context, uint32_t setup0,
        uint32_t setup1, uint32_t phase, uint8_t *data, uint16_t *actual,
        uint32_t capacity, uint32_t received) {
    int result = tt_flash_metadata_guard_probe(context, setup0, setup1,
        phase, data, actual, capacity, received);
    if (!result) return 0;
    return (UINT64_C(1) << 32) | (uint32_t)(result == 1);
}
