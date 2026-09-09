/* Offline eight-argument guard, not stock callback dispatch. Fixed scalar
 * pointers do not establish buffer ownership/capacity. Caller proves both.
 * Shared IRQ exclusion protects software capture, not hardware DMA or NMI. */
#include "../firmware/tt-flash-metadata-request.h"
#include "../firmware/tt-reader-captured-dispatch.h"
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_setup_capture tt_metadata_capture;
#ifdef TT_METADATA_PUBLICATION
#include "../firmware/tt-metadata-publication.h"
extern struct tt_metadata_publication tt_metadata_publication;
extern int tt_metadata_commit_probe(uint32_t, int);
#endif
extern int tt_flash_metadata_aligned_entry(uintptr_t, uint32_t, uint32_t,
    uint32_t, uint8_t *, uint16_t *, uint32_t, uint32_t);
__attribute__((section(".metadata_guard")))
int tt_flash_metadata_guard_probe(uintptr_t context, uint32_t setup0,
        uint32_t setup1, uint32_t phase, uint8_t *data, uint16_t *actual,
        uint32_t capacity, uint32_t received) {
    int result = tt_flash_metadata_request(context, setup0, setup1, phase,
        (uintptr_t)data, (uintptr_t)actual, capacity, received);
    if (result != TT_FLASH_ADMIT) return result;
    uint32_t mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
#ifdef TT_METADATA_PUBLICATION
    tt_metadata_publication_begin(&tt_metadata_publication);
    uint32_t original_generation = tt_metadata_epoch.current;
#endif
    unsigned pending = *(volatile const uint32_t *)(uintptr_t)0x400061ac;
    result = TT_FLASH_REJECT;
    if (tt_setup_capture_matches(&tt_metadata_capture, &tt_metadata_epoch,
                                pending, setup0, setup1))
        result = tt_flash_metadata_aligned_entry(context, setup0, setup1,
            phase, data, actual, capacity, received);
#ifdef TT_METADATA_PUBLICATION
    result = tt_metadata_commit_probe(original_generation, result) ?
        TT_FLASH_ADMIT : TT_FLASH_REJECT;
#endif
    __asm__ volatile("dmb sy\n msr primask, %0"::"r"(mask):"memory");
    return result;
}
