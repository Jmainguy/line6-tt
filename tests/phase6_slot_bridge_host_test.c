#define MONITOR_HOST_TEST 1
#define PHASE6_TASK_SNAPSHOT_EXPERIMENT 1
#define PHASE6_FLASH_METADATA_EXPERIMENT 1
#include <assert.h>
#include <stdint.h>
#include <string.h>

enum { TEST_SECTORS = 0x10008 };
static uint8_t active[4096];
static uint8_t staged[4096];
const volatile uint8_t bridge_test_flash_id[3] = {0xef, 0x40, 0x13};
const volatile uint32_t bridge_test_flash_capacity = 0x80000;
const volatile uint8_t bridge_test_flash_mode = 1;
const volatile uint32_t bridge_test_flash_backend = 0x10007a40;
const volatile uint8_t bridge_test_effect_bytes[5] = {0, 1, 2, 254, 255};
const volatile uint32_t bridge_test_wah_word = 0x12345678;
const volatile uint32_t bridge_test_dsp_tx[8] = {0x10008a0c, 512, 1, 2, 3, 4, 5, 6};
const volatile uint32_t bridge_test_tasks[17][11] = {
    [0] = {123}, [15] = {456}, [16] = {2, 7, 0x10007748}
};
const volatile uint32_t bridge_test_rings[2][10] = {
    {0, 1, 2, 3, 4, 5, 6, 7, 8, 9},
    {10, 11, 12, 13, 14, 15, 16, 17, 18, 19}
};

int bridge_test_read(void *buffer, uint32_t sector, uint32_t count) {
    assert(count == 1);
    if (sector >= 0x40000 && sector < 0x40008) {
        memcpy(buffer, active + (sector - 0x40000) * 512, 512);
        return 0;
    }
    if (sector >= 0x50000 && sector < 0x50008) {
        memcpy(buffer, staged + (sector - 0x50000) * 512, 512);
        return 0;
    }
    return -3;
}

int bridge_test_write(void *buffer, uint32_t sector, uint32_t count) {
    assert(count == 1);
    if (sector >= 0x40000 && sector < 0x40008) {
        memcpy(active + (sector - 0x40000) * 512, buffer, 512);
        return 0;
    }
    if (sector >= 0x50000 && sector < 0x50008) {
        memcpy(staged + (sector - 0x50000) * 512, buffer, 512);
        return 0;
    }
    return -3;
}

#include "../firmware/phase6-slot-bridge.c"

static void set32(uint8_t *p, uint32_t v) {
    p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
}
static uint32_t s0(uint8_t type, uint16_t command) {
    return type | 0x6900u | (uint32_t)command << 16;
}
static uint32_t s1(uint16_t sequence, uint16_t length) {
    return sequence | (uint32_t)length << 16;
}

