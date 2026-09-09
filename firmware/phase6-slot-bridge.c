#include <stdint.h>
#include "tt-crc32.h"

/* A deliberately narrow USB-to-SD bridge. The host may write only the proven
 * zero staging slot and may commit only to MainCode slot 0. RecoveryCode and
 * arbitrary sectors/addresses are not representable in this ABI. */
enum {
    BRIDGE_BEGIN = 0x10,
    BRIDGE_WRITE = 0x11,
    BRIDGE_VERIFY = 0x12,
    BRIDGE_COMMIT = 0x13,
    BRIDGE_ABORT = 0x14,
    BRIDGE_STATUS = 0x15,
    BRIDGE_READ_ACTIVE = 0x16,
    BRIDGE_READ_STAGE = 0x17,
    PHASE6_I2S0_SNAPSHOT = 0x20,
    PHASE6_AUDIO_CLOCK_SNAPSHOT = 0x21,
    PHASE6_COMPANION_SIGNATURE = 0x22,
    PHASE6_USB0_SNAPSHOT = 0x23,
    PHASE6_GPDMA_SNAPSHOT = 0x24,
    PHASE6_BUILD_ID = 0x25,
    PHASE6_EFFECT_SHADOWS = 0x26,
    PHASE6_AUDIO_RING = 0x27,
    PHASE6_TASK_SNAPSHOT = 0x28, /* Offline opt-in experiment only. */
    PHASE6_DSP_TX_SNAPSHOT = 0x29,
    PHASE6_FLASH_METADATA = 0x2a,
    PHASE6_FLASH_PAGE = 0x2b,
    PHASE6_AHB_WORD = 0x2c,
    PHASE6_SERVICE_WORD = 0x2d,
    PHASE6_CALLBACK_WORD = 0x2e,
    PHASE6_BLUETOOTH_WORD = 0x2f,
    ACTIVE_SECTOR = 0x40000,
    STAGING_SECTOR = 0x50000,
    MAX_BYTES = 0x400000,
    SECTOR_BYTES = 512,
    PACKET_BYTES = 64,
    SLOT_MAGIC = 0x56112603,
    ARM_MAGIC = 0x230b0c5e,
    VERSION_261 = 0x02610000,
    BRIDGE_IDLE = 0,
    BRIDGE_RECEIVING = 1,
    BRIDGE_VERIFIED = 2,
    BRIDGE_COMMITTED = 3,
    E_DIRECTION = 1,
    E_PHASE = 2,
    E_LENGTH = 3,
    E_SEQUENCE = 4,
    E_SD_READ = 5,
    E_SD_WRITE = 6,
    E_ACTIVE = 7,
    E_OUTER = 8,
    E_INNER = 9,
    E_NOT_VERIFIED = 10,
    E_CONFIRMATION = 11,
};

/* Read-only LPC18xx I2S0 register policy from NXP UM10430 table 909.
 * TXFIFO (write-only) and RXFIFO (a destructive data dequeue) are omitted. */
static const uint8_t i2s0_safe_offsets[] = {
    0x00, 0x04, 0x10, 0x14, 0x18, 0x1c,
    0x20, 0x24, 0x28, 0x2c, 0x30, 0x34,
};

/* UM10430 table 383. Reads exclude FIFO/data and all write-only registers. */
static const uint8_t usb0_safe_offsets[] = {
    0x40, 0x44, 0x48, 0x4c, 0x54, 0x58, 0x84,
    0xa8, 0xac, 0xb0, 0xb8, 0xbc, 0xc4, 0xc8,
};

struct bridge_state {
    uint32_t signature;
    uint32_t state;
    uint32_t error;
    uint32_t total_length;
    uint32_t next_packet;
    uint32_t expected_active_crc;
    uint32_t staged_payload_crc;
    uint32_t observed_payload_crc;
    uint32_t sectors;
    uint8_t sector[SECTOR_BYTES];
};

__attribute__((section(".payload.state"), used))
static struct bridge_state bridge = {.signature = 0x33425454};

static uint32_t get32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 |
           (uint32_t)p[3] << 24;
}

static void put32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

#define crc_update tt_crc_update

