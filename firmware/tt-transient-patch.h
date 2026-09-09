#ifndef TT_TRANSIENT_PATCH_H
#define TT_TRANSIENT_PATCH_H
#include <stdint.h>

#define TT_TRANSIENT_PATCH_MAX 8u
#define TT_TRANSIENT_PATCH_BYTES_MAX 16u

struct tt_transient_patch {
    volatile uint8_t *address;
    uint8_t length;
    uint8_t expected[TT_TRANSIENT_PATCH_BYTES_MAX];
    uint8_t replacement[TT_TRANSIENT_PATCH_BYTES_MAX];
};

struct tt_transient_patch_result {
    uint32_t checked_mask;
    uint32_t installed_mask;
    uint32_t restored_mask;
    uint32_t failed_index;
};

typedef uint32_t (*tt_patch_enter_critical_fn)(void);
typedef void (*tt_patch_leave_critical_fn)(uint32_t saved);
typedef void (*tt_patch_barrier_fn)(void);

uint32_t tt_transient_patch_install(
    const struct tt_transient_patch *patches, uint32_t count,
    tt_patch_enter_critical_fn enter, tt_patch_leave_critical_fn leave,
    tt_patch_barrier_fn barrier, struct tt_transient_patch_result *result);

uint32_t tt_transient_patch_restore(
    const struct tt_transient_patch *patches, uint32_t count,
    tt_patch_enter_critical_fn enter, tt_patch_leave_critical_fn leave,
    tt_patch_barrier_fn barrier, struct tt_transient_patch_result *result);
#endif
