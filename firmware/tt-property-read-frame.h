/* Offline encoder with an internal allowlist interface. Policy records MUST
 * come from verified firmware-owned scalar bindings, never USB request bytes.
 * No live policy entries are approved by this header. An empty policy denies
 * all requests. Caller serializes binding invalidation with encoding/submission.
 */
#ifndef TT_PROPERTY_READ_FRAME_H
#define TT_PROPERTY_READ_FRAME_H
#include <stdint.h>
struct tt_scalar_read_binding {
    uint32_t object_handle, wire_property_id, enabled_scalar;
};

/* Host-facing choice is a bounded selector, not an opcode/handle/property.
 * On failure output is unchanged. ID reservation is a separate prerequisite.
 * Policy shape/type validity does not prove a binding still exists remotely.
 */
static inline int tt_property_read_frame(uint8_t out[16], uint32_t id,
    const struct tt_scalar_read_binding *policy, uint32_t count,
    uint32_t selector) {
    if (!policy || count > 16 || selector >= count ||
        id < 0x80000000u || id == UINT32_MAX) return 0;
    const struct tt_scalar_read_binding *binding = &policy[selector];
    if (binding->enabled_scalar != 1) return 0;
    uint32_t words[4] = {0x08000002u, id, binding->object_handle,
                         binding->wire_property_id};
    for (uint32_t i = 0; i < 4; ++i)
        for (uint32_t j = 0; j < 4; ++j)
            out[i * 4 + j] = (uint8_t)(words[i] >> (j * 8));
    return 1;
}
#endif
