#include <stdint.h>
#ifdef PHASE6_SHARED_CRC
#include "tt-crc32.h"
#endif

#ifdef MONITOR_HOST_TEST
extern uint8_t monitor_test_primary[56380];
extern uint8_t monitor_test_secondary[118788];
extern uint32_t monitor_test_register(uint32_t address);
#endif

enum {
    MONITOR_VERSION = 1,
    RESPONSE_HEADER_SIZE = 12,
    RESPONSE_CRC_SIZE = 4,
    MAX_RESPONSE_SIZE = 64,
    MAX_BODY_SIZE = MAX_RESPONSE_SIZE - RESPONSE_HEADER_SIZE - RESPONSE_CRC_SIZE,
    CMD_PING = 1,
    CMD_GET_CAPABILITIES = 2,
    CMD_GET_FIRMWARE_INFO = 3,
    CMD_GET_HEALTH = 4,
    CMD_READ_ALLOWED_MEMORY = 5,
    CMD_RESET_MONITOR = 6,
    CMD_RESET_DEVICE = 7,
    STATUS_OK = 0,
    STATUS_BAD_DIRECTION = 1,
    STATUS_BAD_PHASE = 2,
    STATUS_UNKNOWN_COMMAND = 3,
    STATUS_BAD_CONFIRMATION = 4,
    STATUS_OUT_OF_RANGE = 5,
};

static void put_u16(uint8_t *destination, uint16_t value) {
    destination[0] = (uint8_t)value;
    destination[1] = (uint8_t)(value >> 8);
}

static void put_u32(uint8_t *destination, uint32_t value) {
    destination[0] = (uint8_t)value;
    destination[1] = (uint8_t)(value >> 8);
    destination[2] = (uint8_t)(value >> 16);
    destination[3] = (uint8_t)(value >> 24);
}

static __attribute__((always_inline)) inline uint32_t
crc32(const uint8_t *data, uint32_t length) {
#ifdef PHASE6_SHARED_CRC
    return ~tt_crc_update(UINT32_C(0xffffffff), data, length);
#else
    uint32_t crc = UINT32_C(0xffffffff);
    for (uint32_t index = 0; index < length; ++index) {
        crc ^= data[index];
        for (uint32_t bit = 0; bit < 8; ++bit) {
            uint32_t mask = UINT32_C(0) - (crc & UINT32_C(1));
            crc = (crc >> 1) ^ (UINT32_C(0xedb88320) & mask);
        }
    }
    return ~crc;
#endif
}

static uint32_t min_u32(uint32_t left, uint32_t right) {
    return left < right ? left : right;
}

static void copy_from_volatile(uint8_t *destination, const volatile uint8_t *source,
                               uint32_t length) {
#ifdef MONITOR_HOST_TEST
    uintptr_t address = (uintptr_t)source;
    const uint8_t *test_source;
    if (address >= UINT32_C(0x10008ee0) && address < UINT32_C(0x10016b1c)) {
        test_source = monitor_test_primary + (address - UINT32_C(0x10008ee0));
    } else {
        test_source = monitor_test_secondary + (address - UINT32_C(0x14010000));
    }
    for (uint32_t index = 0; index < length; ++index) {
        destination[index] = test_source[index];
    }
#else
    for (uint32_t index = 0; index < length; ++index) {
        destination[index] = source[index];
    }
#endif
}

static uint32_t read_special_register(uint32_t address) {
#ifdef MONITOR_HOST_TEST
    return monitor_test_register(address);
#else
    return *(const volatile uint32_t *)(uintptr_t)address;
#endif
}

static __attribute__((always_inline)) inline void
finish_response(uint8_t *buffer, uint8_t command, uint8_t status,
                uint16_t sequence, uint16_t body_length,
                uint16_t requested_length, uint16_t *actual_length) {
    buffer[0] = 'T';
    buffer[1] = 'T';
    buffer[2] = 'M';
    buffer[3] = '1';
    buffer[4] = MONITOR_VERSION;
    buffer[5] = command;
    buffer[6] = status;
    buffer[7] = 0;
    put_u16(buffer + 8, sequence);
    put_u16(buffer + 10, body_length);
    uint32_t total = RESPONSE_HEADER_SIZE + body_length + RESPONSE_CRC_SIZE;
    put_u32(buffer + RESPONSE_HEADER_SIZE + body_length, crc32(buffer, total - 4));
    *actual_length = (uint16_t)min_u32(total, requested_length);
}

static void system_reset(void) {
#ifdef MONITOR_HOST_TEST
    __builtin_trap();
#else
    volatile uint32_t *aircr = (volatile uint32_t *)(uintptr_t)UINT32_C(0xe000ed0c);
    __asm__ volatile("dsb" ::: "memory");
    *aircr = UINT32_C(0x05fa0004);
    __asm__ volatile("dsb" ::: "memory");
    for (;;) {
        __asm__ volatile("nop");
    }
#endif
}

