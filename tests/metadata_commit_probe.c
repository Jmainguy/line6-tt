/* Offline producer commit. Caller holds shared IRQ exclusion through this
 * call, including snapshot generation capture and output publication. */
#include "../firmware/tt-metadata-publication.h"
extern struct tt_setup_epoch tt_metadata_epoch;
extern struct tt_setup_capture tt_metadata_capture;
struct tt_metadata_publication tt_metadata_publication
    __attribute__((section(".metadata_publication"))) = {0};
__attribute__((section(".metadata_commit")))
int tt_metadata_commit_probe(uint32_t original_generation, int result) {
    uint32_t pending = *(volatile const uint32_t *)(uintptr_t)0x400061ac;
    return tt_metadata_publication_commit(&tt_metadata_publication,
        &tt_metadata_capture, &tt_metadata_epoch, pending, original_generation, result);
}
