#ifndef PHASE10_TCA9536_BRIDGE_H
#define PHASE10_TCA9536_BRIDGE_H

#include <stdint.h>

enum tt_tca9536_result {
    TT_TCA9536_OK = 0,
    TT_TCA9536_INVALID_STATE = 1,
    TT_TCA9536_TARGET_WRITE_FAILED = 2,
    TT_TCA9536_PULL_DISABLE_FAILED = 3,
    TT_TCA9536_CONFIG_FAILED = 4,
    TT_TCA9536_READ_FAILED = 5,
    TT_TCA9536_READBACK_MISMATCH = 6,
    TT_TCA9536_RECOVERY_FAILED = 7,
};

struct tt_tca9536_bus_ops {
    int (*write_reg)(void *context, uint8_t address, uint8_t reg, uint8_t value);
    int (*read_reg)(void *context, uint8_t address, uint8_t reg, uint8_t *value);
};

struct tt_tca9536_bridge {
    const struct tt_tca9536_bus_ops *ops;
    void *bus_context;
    uint8_t address;
    uint8_t committed_state;
    uint8_t last_readback;
    uint8_t primary_error;
    uint8_t recovery_error;
};

void tt_tca9536_bridge_init(struct tt_tca9536_bridge *bridge,
                            const struct tt_tca9536_bus_ops *ops,
                            void *bus_context);
int tt_tca9536_bridge_write_readback(void *context, uint8_t state);

#endif
