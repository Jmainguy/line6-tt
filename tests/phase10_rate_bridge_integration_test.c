#include <assert.h>
#include <stdint.h>
#include <string.h>

#include "../firmware/phase10-rate-control-core.h"
#include "../firmware/phase10-tca9536-bridge.h"

struct system_fake {
    struct tt_tca9536_bridge bridge;
    uint8_t pins;
    uint8_t registers[4];
    uint8_t special;
    uint32_t installed_rate;
    int reset;
    int running;
    int fail_install_rate;
};

static int i2c_write(void *context, uint8_t address, uint8_t reg, uint8_t value) {
    struct system_fake *fake = context;
    assert(address == 0x41u);
    if (reg == 0x50u) fake->special = value;
    else if (reg <= 3u) fake->registers[reg] = value;
    else return 0;
    if (reg == 1u && fake->registers[3] == 0xfcu) fake->pins = value & 3u;
    if (reg == 3u && value == 0xfcu) fake->pins = fake->registers[1] & 3u;
    return 1;
}

static int i2c_read(void *context, uint8_t address, uint8_t reg, uint8_t *value) {
    struct system_fake *fake = context;
    assert(address == 0x41u && reg == 0u);
    *value = fake->pins;
    return 1;
}

static int quiesce(void *context) { ((struct system_fake *)context)->running = 0; return 1; }
static int reset(void *context, int asserted) { ((struct system_fake *)context)->reset = asserted; return 1; }
static int bridge(void *context, uint8_t state) {
    struct system_fake *fake = context;
    return tt_tca9536_bridge_write_readback(&fake->bridge, state);
}
static int install(void *context, uint32_t rate) {
    struct system_fake *fake = context;
    if (fake->fail_install_rate && rate == (uint32_t)fake->fail_install_rate) return 0;
    fake->installed_rate = rate;
    return 1;
}
static int restart(void *context) { (void)context; return 1; }
static int resume(void *context) { ((struct system_fake *)context)->running = 1; return 1; }

static const struct tt_tca9536_bus_ops bus_ops = { i2c_write, i2c_read };
static const struct tt_rate_ops rate_ops = { quiesce, reset, bridge, install, restart, resume };

static void initialize(struct system_fake *fake, struct tt_rate_control *control) {
    memset(fake, 0, sizeof(*fake));
    memset(control, 0, sizeof(*control));
    fake->registers[3] = 0xffu;
    fake->installed_rate = TT_RATE_48K;
    fake->running = 1;
    tt_tca9536_bridge_init(&fake->bridge, &bus_ops, fake);
    control->current_hz = TT_RATE_48K;
}

int main(void) {
    struct system_fake fake;
    struct tt_rate_control control;

    initialize(&fake, &control);
    assert(tt_rate_transition(&control, &rate_ops, &fake, TT_RATE_96K) == TT_RATE_OK);
    assert(control.current_hz == TT_RATE_96K && fake.installed_rate == TT_RATE_96K);
    assert(fake.pins == 1u && fake.bridge.committed_state == 1u);
    assert(fake.registers[1] == 1u && fake.registers[3] == 0xfcu && fake.special == 0x40u);
    assert(!fake.reset && fake.running);

    assert(tt_rate_transition(&control, &rate_ops, &fake, TT_RATE_192K) == TT_RATE_OK);
    assert(control.current_hz == TT_RATE_192K && fake.installed_rate == TT_RATE_192K);
    assert(fake.pins == 3u && fake.bridge.committed_state == 3u);

    /* A failed 192-kHz clock install returns the real bridge and rate to 96 kHz. */
    initialize(&fake, &control);
    assert(tt_rate_transition(&control, &rate_ops, &fake, TT_RATE_96K) == TT_RATE_OK);
    fake.fail_install_rate = TT_RATE_192K;
    assert(tt_rate_transition(&control, &rate_ops, &fake, TT_RATE_192K) == TT_RATE_CLOCK_FAILED);
    assert(control.current_hz == TT_RATE_96K && fake.installed_rate == TT_RATE_96K);
    assert(fake.pins == 1u && fake.bridge.committed_state == 1u);
    assert(!fake.reset && fake.running);

    /* Excluded clock families never reach the bus or clock installer. */
    assert(tt_rate_transition(&control, &rate_ops, &fake, 64000u) == TT_RATE_INVALID);
    assert(fake.pins == 1u && fake.installed_rate == TT_RATE_96K);
    return 0;
}
