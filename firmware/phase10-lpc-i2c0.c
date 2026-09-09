#include "phase10-lpc-i2c0.h"

#include <stddef.h>

#define LPC_I2C0_BASE 0x400a1000u
#define LPC_SFSI2C0 0x40086c84u
#define LPC_I2C0_WAIT_LIMIT 1000000u

struct journal {
    uint32_t pin, con, dat, sclh, scll;
    uint8_t active;
};

static void barrier(void) {
#if defined(__arm__) || defined(__thumb__)
    __asm__ volatile("dsb\nisb" ::: "memory");
#endif
}

static int wait_si(struct tt_lpc_i2c0 *bus, uint8_t expected) {
    uint32_t count = 0;
    while (!(bus->registers[0] & 0x08u) && count++ < bus->wait_limit) {}
    if (!(bus->registers[0] & 0x08u)) {
        bus->last_error = TT_LPC_I2C0_TIMEOUT;
        return 0;
    }
    bus->last_status = (uint8_t)bus->registers[1];
    if (bus->last_status != expected) {
        bus->last_error = TT_LPC_I2C0_STATUS;
        return 0;
    }
    return 1;
}

static int begin(struct tt_lpc_i2c0 *bus, struct journal *saved) {
    saved->active = 0u;
    saved->pin = *bus->pin_config;
    saved->con = bus->registers[0];
    saved->dat = bus->registers[2];
    saved->sclh = bus->registers[4];
    saved->scll = bus->registers[5];
    if (saved->pin != 0u || saved->con != 0u || bus->registers[1] != 0xf8u ||
        saved->sclh != 4u || saved->scll != 4u) {
        bus->last_error = TT_LPC_I2C0_PRECONDITION;
        return 0;
    }
    saved->active = 1u;
    *bus->pin_config = 0x808u;
    bus->registers[6] = 0x6cu;
    bus->registers[4] = 900u;
    bus->registers[5] = 900u;
    bus->registers[0] = 0x40u;
    bus->registers[0] = 0x20u;
    barrier();
    return wait_si(bus, 0x08u);
}

static int send(struct tt_lpc_i2c0 *bus, uint8_t byte, uint8_t expected) {
    bus->registers[2] = byte;
    bus->registers[6] = 0x28u;
    barrier();
    return wait_si(bus, expected);
}

static int finish(struct tt_lpc_i2c0 *bus, const struct journal *saved) {
    uint32_t count = 0;
    int stop_ok;
    bus->registers[0] = 0x10u;
    bus->registers[6] = 0x08u;
    while ((bus->registers[0] & 0x10u) && count++ < bus->wait_limit) {}
    stop_ok = !(bus->registers[0] & 0x10u);
    bus->registers[6] = 0x64u;
    bus->registers[2] = saved->dat;
    bus->registers[4] = saved->sclh;
    bus->registers[5] = saved->scll;
    *bus->pin_config = saved->pin;
    barrier();
    if (*bus->pin_config != saved->pin || bus->registers[0] != saved->con ||
        bus->registers[2] != saved->dat || bus->registers[4] != saved->sclh ||
        bus->registers[5] != saved->scll) {
        bus->last_error = TT_LPC_I2C0_RESTORE;
        return 0;
    }
    if (!stop_ok) {
        bus->last_error = TT_LPC_I2C0_TIMEOUT;
        return 0;
    }
    return 1;
}

void tt_lpc_i2c0_init(struct tt_lpc_i2c0 *bus) {
    if (!bus) return;
    bus->registers = (volatile uint32_t *)(uintptr_t)LPC_I2C0_BASE;
    bus->pin_config = (volatile uint32_t *)(uintptr_t)LPC_SFSI2C0;
    bus->wait_limit = LPC_I2C0_WAIT_LIMIT;
    bus->last_error = TT_LPC_I2C0_OK;
    bus->last_status = 0xf8u;
}

int tt_lpc_i2c0_write_reg(void *context, uint8_t address, uint8_t reg, uint8_t value) {
    struct tt_lpc_i2c0 *bus = context;
    struct journal saved;
    int ok;
    if (!bus || !bus->registers || !bus->pin_config || address > 0x7fu) return 0;
    bus->last_error = TT_LPC_I2C0_OK;
    if (!begin(bus, &saved)) {
        if (saved.active) (void)finish(bus, &saved);
        return 0;
    }
    ok = send(bus, (uint8_t)(address << 1), 0x18u) &&
         send(bus, reg, 0x28u) && send(bus, value, 0x28u);
    if (!finish(bus, &saved)) return 0;
    return ok;
}

int tt_lpc_i2c0_read_reg(void *context, uint8_t address, uint8_t reg, uint8_t *value) {
    struct tt_lpc_i2c0 *bus = context;
    struct journal saved;
    int ok;
    if (!bus || !bus->registers || !bus->pin_config || !value || address > 0x7fu) return 0;
    bus->last_error = TT_LPC_I2C0_OK;
    if (!begin(bus, &saved)) {
        if (saved.active) (void)finish(bus, &saved);
        return 0;
    }
    ok = send(bus, (uint8_t)(address << 1), 0x18u) && send(bus, reg, 0x28u);
    if (ok) {
        bus->registers[0] = 0x20u;
        bus->registers[6] = 0x08u;
        barrier();
        ok = wait_si(bus, 0x10u) && send(bus, (uint8_t)((address << 1) | 1u), 0x40u);
    }
    if (ok) {
        bus->registers[6] = 0x0cu; /* Clear AA and SI: NACK the single byte. */
        barrier();
        ok = wait_si(bus, 0x58u);
        if (ok) *value = (uint8_t)bus->registers[2];
    }
    if (!finish(bus, &saved)) return 0;
    return ok;
}