#ifdef MONITOR_HOST_TEST
extern int bridge_test_read(void *, uint32_t, uint32_t);
extern int bridge_test_write(void *, uint32_t, uint32_t);
#define sd_read bridge_test_read
#define sd_write bridge_test_write
#else
typedef int (*sd_transfer)(void *, uint32_t, uint32_t);
#define sd_read ((sd_transfer)(uintptr_t)0x1000d09d)
#define sd_write ((sd_transfer)(uintptr_t)0x1000d185)
#endif

static void clear_sector(void) {
    for (uint32_t i = 0; i != SECTOR_BYTES; ++i) bridge.sector[i] = 0;
}

static int read_sector(uint32_t sector) {
    int result = sd_read(bridge.sector, sector, 1);
    if (result < 0) bridge.error = E_SD_READ;
    return result;
}

static int write_sector(uint32_t sector) {
    int result = sd_write(bridge.sector, sector, 1);
    if (result < 0) bridge.error = E_SD_WRITE;
    return result;
}

static void abort_bridge(void) {
    bridge.state = BRIDGE_IDLE;
    bridge.error = 0;
    bridge.total_length = 0;
    bridge.next_packet = 0;
    bridge.sectors = 0;
    clear_sector();
}

static void begin_stage(const uint8_t *data, uint32_t length) {
    abort_bridge();
    if (length != 8) { bridge.error = E_LENGTH; return; }
    uint32_t total = get32(data);
    uint32_t active_crc = get32(data + 4);
    if (total < 0x234 || total > MAX_BYTES) { bridge.error = E_LENGTH; return; }
    if (read_sector(ACTIVE_SECTOR) < 0) return;
    if (get32(bridge.sector) != SLOT_MAGIC || get32(bridge.sector + 4) != VERSION_261 ||
        get32(bridge.sector + 8) != active_crc) {
        bridge.error = E_ACTIVE;
        return;
    }
    bridge.total_length = total;
    bridge.expected_active_crc = active_crc;
    bridge.sectors = (total + SECTOR_BYTES - 1) / SECTOR_BYTES;
    bridge.state = BRIDGE_RECEIVING;
    clear_sector();
}

static void write_stage(const uint8_t *data, uint32_t length, uint32_t packet) {
    if (bridge.state != BRIDGE_RECEIVING) { bridge.error = E_SEQUENCE; return; }
    if (packet != bridge.next_packet || length == 0 || length > PACKET_BYTES ||
        packet * PACKET_BYTES + length > bridge.total_length) {
        bridge.error = E_SEQUENCE;
        return;
    }
    uint32_t within = (packet & 7u) * PACKET_BYTES;
    for (uint32_t i = 0; i != length; ++i) bridge.sector[within + i] = data[i];
    ++bridge.next_packet;
    uint32_t end = packet * PACKET_BYTES + length;
    if ((packet & 7u) == 7u || end == bridge.total_length) {
        if (write_sector(STAGING_SECTOR + packet / 8u) < 0) return;
        clear_sector();
    }
}