int main(void) {
    uint8_t flash[22];
    memset(flash, 0xa5, sizeof(flash));
    uint16_t flash_length = 0xbeef;
    struct bridge_state flash_before = bridge;
    assert(phase6_bridge(s0(0xc0, PHASE6_FLASH_METADATA), s1(0, 20), flash + 1, &flash_length, 1));
    assert(flash_length == 20 && flash[0] == 0xa5 && flash[21] == 0xa5);
    assert(memcmp(flash + 1, "FLS1\xef\x40\x13\0", 8) == 0);
    assert(get32(flash + 9) == 0x80000 && get32(flash + 13) == 1);
    assert(get32(flash + 17) == 0x10007a40);
    uint8_t flash_saved[22];
    memcpy(flash_saved, flash, sizeof(flash));
    for (unsigned n = 0; n <= 65535; ++n) {
        if (n != 20) assert(!phase6_bridge(s0(0xc0, PHASE6_FLASH_METADATA), s1(0, n), flash + 1, &flash_length, 1));
        if (n != 0) assert(!phase6_bridge(s0(0xc0, PHASE6_FLASH_METADATA), s1(n, 20), flash + 1, &flash_length, 1));
    }
    for (unsigned type = 0; type < 256; ++type)
        if (type != 0xc0) assert(!phase6_bridge(s0(type, PHASE6_FLASH_METADATA), s1(0, 20), flash + 1, &flash_length, 1));
    for (unsigned phase = 0; phase < 4; ++phase)
        if (phase != 1) assert(!phase6_bridge(s0(0xc0, PHASE6_FLASH_METADATA), s1(0, 20), flash + 1, &flash_length, phase));
    assert(!phase6_bridge(s0(0xc0, PHASE6_FLASH_METADATA) ^ 0x100, s1(0, 20), flash + 1, &flash_length, 1));
    assert(memcmp(flash_saved, flash, sizeof(flash)) == 0 && flash_length == 20);
    assert(memcmp(&flash_before, &bridge, sizeof(bridge)) == 0);
    uint8_t tx[38];
    memset(tx, 0xa5, sizeof(tx));
    uint16_t tx_length = 0;
    struct bridge_state tx_before = bridge;
    assert(phase6_bridge(s0(0xc0, PHASE6_DSP_TX_SNAPSHOT), s1(0, 36), tx + 1, &tx_length, 1));
    assert(tx_length == 36 && tx[0] == 0xa5 && tx[37] == 0xa5);
    assert(memcmp(tx + 1, "DTX1", 4) == 0);
    for (unsigned i = 0; i < 8; ++i) assert(get32(tx + 5 + i * 4) == bridge_test_dsp_tx[i]);
    uint8_t tx_saved[38];
    memcpy(tx_saved, tx, sizeof(tx));
    for (unsigned length = 0; length <= 65535; ++length)
        if (length != 36) assert(!phase6_bridge(s0(0xc0, PHASE6_DSP_TX_SNAPSHOT), s1(0, length), tx + 1, &tx_length, 1));
    for (unsigned page = 1; page <= 65535; ++page)
        assert(!phase6_bridge(s0(0xc0, PHASE6_DSP_TX_SNAPSHOT), s1(page, 36), tx + 1, &tx_length, 1));
    for (unsigned type = 0; type <= 255; ++type)
        if (type != 0xc0) assert(!phase6_bridge(s0(type, PHASE6_DSP_TX_SNAPSHOT), s1(0, 36), tx + 1, &tx_length, 1));
    for (unsigned phase = 0; phase <= 3; ++phase)
        if (phase != 1) assert(!phase6_bridge(s0(0xc0, PHASE6_DSP_TX_SNAPSHOT), s1(0, 36), tx + 1, &tx_length, phase));
    assert(!phase6_bridge(s0(0xc0, PHASE6_DSP_TX_SNAPSHOT) ^ 0x100, s1(0, 36), tx + 1, &tx_length, 1));
    assert(tx_length == 36 && memcmp(tx, tx_saved, sizeof(tx)) == 0);
    assert(memcmp(&bridge, &tx_before, sizeof(bridge)) == 0);
    uint8_t task[54];
    memset(task, 0xa5, sizeof(task));
    uint16_t task_length = 0;
    struct bridge_state task_before = bridge;
    for (unsigned page = 0; page < 17; ++page) {
        unsigned expected_length = page == 16 ? 20 : 52;
        memset(task, 0xa5, sizeof(task));
        assert(phase6_bridge(s0(0xc0, PHASE6_TASK_SNAPSHOT), s1(page, expected_length), task + 1, &task_length, 1));
        assert(task_length == expected_length && task[0] == 0xa5 && task[expected_length + 1] == 0xa5);
        assert(memcmp(task + 1, "TSK1", 4) == 0 && get32(task + 5) == page);
        for (unsigned i = 0; i < (expected_length - 8) / 4; ++i)
            assert(get32(task + 9 + i * 4) == bridge_test_tasks[page][i]);
    }
    uint8_t task_saved[54];
    memcpy(task_saved, task, sizeof(task));
    for (unsigned page = 17; page <= 65535; ++page)
        assert(!phase6_bridge(s0(0xc0, PHASE6_TASK_SNAPSHOT), s1(page, 52), task + 1, &task_length, 1));
    for (unsigned length = 0; length <= 65535; ++length) {
        if (length != 52)
            assert(!phase6_bridge(s0(0xc0, PHASE6_TASK_SNAPSHOT), s1(0, length), task + 1, &task_length, 1));
        if (length != 20)
            assert(!phase6_bridge(s0(0xc0, PHASE6_TASK_SNAPSHOT), s1(16, length), task + 1, &task_length, 1));
    }
    for (unsigned type = 0; type < 256; ++type) {
        if (type != 0xc0)
            assert(!phase6_bridge(s0(type, PHASE6_TASK_SNAPSHOT), s1(0, 52), task + 1, &task_length, 1));
    }
    assert(!phase6_bridge(s0(0xc0, PHASE6_TASK_SNAPSHOT), s1(0, 52), task + 1, &task_length, 2));
    assert(!phase6_bridge(s0(0xc0, PHASE6_TASK_SNAPSHOT) ^ 0x100, s1(0, 52), task + 1, &task_length, 1));
    assert(memcmp(task_saved, task, sizeof(task)) == 0 && task_length == 20);
    assert(memcmp(&task_before, &bridge, sizeof(bridge)) == 0);
    uint8_t ring[50];
    memset(ring, 0xa5, sizeof(ring));
    uint16_t ring_length = 0;
    struct bridge_state ring_before = bridge;
    for (unsigned page = 0; page < 2; ++page) {
        assert(phase6_bridge(s0(0xc0, PHASE6_AUDIO_RING), s1(page, 48), ring + 1, &ring_length, 1));
        assert(ring_length == 48 && ring[0] == 0xa5 && ring[49] == 0xa5);
        assert(memcmp(ring + 1, "RNG1", 4) == 0 && get32(ring + 5) == page);
        for (unsigned i = 0; i < 10; ++i) assert(get32(ring + 9 + i * 4) == page * 10 + i);
    }
    uint8_t ring_before_invalid[50];
    memcpy(ring_before_invalid, ring, sizeof(ring));
    for (unsigned length = 0; length <= 65; ++length) {
        if (length == 48) continue;
        assert(!phase6_bridge(s0(0xc0, PHASE6_AUDIO_RING), s1(0, length), ring + 1, &ring_length, 1));
    }
    for (unsigned page = 2; page <= 65535; ++page)
        assert(!phase6_bridge(s0(0xc0, PHASE6_AUDIO_RING), s1(page, 48), ring + 1, &ring_length, 1));
    for (unsigned type = 0; type < 256; ++type) {
        if (type == 0xc0) continue;
        assert(!phase6_bridge(s0(type, PHASE6_AUDIO_RING), s1(0, 48), ring + 1, &ring_length, 1));
    }
    assert(!phase6_bridge(s0(0xc0, PHASE6_AUDIO_RING), s1(0, 48), ring + 1, &ring_length, 2));
    assert(!phase6_bridge(s0(0xc0, PHASE6_AUDIO_RING) ^ 0x100, s1(0, 48), ring + 1, &ring_length, 1));
    assert(memcmp(ring_before_invalid, ring, sizeof(ring)) == 0 && ring_length == 48);
    assert(memcmp(&ring_before, &bridge, sizeof(bridge)) == 0);
    uint8_t shadows[18];
    memset(shadows, 0xa5, sizeof(shadows));
    uint16_t shadow_length = 0xbeef;
    struct bridge_state shadow_before = bridge;
    assert(phase6_bridge(s0(0xc0, PHASE6_EFFECT_SHADOWS), s1(0, 16),
                         shadows + 1, &shadow_length, 1));
    assert(shadow_length == 16 && shadows[0] == 0xa5 && shadows[17] == 0xa5);
    assert(memcmp(shadows + 1, "FXR1\0\1\2\xfe\xff\0\0\0\x78\x56\x34\x12", 16) == 0);
    for (unsigned length = 0; length <= 65; ++length) {
        if (length == 16) continue;
        assert(!phase6_bridge(s0(0xc0, PHASE6_EFFECT_SHADOWS), s1(0, length),
                              shadows + 1, &shadow_length, 1));
    }
    for (unsigned type = 0; type < 256; ++type) {
        if (type == 0xc0) continue;
        assert(!phase6_bridge(s0(type, PHASE6_EFFECT_SHADOWS), s1(0, 16),
                              shadows + 1, &shadow_length, 1));
    }
    assert(!phase6_bridge(s0(0xc0, PHASE6_EFFECT_SHADOWS), s1(1, 16), shadows + 1, &shadow_length, 1));
    assert(!phase6_bridge(s0(0xc0, PHASE6_EFFECT_SHADOWS), s1(0xffff, 16), shadows + 1, &shadow_length, 1));
    for (unsigned phase = 0; phase < 4; ++phase) {
        if (phase == 1) continue;
        assert(!phase6_bridge(s0(0xc0, PHASE6_EFFECT_SHADOWS), s1(0, 16), shadows + 1, &shadow_length, phase));
    }
    assert(!phase6_bridge(s0(0xc0, PHASE6_EFFECT_SHADOWS) ^ 0x100, s1(0, 16), shadows + 1, &shadow_length, 1));
    assert(shadow_length == 16 && shadows[0] == 0xa5 && shadows[17] == 0xa5);
    assert(memcmp(shadows + 1, "FXR1\0\1\2\xfe\xff\0\0\0\x78\x56\x34\x12", 16) == 0);
    assert(memcmp(&shadow_before, &bridge, sizeof(bridge)) == 0);
    uint8_t identity[33];
    memset(identity, 0xa5, sizeof(identity));
    uint16_t identity_length = 0;
    struct bridge_state before = bridge;
    assert(phase6_bridge(s0(0xc0, PHASE6_BUILD_ID), s1(0, 32), identity, &identity_length, 1));
    assert(identity_length == 32 && identity[32] == 0xa5);
    assert(memcmp(identity, "TTID\1jmainguy-2026083001", 24) == 0);
    for (unsigned i = 24; i < 32; ++i) assert(identity[i] == 0);
    assert(memcmp(&before, &bridge, sizeof(bridge)) == 0);
    assert(!phase6_bridge(s0(0x40, PHASE6_BUILD_ID), s1(0, 32), identity, &identity_length, 1));
    assert(!phase6_bridge(s0(0xc0, PHASE6_BUILD_ID), s1(1, 32), identity, &identity_length, 1));
    assert(!phase6_bridge(s0(0xc0, PHASE6_BUILD_ID), s1(0, 31), identity, &identity_length, 1));
    assert(!phase6_bridge(s0(0xc0, PHASE6_BUILD_ID), s1(0, 32), identity, &identity_length, 2));
    uint8_t envelope[1024] = {0};
    uint32_t payload_size = sizeof(envelope) - 512;
    set32(envelope, SLOT_MAGIC);
    set32(envelope + 4, VERSION_261);
    set32(envelope + 12, payload_size);
    set32(envelope + 512, ARM_MAGIC);
    set32(envelope + 516, 0x34);
    set32(envelope + 512 + 0x18, 0x10000000);
    set32(envelope + 512 + 0x2c, 0x14010000);
    /* Empty primary range and the remaining bytes as secondary. */
    uint32_t secondary = ~crc_update(0xffffffffu, envelope + 512 + 0x34,
                                     payload_size - 0x34);
    set32(envelope + 512 + 8, 0);
    set32(envelope + 512 + 0x24, secondary);
    uint32_t outer = ~crc_update(0xffffffffu, envelope + 512, payload_size);
    set32(envelope + 8, outer);

    set32(active, SLOT_MAGIC);
    set32(active + 4, VERSION_261);
    set32(active + 8, 0x12345678);
    uint8_t begin[8];
    set32(begin, sizeof(envelope));
    set32(begin + 4, 0x12345678);
    uint16_t actual = 0;
    assert(phase6_bridge(s0(0x40, BRIDGE_BEGIN), s1(0, 8), begin, &actual, 1));
    assert(phase6_bridge(s0(0x40, BRIDGE_BEGIN), s1(0, 8), begin, &actual, 2));
    assert(bridge.state == BRIDGE_RECEIVING && bridge.error == 0);
    for (uint16_t packet = 0; packet != 16; ++packet) {
        assert(phase6_bridge(s0(0x40, BRIDGE_WRITE), s1(packet, 64),
                             envelope + packet * 64, &actual, 1));
        assert(phase6_bridge(s0(0x40, BRIDGE_WRITE), s1(packet, 64),
                             envelope + packet * 64, &actual, 2));
    }
    assert(memcmp(staged, envelope, sizeof(envelope)) == 0);
    assert(phase6_bridge(s0(0x40, BRIDGE_VERIFY), s1(0, 0), envelope, &actual, 1));
    assert(bridge.state == BRIDGE_VERIFIED && bridge.error == 0);
    uint8_t confirm[4]; set32(confirm, 0x54494d43);
    assert(phase6_bridge(s0(0x40, BRIDGE_COMMIT), s1(0, 4), confirm, &actual, 2));
    assert(bridge.state == BRIDGE_COMMITTED && bridge.error == 0);
    assert(memcmp(active, envelope, sizeof(envelope)) == 0);
    uint8_t status[32];
    assert(phase6_bridge(s0(0xc0, BRIDGE_STATUS), s1(0, 32), status, &actual, 1));
    assert(actual == 32 && get32(status + 4) == BRIDGE_COMMITTED);
    uint8_t readback[64];
    assert(phase6_bridge(s0(0xc0, BRIDGE_READ_ACTIVE), s1(9, 64), readback,
                         &actual, 1));
    assert(actual == 64 && memcmp(readback, envelope + 9 * 64, 64) == 0);
    return 0;
}
