/* Offline publication policy. All producer/consumer calls require common
 * exclusion and one task owner. This does NOT perform or authorize MMIO by
 * itself; prime-time exclusion, descriptor ownership and DMA remain external.
 * Initialize once per proven hardware lifetime; never reset to retry a token.
 */
#ifndef TT_METADATA_PUBLICATION_H
#define TT_METADATA_PUBLICATION_H
#include "tt-reader-captured-dispatch.h"
#include "tt-flash-metadata-request.h"

struct tt_metadata_publication { uint32_t generation, armed; };
/* Revoke before beginning any new snapshot write; retain replay high-water. */
static inline void tt_metadata_publication_begin(struct tt_metadata_publication *p) {
    if (p) p->armed = 0;
}
/* generation must be captured BEFORE snapshot production, not minted here.
 * A failed/duplicate publication also revokes any older armed response. */
static inline int tt_metadata_publication_commit(struct tt_metadata_publication *p,
        const struct tt_setup_capture *capture, const struct tt_setup_epoch *epoch,
        uint32_t pending, uint32_t generation, int snapshot_result) {
    if (!p) return 0;
    p->armed = 0;
    if (snapshot_result != 1 || !epoch || generation <= p->generation ||
        !tt_setup_matches(epoch, generation) ||
        !tt_setup_capture_matches(capture, epoch, pending, 0x002a69c0u,
                                 TT_FLASH_METADATA_SIZE << 16)) return 0;
    p->generation = generation;
    p->armed = 1;
    return 1;
}
/* Call only for a metadata-owned prime attempt. Consume even a failed attempt;
 * retry requires a new SETUP/snapshot, never clearing/reusing the generation.
 * Do not release exclusion between this check and the bounded hardware step.
 */
static inline int tt_metadata_publication_take(struct tt_metadata_publication *p,
        const struct tt_setup_capture *capture, const struct tt_setup_epoch *epoch,
        uint32_t pending, uintptr_t context, uint32_t endpoint, uintptr_t data,
        uint32_t length) {
    if (!p) return 0;
    uint32_t armed = p->armed;
    p->armed = 0;
    return armed == 1 && epoch && tt_setup_matches(epoch, p->generation) &&
        tt_setup_capture_matches(capture, epoch, pending, 0x002a69c0u,
                                 TT_FLASH_METADATA_SIZE << 16) &&
        context == TT_USB_CONTEXT && endpoint == 0x80u &&
        data == TT_USB_EP0_IN_BUFFER && length == TT_FLASH_METADATA_SIZE;
}
#endif
