#include "../firmware/tt-metadata-descriptor.h"
#ifdef TT_METADATA_DESCRIPTOR_SECTION
__attribute__((section(".metadata_descriptor")))
#endif
int tt_metadata_descriptor_probe(uint32_t *out, size_t words) {
    return tt_metadata_descriptor_prepare(out, words);
}