#ifdef PHASE3_AHB_MONITOR
__attribute__((section(".ahb_monitor"), used))
#else
__attribute__((section(".payload.monitor"), used))
#endif
uint32_t phase3_monitor(uint32_t setup0, uint32_t setup1, uint8_t *buffer,
                        uint16_t *actual_length, uint32_t phase) {
    uint8_t request_type = (uint8_t)setup0;
    uint8_t request = (uint8_t)(setup0 >> 8);
    uint16_t command = (uint16_t)(setup0 >> 16);
    uint16_t sequence = (uint16_t)setup1;
    uint16_t requested_length = (uint16_t)(setup1 >> 16);

    if (request != UINT8_C(0x69)) {
        return 0;
    }
    if (phase != 1) {
        return 1;
    }
    if (request_type != UINT8_C(0xc0)) {
        if (request_type == UINT8_C(0x40) && command == CMD_RESET_DEVICE &&
            sequence == UINT16_C(0x5253)) {
            system_reset();
        }
        finish_response(buffer, (uint8_t)command, STATUS_BAD_DIRECTION, sequence, 0,
                        requested_length, actual_length);
        return 1;
    }

    uint16_t body_length = 0;
    uint8_t status = STATUS_OK;
    switch (command) {
    case CMD_PING:
        put_u32(buffer + RESPONSE_HEADER_SIZE, UINT32_C(0x474e4950));
        body_length = 4;
        break;
    case CMD_GET_CAPABILITIES:
        put_u32(buffer + RESPONSE_HEADER_SIZE, UINT32_C(0x0000007f));
        put_u16(buffer + RESPONSE_HEADER_SIZE + 4, MAX_RESPONSE_SIZE);
        put_u16(buffer + RESPONSE_HEADER_SIZE + 6, MAX_BODY_SIZE);
        put_u32(buffer + RESPONSE_HEADER_SIZE + 8, UINT32_C(3650));
        body_length = 12;
        break;
    case CMD_GET_FIRMWARE_INFO:
        put_u32(buffer + RESPONSE_HEADER_SIZE, UINT32_C(0x02610000));
        put_u32(buffer + RESPONSE_HEADER_SIZE + 4, UINT32_C(0x10008ee0));
        put_u32(buffer + RESPONSE_HEADER_SIZE + 8, UINT32_C(56380));
        put_u32(buffer + RESPONSE_HEADER_SIZE + 12, UINT32_C(0x14010000));
        put_u32(buffer + RESPONSE_HEADER_SIZE + 16, UINT32_C(118788));
        body_length = 20;
        break;
    case CMD_GET_HEALTH:
        put_u32(buffer + RESPONSE_HEADER_SIZE, read_special_register(UINT32_C(0xe000ed00)));
        put_u32(buffer + RESPONSE_HEADER_SIZE + 4,
                read_special_register(UINT32_C(0xe000ed0c)));
        put_u32(buffer + RESPONSE_HEADER_SIZE + 8,
                read_special_register(UINT32_C(0xe000ed24)));
        {
            uint32_t ipsr;
#ifdef MONITOR_HOST_TEST
            ipsr = 0;
#else
            __asm__ volatile("mrs %0, ipsr" : "=r"(ipsr));
#endif
            put_u32(buffer + RESPONSE_HEADER_SIZE + 12, ipsr);
        }
        body_length = 16;
        break;
    case CMD_READ_ALLOWED_MEMORY: {
        uint32_t offset = (uint32_t)sequence * MAX_BODY_SIZE;
        const volatile uint8_t *source;
        uint32_t remaining;
        if (offset < UINT32_C(56380)) {
            source = (const volatile uint8_t *)(uintptr_t)(UINT32_C(0x10008ee0) + offset);
            remaining = UINT32_C(56380) - offset;
        } else {
            offset -= UINT32_C(56380);
            if (offset >= UINT32_C(118788)) {
                status = STATUS_OUT_OF_RANGE;
                break;
            }
            source = (const volatile uint8_t *)(uintptr_t)(UINT32_C(0x14010000) + offset);
            remaining = UINT32_C(118788) - offset;
        }
        body_length = (uint16_t)min_u32(remaining, MAX_BODY_SIZE);
        copy_from_volatile(buffer + RESPONSE_HEADER_SIZE, source, body_length);
        if (offset < UINT32_C(56380) && body_length < MAX_BODY_SIZE) {
            uint16_t second_length = (uint16_t)(MAX_BODY_SIZE - body_length);
            copy_from_volatile(buffer + RESPONSE_HEADER_SIZE + body_length,
                               (const volatile uint8_t *)(uintptr_t)UINT32_C(0x14010000),
                               second_length);
            body_length = MAX_BODY_SIZE;
        }
        break;
    }
    case CMD_RESET_MONITOR:
        /* The monitor is stateless, so reset is an acknowledged no-op. */
        break;
    case CMD_RESET_DEVICE:
        status = STATUS_BAD_CONFIRMATION;
        break;
    default:
        status = STATUS_UNKNOWN_COMMAND;
        break;
    }
    finish_response(buffer, (uint8_t)command, status, sequence, body_length,
                    requested_length, actual_length);
    return 1;
}
