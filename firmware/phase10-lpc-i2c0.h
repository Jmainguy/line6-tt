#ifndef PHASE10_LPC_I2C0_H
#define PHASE10_LPC_I2C0_H

#include <stdint.h>

enum tt_lpc_i2c0_result {
    TT_LPC_I2C0_OK = 0,
    TT_LPC_I2C0_INVALID = 1,
    TT_LPC_I2C0_PRECONDITION = 2,
    TT_LPC_I2C0_TIMEOUT = 3,
    TT_LPC_I2C0_STATUS = 4,
    TT_LPC_I2C0_RESTORE = 5,
};

struct tt_lpc_i2c0 {
    volatile uint32_t *registers;
    volatile uint32_t *pin_config;
    uint32_t wait_limit;
    uint8_t last_error;
    uint8_t last_status;
};

void tt_lpc_i2c0_init(struct tt_lpc_i2c0 *bus);
int tt_lpc_i2c0_write_reg(void *context, uint8_t address, uint8_t reg, uint8_t value);
int tt_lpc_i2c0_read_reg(void *context, uint8_t address, uint8_t reg, uint8_t *value);

#endif
