#define MONITOR_HOST_TEST 1
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

uint8_t monitor_test_primary[56380];
uint8_t monitor_test_secondary[118788];

uint32_t monitor_test_register(uint32_t address) {
    return address ^ UINT32_C(0xa5a5a5a5);
}

#include "../firmware/phase3-monitor.c"

static uint32_t get_u32(const uint8_t *source) {
    return (uint32_t)source[0] | ((uint32_t)source[1] << 8) |
           ((uint32_t)source[2] << 16) | ((uint32_t)source[3] << 24);
}

static uint32_t setup0(uint8_t type, uint16_t command) {
    return type | (UINT32_C(0x69) << 8) | ((uint32_t)command << 16);
}

static uint32_t setup1(uint16_t sequence, uint16_t length) {
    return sequence | ((uint32_t)length << 16);
}

static void verify_response(const uint8_t *buffer, uint16_t length,
                            uint8_t command, uint16_t sequence) {
    assert(length >= 16 && length <= 64);
    assert(memcmp(buffer, "TTM1", 4) == 0);
    assert(buffer[4] == 1 && buffer[5] == command);
    assert((uint16_t)(buffer[8] | (buffer[9] << 8)) == sequence);
    uint16_t body = (uint16_t)(buffer[10] | (buffer[11] << 8));
    assert(length == 12 + body + 4);
    assert(get_u32(buffer + 12 + body) == crc32(buffer, 12 + body));
}

static void print_vector(const char *name, const uint8_t *buffer, uint16_t length) {
    printf("%s length=%u hex=", name, length);
    for (uint16_t index = 0; index < length; ++index) {
        printf("%02x", buffer[index]);
    }
    putchar('\n');
}

int main(void) {
    for (uint32_t i = 0; i < sizeof(monitor_test_primary); ++i) {
        monitor_test_primary[i] = (uint8_t)i;
    }
    for (uint32_t i = 0; i < sizeof(monitor_test_secondary); ++i) {
        monitor_test_secondary[i] = (uint8_t)(i ^ 0x5a);
    }

    uint8_t buffer[80];
    uint16_t length = 0;
    memset(buffer, 0xcc, sizeof(buffer));
    assert(phase3_monitor(setup0(0xc0, CMD_PING), setup1(42, 64), buffer,
                          &length, 1) == 1);
    verify_response(buffer, length, CMD_PING, 42);
    assert(get_u32(buffer + 12) == UINT32_C(0x474e4950));
    print_vector("ping-seq42", buffer, length);

    assert(phase3_monitor(setup0(0xc0, CMD_GET_CAPABILITIES), setup1(3, 64),
                          buffer, &length, 1) == 1);
    verify_response(buffer, length, CMD_GET_CAPABILITIES, 3);
    assert(get_u32(buffer + 12) == 0x7f);
    print_vector("capabilities-seq3", buffer, length);

    /* Block 1174 crosses from the final 28 primary bytes into secondary. */
    assert(phase3_monitor(setup0(0xc0, CMD_READ_ALLOWED_MEMORY),
                          setup1(1174, 64), buffer, &length, 1) == 1);
    verify_response(buffer, length, CMD_READ_ALLOWED_MEMORY, 1174);
    for (unsigned i = 0; i < 28; ++i) {
        assert(buffer[12 + i] == monitor_test_primary[56352 + i]);
    }
    for (unsigned i = 0; i < 20; ++i) {
        assert(buffer[12 + 28 + i] == monitor_test_secondary[i]);
    }
    print_vector("read-primary-secondary-crossing-block1174", buffer, length);

    /* Final block is sixteen bytes and the next index is rejected. */
    assert(phase3_monitor(setup0(0xc0, CMD_READ_ALLOWED_MEMORY),
                          setup1(3649, 64), buffer, &length, 1) == 1);
    verify_response(buffer, length, CMD_READ_ALLOWED_MEMORY, 3649);
    assert(buffer[10] == 16);
    print_vector("read-final-block3649", buffer, length);
    assert(phase3_monitor(setup0(0xc0, CMD_READ_ALLOWED_MEMORY),
                          setup1(3650, 64), buffer, &length, 1) == 1);
    verify_response(buffer, length, CMD_READ_ALLOWED_MEMORY, 3650);
    assert(buffer[6] == STATUS_OUT_OF_RANGE);
    print_vector("read-out-of-range-block3650", buffer, length);

    assert(phase3_monitor(setup0(0xc0, 0xff), setup1(9, 64), buffer,
                          &length, 1) == 1);
    verify_response(buffer, length, 0xff, 9);
    assert(buffer[6] == STATUS_UNKNOWN_COMMAND);
    print_vector("unknown-command", buffer, length);
    assert(phase3_monitor(setup0(0xc0, CMD_RESET_MONITOR), setup1(9, 64),
                          buffer, &length, 1) == 1);
    verify_response(buffer, length, CMD_RESET_MONITOR, 9);

    /* Wrong bRequest is unhandled; non-setup phases do no work. */
    assert(phase3_monitor(UINT32_C(0x000001c0), setup1(0, 64), buffer,
                          &length, 1) == 0);
    assert(phase3_monitor(setup0(0xc0, CMD_PING), setup1(0, 64), buffer,
                          &length, 2) == 1);

    /* Sample every command, sequence edge, and requested length for bounds. */
    const uint16_t sequences[] = {0, 1, 1173, 1174, 3649, 3650, 65535};
    for (unsigned command = 0; command < 256; ++command) {
        for (unsigned s = 0; s < sizeof(sequences) / sizeof(sequences[0]); ++s) {
            for (unsigned requested = 0; requested <= 64; ++requested) {
                memset(buffer, 0xcc, sizeof(buffer));
                length = 0xffff;
                phase3_monitor(setup0(0xc0, (uint16_t)command),
                               setup1(sequences[s], (uint16_t)requested),
                               buffer, &length, 1);
                assert(length <= requested);
                for (unsigned guard = 64; guard < sizeof(buffer); ++guard) {
                    assert(buffer[guard] == 0xcc);
                }
            }
        }
    }
    return 0;
}
