#ifndef PHASE8_CONTROL_CORE_H
#define PHASE8_CONTROL_CORE_H
#include <stdint.h>

struct tt_pulse_result {
    uint32_t original;
    uint32_t requested;
    int32_t set_status;
    uint32_t set_shadow;
    int32_t restore_status;
    uint32_t restored_shadow;
};

struct tt_boolean_group_result {
    uint32_t original_mask;
    uint32_t set_verified_mask;
    uint32_t restore_verified_mask;
    int32_t first_set_error;
    int32_t first_restore_error;
};

typedef int32_t (*tt_property_write_fn)(uint32_t, uint32_t, uint32_t);
typedef void (*tt_delay_fn)(uint32_t);

uint32_t tt_bounded_boolean_pulse(volatile uint8_t *shadow, uint32_t property,
    uint32_t requested, uint32_t ticks, tt_property_write_fn write_property,
    tt_delay_fn delay, struct tt_pulse_result *result);
uint32_t tt_bounded_boolean_group_disable(volatile uint8_t *shadows,
    const uint32_t *properties, uint32_t count, uint32_t ticks,
    tt_property_write_fn write_property, tt_delay_fn delay,
    struct tt_boolean_group_result *result);
#endif
