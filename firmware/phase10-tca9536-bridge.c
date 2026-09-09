#include "phase10-tca9536-bridge.h"

#define TCA9536_ADDRESS 0x41u
#define TCA9536_INPUT 0x00u
#define TCA9536_OUTPUT 0x01u
#define TCA9536_CONFIG 0x03u
#define TCA9536_SPECIAL 0x50u
#define TCA9536_PULLUPS_DISABLED 0x40u
#define TCA9536_P0_P1_OUTPUTS 0xfcu

static int valid_state(uint8_t state) {
    return state == 0u || state == 1u || state == 3u;
}

static int program_and_verify(struct tt_tca9536_bridge *bridge,
                              uint8_t state,
                              uint8_t *error) {
    uint8_t input = 0xffu;
    if (!bridge->ops->write_reg(bridge->bus_context, bridge->address,
                               TCA9536_OUTPUT, state)) {
        *error = TT_TCA9536_TARGET_WRITE_FAILED;
        return 0;
    }
    if (!bridge->ops->write_reg(bridge->bus_context, bridge->address,
                               TCA9536_SPECIAL, TCA9536_PULLUPS_DISABLED)) {
        *error = TT_TCA9536_PULL_DISABLE_FAILED;
        return 0;
    }
    if (!bridge->ops->write_reg(bridge->bus_context, bridge->address,
                               TCA9536_CONFIG, TCA9536_P0_P1_OUTPUTS)) {
        *error = TT_TCA9536_CONFIG_FAILED;
        return 0;
    }
    if (!bridge->ops->read_reg(bridge->bus_context, bridge->address,
                              TCA9536_INPUT, &input)) {
        *error = TT_TCA9536_READ_FAILED;
        return 0;
    }
    bridge->last_readback = input;
    if ((input & 3u) != state) {
        *error = TT_TCA9536_READBACK_MISMATCH;
        return 0;
    }
    *error = TT_TCA9536_OK;
    return 1;
}

void tt_tca9536_bridge_init(struct tt_tca9536_bridge *bridge,
                            const struct tt_tca9536_bus_ops *ops,
                            void *bus_context) {
    if (!bridge) return;
    bridge->ops = ops;
    bridge->bus_context = bus_context;
    bridge->address = TCA9536_ADDRESS;
    bridge->committed_state = 0u;
    bridge->last_readback = 0xffu;
    bridge->primary_error = TT_TCA9536_OK;
    bridge->recovery_error = TT_TCA9536_OK;
}

int tt_tca9536_bridge_write_readback(void *context, uint8_t state) {
    struct tt_tca9536_bridge *bridge = context;
    uint8_t prior;
    uint8_t error = TT_TCA9536_OK;
    uint8_t recovery = TT_TCA9536_OK;

    if (!bridge || !bridge->ops || !bridge->ops->write_reg ||
        !bridge->ops->read_reg || !valid_state(state)) {
        if (bridge) bridge->primary_error = TT_TCA9536_INVALID_STATE;
        return 0;
    }
    prior = bridge->committed_state;
    bridge->primary_error = TT_TCA9536_OK;
    bridge->recovery_error = TT_TCA9536_OK;
    if (program_and_verify(bridge, state, &error)) {
        bridge->committed_state = state;
        return 1;
    }

    bridge->primary_error = error;
    if (!program_and_verify(bridge, prior, &recovery))
        bridge->recovery_error = TT_TCA9536_RECOVERY_FAILED;
    else
        bridge->committed_state = prior;
    return 0;
}