static void verify_stage(void) {
    if (bridge.state != BRIDGE_RECEIVING ||
        bridge.next_packet * PACKET_BYTES < bridge.total_length) {
        bridge.error = E_SEQUENCE;
        return;
    }
    uint32_t payload_crc = 0xffffffffu;
    uint32_t primary_crc = 0xffffffffu;
    uint32_t secondary_crc = 0xffffffffu;
    uint32_t payload_size = 0, primary_end = 0, stored_primary = 0, stored_secondary = 0;
    for (uint32_t sector = 0; sector != bridge.sectors; ++sector) {
        if (read_sector(STAGING_SECTOR + sector) < 0) return;
        if (sector == 0) {
            payload_size = get32(bridge.sector + 12);
            if (get32(bridge.sector) != SLOT_MAGIC || get32(bridge.sector + 4) != VERSION_261 ||
                payload_size + 0x200u != bridge.total_length) {
                bridge.error = E_OUTER; return;
            }
        } else if (sector == 1) {
            if (get32(bridge.sector) != ARM_MAGIC || get32(bridge.sector + 0x18) != 0x10000000u ||
                get32(bridge.sector + 0x2c) != 0x14010000u) {
                bridge.error = E_INNER; return;
            }
            primary_end = get32(bridge.sector + 4);
            stored_primary = get32(bridge.sector + 8);
            stored_secondary = get32(bridge.sector + 0x24);
            if (primary_end < 0x34 || primary_end > payload_size) {
                bridge.error = E_INNER; return;
            }
        }
        uint32_t start = sector * SECTOR_BYTES;
        uint32_t count = bridge.total_length - start;
        if (count > SECTOR_BYTES) count = SECTOR_BYTES;
        if (start + count > 0x200u) {
            uint32_t first = start < 0x200u ? 0x200u - start : 0;
            payload_crc = crc_update(payload_crc, bridge.sector + first, count - first);
            uint32_t p0 = start + first - 0x200u;
            uint32_t p1 = p0 + count - first;
            if (p0 < primary_end && p1 > 0x34u) {
                uint32_t a = p0 < 0x34u ? 0x34u : p0;
                uint32_t b = p1 > primary_end ? primary_end : p1;
                if (b > a) primary_crc = crc_update(primary_crc, bridge.sector + first + a - p0, b - a);
            }
            if (p1 > primary_end) {
                uint32_t a = p0 < primary_end ? primary_end : p0;
                secondary_crc = crc_update(secondary_crc, bridge.sector + first + a - p0, p1 - a);
            }
        }
    }
    bridge.observed_payload_crc = ~payload_crc;
    bridge.staged_payload_crc = get32(bridge.sector + 8); /* overwritten below by header reread */
    if (read_sector(STAGING_SECTOR) < 0) return;
    bridge.staged_payload_crc = get32(bridge.sector + 8);
    if (bridge.observed_payload_crc != bridge.staged_payload_crc ||
        ~primary_crc != stored_primary || ~secondary_crc != stored_secondary) {
        bridge.error = E_INNER; return;
    }
    bridge.error = 0;
    bridge.state = BRIDGE_VERIFIED;
}

static void commit_stage(const uint8_t *data, uint32_t length) {
    if (bridge.state != BRIDGE_VERIFIED) { bridge.error = E_NOT_VERIFIED; return; }
    if (length != 4 || get32(data) != 0x54494d43u) { bridge.error = E_CONFIRMATION; return; }
    /* Payload sectors first, sector zero (the boot-visible header) last. */
    for (uint32_t sector = 1; sector != bridge.sectors; ++sector) {
        if (read_sector(STAGING_SECTOR + sector) < 0 ||
            write_sector(ACTIVE_SECTOR + sector) < 0) return;
    }
    if (read_sector(STAGING_SECTOR) < 0 || write_sector(ACTIVE_SECTOR) < 0) return;
    bridge.state = BRIDGE_COMMITTED;
    bridge.error = 0;
}

static void status_reply(uint8_t *data, uint16_t *actual) {
    put32(data, bridge.signature);
    put32(data + 4, bridge.state);
    put32(data + 8, bridge.error);
    put32(data + 12, bridge.total_length);
    put32(data + 16, bridge.next_packet);
    put32(data + 20, bridge.observed_payload_crc);
    put32(data + 24, ACTIVE_SECTOR);
    put32(data + 28, STAGING_SECTOR);
    *actual = 32;
}

static void read_packet(uint8_t *data, uint16_t *actual, uint32_t base,
                        uint32_t packet, uint32_t requested) {
    if (packet >= MAX_BYTES / PACKET_BYTES || requested > PACKET_BYTES ||
        read_sector(base + packet / 8u) < 0) {
        *actual = 0;
        return;
    }
    uint32_t offset = (packet & 7u) * PACKET_BYTES;
    for (uint32_t i = 0; i != requested; ++i) data[i] = bridge.sector[offset + i];
    *actual = (uint16_t)requested;
}

static void i2s0_snapshot(uint8_t *data, uint16_t *actual) {
    const volatile uint32_t *base = (const volatile uint32_t *)(uintptr_t)0x400a2000u;
    put32(data, 0x53325349u); /* Wire bytes "IS2S": I2S snapshot ABI v2. */
    put32(data + 4, 12);
    for (uint32_t i = 0; i != 12; ++i)
        put32(data + 8 + i * 4, base[i2s0_safe_offsets[i] / 4]);
    *actual = 56;
}

