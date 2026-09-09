/* Fixed read-only policy for the first Linux USB output/mute controls.
 * Offline candidate only: this header does not discover or retain Root.
 * The caller must supply a freshly validated Root handle while holding the
 * same exclusion used by session prepare, submit, completion and revocation.
 */
#ifndef TT_PRIORITY_CONTROL_POLICY_H
#define TT_PRIORITY_CONTROL_POLICY_H
#include "tt-property-read-frame.h"
#include "tt-reader-session-wire.h"
#include "tt-read-host-transaction.h"

enum tt_priority_control_selector {
    TT_CONTROL_MAIN_OUT_L = 0,
    TT_CONTROL_MAIN_OUT_R = 1,
    TT_CONTROL_AMP_OUT = 2,
    TT_CONTROL_HEADPHONE = 3,
    TT_CONTROL_GUIT_ENABLE = 4,
    TT_CONTROL_COUNT = 5
};

/* Root wire IDs are fixed stock catalog evidence. A zero handle is never a
 * valid publication. Output storage is left unchanged on failure so callers
 * cannot accidentally replace a previously revoked policy with partial data.
 */
#ifdef TT_PRIORITY_POLICY_SPLIT
#define TT_PRIORITY_BUILD_ATTR static __attribute__((noinline,section(".root_policy_lifecycle_build")))
#define TT_PRIORITY_ACTIVATE_ATTR static __attribute__((noinline,section(".root_policy_lifecycle_validate")))
#define TT_PRIORITY_DESCRIPTOR_ATTR static __attribute__((noinline,section(".root_policy_lifecycle_descriptor")))
#else
#define TT_PRIORITY_BUILD_ATTR static inline
#define TT_PRIORITY_ACTIVATE_ATTR static inline
#define TT_PRIORITY_DESCRIPTOR_ATTR static inline
#endif
TT_PRIORITY_BUILD_ATTR int tt_priority_control_policy_build(
        struct tt_scalar_read_binding out[TT_CONTROL_COUNT],
        uint32_t *count, uint32_t validated_root_handle) {
    if (!out || !count || !validated_root_handle) return 0;
    static const uint32_t wire_ids[TT_CONTROL_COUNT] = {2, 5, 6, 7, 3};
    struct tt_scalar_read_binding next[TT_CONTROL_COUNT];
    for (uint32_t i = 0; i < TT_CONTROL_COUNT; ++i) {
        next[i].object_handle = validated_root_handle;
        next[i].wire_property_id = wire_ids[i];
        next[i].enabled_scalar = 1;
    }
    for (uint32_t i = 0; i < TT_CONTROL_COUNT; ++i) out[i] = next[i];
    *count = TT_CONTROL_COUNT;
    return 1;
}

struct tt_runtime_property_descriptor {
    uint32_t catalog_key;
    uint8_t tag;
    uint8_t padding[3];
    uint32_t wire_property_id;
    uint32_t minimum_bits;
    uint32_t maximum_bits;
};

TT_PRIORITY_DESCRIPTOR_ATTR int tt_priority_control_descriptors_valid(
        uint32_t descriptor_pointer,
        const struct tt_runtime_property_descriptor *descriptors,
        uint32_t descriptor_count) {
    static const uint32_t keys[8] = {
        0x25du, 0x399u, 0x25fu, 0x260u, 0x39au, 0x39bu, 0x261u, 0x262u
    };
    static const uint8_t tags[8] = {3, 1, 2, 3, 1, 1, 1, 3};
    if (!descriptors || descriptor_pointer != 0x10006940u ||
        descriptor_count != 8) return 0;
    for (uint32_t i = 0; i < 8; ++i) {
        if (descriptors[i].catalog_key != keys[i] ||
            descriptors[i].tag != tags[i] ||
            descriptors[i].padding[0] || descriptors[i].padding[1] ||
            descriptors[i].padding[2] ||
            descriptors[i].wire_property_id != i + 1) return 0;
    }
    return 1;
}

/* Publish the initial boot generation only. All arguments are trusted copies
 * acquired under the reader's common exclusion after the complete stock
 * service initializer returned success. Runtime pointers are compared but
 * never followed here. A used/closed reader cannot be reopened or republished.
 */
TT_PRIORITY_ACTIVATE_ATTR int tt_priority_control_policy_activate_initial(
        struct tt_scalar_read_binding out[TT_CONTROL_COUNT], uint32_t *count,
        const struct tt_reader_session *session,
        const struct tt_read_lifecycle *read,
        const struct tt_host_read_transaction *journal,
        uint32_t root_pointer, uint32_t service_root_pointer,
        uint32_t root_parent, uint32_t root_catalog_marker,
        uint32_t root_peer_handle, uint32_t descriptor_pointer,
        const struct tt_runtime_property_descriptor *descriptors,
        uint32_t descriptor_count) {
    if (!out || !count || !session || !read || !journal || !descriptors ||
        session->phase != TT_SESSION_UNBOUND || read->phase != TT_READ_IDLE ||
        read->request_id || read->high_water_id || read->started ||
        read->timeout || read->error || read->value_bits ||
        journal->token || journal->selector || journal->timeout ||
        journal->request_id || *count || !root_pointer ||
        root_pointer != service_root_pointer || root_parent ||
        root_catalog_marker != UINT32_MAX || !root_peer_handle ||
        !tt_priority_control_descriptors_valid(descriptor_pointer,descriptors,
            descriptor_count)) return 0;
    return tt_priority_control_policy_build(out, count, root_peer_handle);
}
#undef TT_PRIORITY_BUILD_ATTR
#undef TT_PRIORITY_ACTIVATE_ATTR
#undef TT_PRIORITY_DESCRIPTOR_ATTR
#endif
