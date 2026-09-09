#ifndef PHASE10_CONTROL_CORE_H
#define PHASE10_CONTROL_CORE_H
#include <stdint.h>

struct tt_scalar_journal {
    uint32_t valid;
    uint32_t original;
    uint32_t applied;
    int32_t set_status;
    int32_t restore_status;
};

typedef int32_t (*tt_scalar_read_fn)(uint32_t selector, uint32_t *value);
typedef int32_t (*tt_scalar_write_fn)(uint32_t selector, uint32_t value);
typedef void (*tt_control_delay_fn)(uint32_t ticks);

enum {
    TT_CONTROL_OK = 0,
    TT_CONTROL_INVALID = 1,
    TT_CONTROL_READ_FAILED = 2,
    TT_CONTROL_WRITE_FAILED = 3,
    TT_CONTROL_READBACK_FAILED = 4,
    TT_CONTROL_COMPENSATION_FAILED = 5
};

uint32_t tt_scalar_set_journaled(struct tt_scalar_journal *journal,
    uint32_t selector, uint32_t target, uint32_t maximum, uint32_t delay_ticks,
    tt_scalar_read_fn read_value, tt_scalar_write_fn write_value,
    tt_control_delay_fn delay);

uint32_t tt_scalar_restore(struct tt_scalar_journal *journal,
    uint32_t selector, uint32_t maximum, uint32_t delay_ticks,
    tt_scalar_read_fn read_value, tt_scalar_write_fn write_value,
    tt_control_delay_fn delay);

#endif
