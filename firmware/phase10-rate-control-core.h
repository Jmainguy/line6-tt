#ifndef PHASE10_RATE_CONTROL_CORE_H
#define PHASE10_RATE_CONTROL_CORE_H

#include <stdint.h>

enum tt_rate_hz {
    TT_RATE_48K = 48000u,
    TT_RATE_96K = 96000u,
    TT_RATE_192K = 192000u,
};

enum tt_rate_result {
    TT_RATE_OK = 0,
    TT_RATE_INVALID = 1,
    TT_RATE_BUSY = 2,
    TT_RATE_QUIESCE_FAILED = 3,
    TT_RATE_RESET_FAILED = 4,
    TT_RATE_BRIDGE_FAILED = 5,
    TT_RATE_CLOCK_FAILED = 6,
    TT_RATE_RESTART_FAILED = 7,
    TT_RATE_RELEASE_FAILED = 8,
    TT_RATE_RESUME_FAILED = 9,
    TT_RATE_ROLLBACK_FAILED = 10,
};

struct tt_rate_ops {
    int (*quiesce)(void *context);
    int (*codec_reset)(void *context, int asserted);
    int (*bridge_write_readback)(void *context, uint8_t state);
    int (*install_rate)(void *context, uint32_t rate_hz);
    int (*restart_clocks)(void *context);
    int (*resume)(void *context);
};

struct tt_rate_control {
    uint32_t current_hz;
    uint32_t requested_hz;
    uint32_t epoch;
    uint32_t completed_epoch;
    uint32_t primary_error;
    uint32_t rollback_error;
    uint8_t busy;
    uint8_t codec_reset_asserted;
    uint8_t bridge_state;
};

uint8_t tt_rate_bridge_state(uint32_t rate_hz);
int tt_rate_transition(struct tt_rate_control *control,
                       const struct tt_rate_ops *ops,
                       void *context,
                       uint32_t rate_hz);

#endif