static void audio_clock_snapshot(uint8_t *data, uint16_t *actual) {
    put32(data, 0x324b4c43u); /* Wire bytes "CLK2". */
    put32(data + 4, 8);
    static const uint32_t addresses[8] = {
        0x4004312cu, 0x400500c0u, 0x40051004u, 0x40051218u,
        0x4005121cu, 0x40052004u, 0x40052100u, 0x40052104u
    };
    for (uint32_t i = 0; i != 8; ++i)
        put32(data + 8 + i * 4, *(const volatile uint32_t *)(uintptr_t)addresses[i]);
    *actual = 40;
}

static void companion_signature(uint8_t *data, uint16_t *actual) {
    const volatile uint8_t *source = (const volatile uint8_t *)(uintptr_t)0x10080000u;
    for (uint32_t i = 0; i != 64; ++i) data[i] = source[i];
    *actual = 64;
}

static void usb0_snapshot(uint8_t *data, uint16_t *actual) {
    const volatile uint8_t *base = (const volatile uint8_t *)(uintptr_t)0x40006100u;
    put32(data, 0x30425355u); /* Wire bytes "USB0". */
    put32(data + 4, 14);
    for (uint32_t i = 0; i != 14; ++i)
        put32(data + 8 + i * 4, *(const volatile uint32_t *)(base + usb0_safe_offsets[i]));
    *actual = 64;
}

static void gpdma_snapshot(uint8_t *data, uint16_t *actual, uint32_t index) {
    const volatile uint32_t *global = (const volatile uint32_t *)(uintptr_t)0x40002000u;
    const volatile uint32_t *channel = (const volatile uint32_t *)(uintptr_t)0x40002100u;
    put32(data, 0x30414d44u); /* Wire bytes "DMA0". */
    put32(data + 4, 7);
    put32(data + 8, global[7]);  /* ENBLDCHNS, read-only. */
    put32(data + 12, global[12]); /* CONFIG. */
    for (uint32_t j = 0; j != 5; ++j)
        put32(data + 16 + j * 4, channel[index * 8 + j]);
    *actual = 36;
}

/* Ordinary fixed SRAM only. Mixed-origin local shadows, not DSP acknowledgement.
 * No lock, pointer traversal, helper invocation, or hardware write. */
static void effect_shadows(uint8_t *data, uint16_t *actual) {
#ifdef MONITOR_HOST_TEST
    extern const volatile uint8_t bridge_test_effect_bytes[5];
    extern const volatile uint32_t bridge_test_wah_word;
    const volatile uint8_t *effects = bridge_test_effect_bytes;
    const volatile uint32_t *wah = &bridge_test_wah_word;
#else
    const volatile uint8_t *effects = (const volatile uint8_t *)(uintptr_t)0x1000553cu;
    const volatile uint32_t *wah = (const volatile uint32_t *)(uintptr_t)0x10007480u;
#endif
    put32(data, 0x31525846u); /* FXR1: raw, non-atomic effect shadows. */
    for (uint32_t i = 0; i != 5; ++i) data[4 + i] = effects[i];
    data[9] = data[10] = data[11] = 0;
    put32(data + 12, *wah);
    *actual = 16;
}

