#include <assert.h>
#include <stdint.h>
#include <string.h>

#include "../firmware/phase10-tca9536-bridge.h"

struct fake_bus {
    int calls;
    int fail_at;
    int fail_at2;
    uint8_t pin_state;
    uint8_t force_readback;
    uint8_t writes[24][3];
    int write_count;
};

static int passes(struct fake_bus *bus) {
    bus->calls++;
    return bus->calls != bus->fail_at && bus->calls != bus->fail_at2;
}

static int write_reg(void *context, uint8_t address, uint8_t reg, uint8_t value) {
    struct fake_bus *bus = context;
    int ok = passes(bus);
    bus->writes[bus->write_count][0] = address;
    bus->writes[bus->write_count][1] = reg;
    bus->writes[bus->write_count][2] = value;
    bus->write_count++;
    if (!ok) return 0;
    if (reg == 0x01u) bus->pin_state = value & 3u;
    return 1;
}

static int read_reg(void *context, uint8_t address, uint8_t reg, uint8_t *value) {
    struct fake_bus *bus = context;
    assert(address == 0x41u && reg == 0x00u);
    if (!passes(bus)) return 0;
    *value = bus->force_readback == 0xffu ? bus->pin_state : bus->force_readback;
    return 1;
}

static const struct tt_tca9536_bus_ops ops = { write_reg, read_reg };

static void init(struct tt_tca9536_bridge *bridge, struct fake_bus *bus) {
    memset(bus, 0, sizeof(*bus));
    bus->force_readback = 0xffu;
    tt_tca9536_bridge_init(bridge, &ops, bus);
}

static void assert_sequence(const struct fake_bus *bus, int offset, uint8_t state) {
    assert(bus->writes[offset + 0][0] == 0x41u);
    assert(bus->writes[offset + 0][1] == 0x01u && bus->writes[offset + 0][2] == state);
    assert(bus->writes[offset + 1][1] == 0x50u && bus->writes[offset + 1][2] == 0x40u);
    assert(bus->writes[offset + 2][1] == 0x03u && bus->writes[offset + 2][2] == 0xfcu);
}

int main(void) {
    struct tt_tca9536_bridge bridge;
    struct fake_bus bus;
    int fail;

    init(&bridge, &bus);
    assert(tt_tca9536_bridge_write_readback(&bridge, 1u));
    assert(bridge.committed_state == 1u && bridge.last_readback == 1u);
    assert(bridge.primary_error == 0u && bridge.recovery_error == 0u);
    assert(bus.calls == 4 && bus.write_count == 3);
    assert_sequence(&bus, 0, 1u);

    assert(tt_tca9536_bridge_write_readback(&bridge, 3u));
    assert(bridge.committed_state == 3u && bridge.last_readback == 3u);
    assert_sequence(&bus, 3, 3u);

    /* No bus transaction may encode the prohibited state 2. */
    init(&bridge, &bus);
    assert(!tt_tca9536_bridge_write_readback(&bridge, 2u));
    assert(bus.calls == 0 && bridge.primary_error == TT_TCA9536_INVALID_STATE);

    /* A one-shot failure at every target operation restores state 00. */
    for (fail = 1; fail <= 4; fail++) {
        init(&bridge, &bus);
        bus.fail_at = fail;
        assert(!tt_tca9536_bridge_write_readback(&bridge, 1u));
        assert(bridge.committed_state == 0u && bus.pin_state == 0u);
        assert(bridge.primary_error >= TT_TCA9536_TARGET_WRITE_FAILED);
        assert(bridge.primary_error <= TT_TCA9536_READ_FAILED);
        assert(bridge.recovery_error == TT_TCA9536_OK);
        assert_sequence(&bus, bus.write_count - 3, 0u);
    }

    /* A readback mismatch is a failure and restores the prior state. */
    init(&bridge, &bus);
    bus.force_readback = 0u;
    assert(!tt_tca9536_bridge_write_readback(&bridge, 1u));
    assert(bridge.primary_error == TT_TCA9536_READBACK_MISMATCH);
    assert(bridge.recovery_error == TT_TCA9536_OK);
    assert(bridge.committed_state == 0u && bus.pin_state == 0u);

    /* A second fault in recovery is surfaced and cannot be called safe. */
    init(&bridge, &bus);
    bus.fail_at = 2;
    bus.fail_at2 = 3;
    assert(!tt_tca9536_bridge_write_readback(&bridge, 1u));
    assert(bridge.primary_error == TT_TCA9536_PULL_DISABLE_FAILED);
    assert(bridge.recovery_error == TT_TCA9536_RECOVERY_FAILED);
    return 0;
}