__attribute__((section(".payload.bridge"), used))
uint32_t phase6_bridge(uint32_t setup0, uint32_t setup1, uint8_t *data,
                       uint16_t *actual, uint32_t phase) {
    uint8_t type = (uint8_t)setup0;
    uint8_t request = (uint8_t)(setup0 >> 8);
    uint16_t command = (uint16_t)(setup0 >> 16);
    uint16_t packet = (uint16_t)setup1;
    uint16_t length = (uint16_t)(setup1 >> 16);
    if (request != 0x69) return 0;
#ifndef PHASE6_UPDATE_ONLY
#ifdef PHASE6_BLUETOOTH_WORD_EXPERIMENT
    /* Ordinary SRAM only: selector byte, raw slot pointer, then both fixed
     * 1032-byte slots. Never follow the pointer or touch UART registers.
     * Each word is a separate observation, not a coherent packet capture. */
    if (setup0 == (0x69c0u | (PHASE6_BLUETOOTH_WORD << 16)) &&
        phase == 1 && length == 12 && packet < 518) {
        uint32_t value = packet == 0 ?
            *(const volatile uint8_t *)(uintptr_t)0x100007d2u :
            *(const volatile uint32_t *)(uintptr_t)(packet == 1 ? 0x10008838u :
                0x20000000u + (packet - 2u) * 4u);
        put32(data, 0x31525442u); /* BTR1 */
        put32(data + 4, packet);
        put32(data + 8, value);
        *actual = 12;
        return 1;
    }
#endif
#ifdef PHASE6_CALLBACK_WORD_EXPERIMENT
    /* Fixed USB context only. Packet zero reads the byte count; 1..8 the
     * callback words; 9..16 the corresponding object words. Never dereference
     * returned values. Separate packets are NOT a coherent table snapshot. */
    if (setup0 == (0x69c0u | (PHASE6_CALLBACK_WORD << 16)) &&
        phase == 1 && length == 12 && packet < 17) {
        uint32_t value = packet == 0 ?
            *(const volatile uint8_t *)(uintptr_t)0x10005ad0u :
            *(const volatile uint32_t *)(uintptr_t)(0x10005a90u + (packet - 1u) * 4u);
        put32(data, 0x31524243u); /* CBR1 */
        put32(data + 4, packet);
        put32(data + 8, value);
        *actual = 12;
        return 1;
    }
#endif
#ifdef PHASE6_SERVICE_WORD_EXPERIMENT
    /* Fixed ordinary SRAM snapshots only, never follow table pointers.
     * Object slots: 10004368..10004568. Descriptor arena: 10006940..100070a4.
     * Word copies are not coherent object-lifetime or binding guarantees. */
    if (setup0 == (0x69c0u | (PHASE6_SERVICE_WORD << 16)) &&
        phase == 1 && length == 12 && packet < 601) {
        uint32_t address = packet < 128 ? 0x10004368u + packet * 4u :
                                         0x10006940u + (packet - 128u) * 4u;
        put32(data, 0x31565753u); /* SWV1 */
        put32(data + 4, packet);
        put32(data + 8, *(const volatile uint32_t *)(uintptr_t)address);
        *actual = 12;
        return 1;
    }
#endif
#if defined(PHASE6_DSP_TX_EXPERIMENT) || (!defined(PHASE6_FLASH_PAGE_EXPERIMENT) && !defined(PHASE6_AHB_WORD_EXPERIMENT))
    if (setup0 == (0x69c0u | (PHASE6_DSP_TX_SNAPSHOT << 16)) &&
        phase == 1 && setup1 == (36u << 16)) {
#ifdef MONITOR_HOST_TEST
        extern const volatile uint32_t bridge_test_dsp_tx[8];
        const volatile uint8_t *source = (const volatile uint8_t *)bridge_test_dsp_tx;
#else
        const volatile uint8_t *source = (const volatile uint8_t *)(uintptr_t)0x10003fccu;
#endif
        put32(data, 0x31585444u); /* DTX1, fixed non-atomic metadata only. */
        for (uint32_t i = 0; i != 32; ++i) data[4 + i] = source[i];
        *actual = 36;
        return 1;
    }
#endif
#ifdef PHASE6_AHB_WORD_EXPERIMENT
    /* Fixed ordinary LPC1820 SRAM only. One aligned word per request;
     * a multi-request acquisition is not an atomic snapshot. */
    if (setup0 == (0x69c0u | (PHASE6_AHB_WORD << 16)) &&
        phase == 1 && length == 12 && packet < 2007) {
        const volatile uint32_t *source = (const volatile uint32_t *)(uintptr_t)
            (0x200020a4u + packet * 4u);
        put32(data, 0x31574841u); /* AHW1 */
        put32(data + 4, packet);
        put32(data + 8, *source);
        *actual = 12;
        return 1;
    }
#endif
#ifdef PHASE6_FLASH_PAGE_EXPERIMENT
    if (setup0 == (0x69c0u | (PHASE6_FLASH_PAGE << 16)) &&
        phase == 1 && length == 24 && packet < 32768) {
#ifndef MONITOR_HOST_TEST
        uint32_t control;
        __asm__ volatile("mrs %0, control" : "=r"(control));
        if (control & 1u) { *actual = 0; return 1; }
#endif
#ifdef MONITOR_HOST_TEST
        extern const volatile uint8_t bridge_test_flash_contents[524288];
        extern const volatile uint32_t bridge_test_spifi_status;
        extern const volatile uint32_t bridge_test_flash_capacity;
        uint32_t status = bridge_test_spifi_status;
        uint32_t capacity = bridge_test_flash_capacity;
        const volatile uint8_t *source = bridge_test_flash_contents + packet * 16u;
#else
        uint32_t saved_mask;
        __asm__ volatile("mrs %0, primask\n cpsid i" : "=r"(saved_mask) :: "memory");
        uint32_t status = *(const volatile uint32_t *)(uintptr_t)0x4000301cu;
        uint32_t capacity = *(const volatile uint32_t *)(uintptr_t)0x10007aa4u;
        const volatile uint8_t *source = (const volatile uint8_t *)(uintptr_t)
            (0x14000000u + packet * 16u);
#endif
        /* UM10430 rev3.1 table342: VERSION=2, MCINIT=1, CMD=RESET=0.
         * Reject other hardware revisions; stock's bit-2 polling is not
         * sufficient evidence to reinterpret the documented MCINIT bit. */
        if ((status >> 24) != 2u || (status & 0x13u) != 1u || capacity != 524288u) {
            put32(data, 0x31535246u); /* FRS1: rejection, not flash contents. */
            put32(data + 4, status);
            put32(data + 8, capacity);
            *actual = 12;
#ifndef MONITOR_HOST_TEST
            __asm__ volatile("msr primask, %0" :: "r"(saved_mask) : "memory");
#endif
            return 1;
        }
        /* FRP1: bounded mapped flash read, never issue a controller command. */
        put32(data, 0x31505246u);
        put32(data + 4, packet);
        for (uint32_t i = 0; i != 16; ++i) data[8 + i] = source[i];
        *actual = 24;
#ifndef MONITOR_HOST_TEST
        __asm__ volatile("msr primask, %0" :: "r"(saved_mask) : "memory");
#endif
        return 1;
    }
#endif
#ifdef PHASE6_FLASH_METADATA_EXPERIMENT
    if (setup0 == (0x69c0u | (PHASE6_FLASH_METADATA << 16)) &&
        phase == 1 && setup1 == (20u << 16)) {
#ifdef MONITOR_HOST_TEST
        extern const volatile uint8_t bridge_test_flash_id[3];
        extern const volatile uint32_t bridge_test_flash_capacity;
        extern const volatile uint8_t bridge_test_flash_mode;
        extern const volatile uint32_t bridge_test_flash_backend;
        const volatile uint8_t *id = bridge_test_flash_id;
        uint32_t capacity = bridge_test_flash_capacity;
        uint32_t mode = bridge_test_flash_mode;
        uint32_t backend = bridge_test_flash_backend;
#else
        const volatile uint8_t *id = (const volatile uint8_t *)(uintptr_t)0x10007aa0u;
        uint32_t capacity = *(const volatile uint32_t *)(uintptr_t)0x10007aa4u;
        uint32_t mode = *(const volatile uint8_t *)(uintptr_t)0x10007a60u;
        uint32_t backend = *(const volatile uint32_t *)(uintptr_t)0x10007a9cu;
#endif
        /* Fixed cached RAM only; never follow backend or issue flash commands. */
        put32(data, 0x31534c46u); /* FLS1 */
        data[4] = id[0]; data[5] = id[1]; data[6] = id[2]; data[7] = 0;
        put32(data + 8, capacity);
        put32(data + 12, mode);
        put32(data + 16, backend);
        *actual = 20;
        return 1;
    }
#endif
#ifdef PHASE6_TASK_SNAPSHOT_EXPERIMENT
    if (setup0 == (0x69c0u | (PHASE6_TASK_SNAPSHOT << 16)) && phase == 1 &&
        length == (packet == 16 ? 20 : 52) && packet < 17) {
        put32(data, 0x314b5354u); /* TSK1; fixed records, non-atomic. */
        put32(data + 4, packet);
#ifdef MONITOR_HOST_TEST
        extern const volatile uint32_t bridge_test_tasks[17][11];
        const volatile uint8_t *source = (const volatile uint8_t *)bridge_test_tasks[packet];
#else
        const volatile uint8_t *source = (const volatile uint8_t *)(uintptr_t)
            (0x10007748u + packet * 44);
#endif
        if (packet == 16) {
            uint32_t control, current, head;
#ifdef MONITOR_HOST_TEST
            control = bridge_test_tasks[16][0];
            current = bridge_test_tasks[16][1];
            head = bridge_test_tasks[16][2];
#else
            __asm__ volatile("mrs %0, control" : "=r"(control));
            current = *(const volatile uint32_t *)(uintptr_t)0x10007744u;
            head = *(const volatile uint32_t *)(uintptr_t)0x10000060u;
#endif
            put32(data + 8, control);
            put32(data + 12, current);
            put32(data + 16, head);
        } else {
            /* Raw little-endian SRAM bytes; explicitly non-atomic. */
            for (uint32_t i = 0; i != 44; ++i) data[8 + i] = source[i];
        }
        *actual = length;
        return 1;
    }
#endif
    if (type == 0xc0 && command == PHASE6_AUDIO_RING && phase == 1 &&
        length == 48 && packet < 2) {
#ifdef MONITOR_HOST_TEST
        extern const volatile uint32_t bridge_test_rings[2][10];
        const volatile uint32_t *source = bridge_test_rings[packet];
#else
        const volatile uint32_t *source = (const volatile uint32_t *)(uintptr_t)
            (packet == 0 ? 0x20000810u : 0x20000f38u);
#endif
        put32(data, 0x31474e52u); /* RNG1: metadata only, non-atomic. */
        put32(data + 4, packet);
        for (uint32_t i = 0; i != 10; ++i) put32(data + 8 + i * 4, source[i]);
        *actual = 48;
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_EFFECT_SHADOWS && phase == 1 &&
        length == 16 && packet == 0) {
        effect_shadows(data, actual);
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_BUILD_ID && phase == 1 &&
        length == 32 && packet == 0) {
        static const uint8_t identity[32] = "TTID\1jmainguy-2026083001";
        for (uint32_t i = 0; i != sizeof(identity); ++i) data[i] = identity[i];
        *actual = sizeof(identity);
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_I2S0_SNAPSHOT && phase == 1 && length == 56) {
        i2s0_snapshot(data, actual);
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_AUDIO_CLOCK_SNAPSHOT && phase == 1 && length == 40) {
        audio_clock_snapshot(data, actual);
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_COMPANION_SIGNATURE && phase == 1 && length == 64) {
        companion_signature(data, actual);
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_USB0_SNAPSHOT && phase == 1 && length == 64) {
        usb0_snapshot(data, actual);
        return 1;
    }
    if (type == 0xc0 && command == PHASE6_GPDMA_SNAPSHOT && phase == 1 &&
        length == 36 && packet < 8) {
        gpdma_snapshot(data, actual, packet);
        return 1;
    }
#endif
    if (command < BRIDGE_BEGIN || command > BRIDGE_READ_STAGE) return 0;
    if (type == 0xc0 && command == BRIDGE_STATUS && phase == 1) {
        status_reply(data, actual);
        return 1;
    }
    if (type == 0xc0 && phase == 1 &&
        (command == BRIDGE_READ_ACTIVE || command == BRIDGE_READ_STAGE)) {
        read_packet(data, actual,
                    command == BRIDGE_READ_ACTIVE ? ACTIVE_SECTOR : STAGING_SECTOR,
                    packet, length);
        return 1;
    }
    if (type != 0x40) { bridge.error = E_DIRECTION; return 1; }
    if (phase == 1) {
        /* Zero-length OUT requests have no data phase, so execute the two
         * bodyless operations while accepting their setup packet. */
        if (length == 0 && command == BRIDGE_VERIFY) verify_stage();
        if (length == 0 && command == BRIDGE_ABORT) abort_bridge();
        return 1;
    }
    if (phase != 2) { bridge.error = E_PHASE; return 1; }
    switch (command) {
    case BRIDGE_BEGIN: begin_stage(data, length); break;
    case BRIDGE_WRITE: write_stage(data, length, packet); break;
    case BRIDGE_VERIFY: bridge.error = E_PHASE; break;
    case BRIDGE_COMMIT: commit_stage(data, length); break;
    case BRIDGE_ABORT: bridge.error = E_PHASE; break;
    default: bridge.error = E_DIRECTION; break;
    }
    return 1;
}
