#include <stdint.h>

#include "tt-agent-abi.h"
#include "tt-crc32.h"

enum {
    TT_LOADER_INFO = 0x30,
    TT_AGENT_BEGIN = 0x31,
    TT_AGENT_CHUNK = 0x32,
    TT_AGENT_VERIFY = 0x33,
    TT_AGENT_START = 0x34,
    TT_AGENT_STATUS = 0x35,
    TT_AGENT_COMMAND = 0x36,
    TT_AGENT_STOP = 0x37,
#ifdef TT_AGENT_COMMAND_OUT_V2
    TT_AGENT_COMMAND_OUT = 0x38,
    TT_LOADER_FEATURE_COMMAND_OUT = 1u,
#endif
    TT_LOADER_CONFIRM = 0x31444f47u, /* GOD1, explicit activation token. */
    TT_LOADER_IDLE = 0,
    TT_LOADER_RECEIVING = 1,
    TT_LOADER_VERIFIED = 2,
    TT_LOADER_ACTIVE = 3,
    TT_LOADER_ERROR_LENGTH = 1,
    TT_LOADER_ERROR_SEQUENCE = 2,
    TT_LOADER_ERROR_CRC = 3,
    TT_LOADER_ERROR_HEADER = 4,
    TT_LOADER_ERROR_STATE = 5,
    TT_LOADER_ERROR_AGENT = 6,
    TT_LOADER_MAX_CHUNK = 64,
};

struct tt_loader_state {
    struct tt_agent_mailbox mailbox;
    uint32_t state;
    uint32_t error;
    uint32_t image_length;
    uint32_t expected_crc;
    uint32_t observed_crc;
    uint32_t received;
};

__attribute__((section(".loader.state"), used))
static volatile struct tt_loader_state loader = {
    .mailbox = {.magic = TT_AGENT_MAILBOX_MAGIC, .abi_version = TT_AGENT_ABI_VERSION},
};

#ifdef TT_AGENT_LOADER_HOST_TEST
extern uint8_t tt_loader_test_window[TT_AGENT_WINDOW_END - TT_AGENT_WINDOW_START];
extern uint32_t tt_loader_test_agent_call(volatile struct tt_agent_mailbox *,
                                          uint32_t, uint8_t *, uint32_t *);
#define AGENT_WINDOW tt_loader_test_window
#else
#define AGENT_WINDOW ((volatile uint8_t *)(uintptr_t)TT_AGENT_WINDOW_START)
#endif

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

static void reset_session(void) {
    loader.state = TT_LOADER_IDLE;
    loader.error = 0;
    loader.image_length = 0;
    loader.expected_crc = 0;
    loader.observed_crc = 0;
    loader.received = 0;
    loader.mailbox.state = 0;
    loader.mailbox.heartbeat = 0;
    loader.mailbox.last_command = 0;
    loader.mailbox.last_status = 0;
    loader.mailbox.last_fault = 0;
}

static int valid_header(void) {
    const volatile uint32_t *h = (const volatile uint32_t *)AGENT_WINDOW;
    return h[0] == TT_AGENT_MAGIC && h[1] == TT_AGENT_ABI_VERSION &&
           h[2] == loader.image_length && h[3] == TT_AGENT_ENTRY_OFFSET &&
           h[5] == 0 && h[6] == 0 && h[7] == 0;
}

static void verify_image(void) {
    if (loader.state != TT_LOADER_RECEIVING || loader.received != loader.image_length) {
        loader.error = TT_LOADER_ERROR_STATE;
        return;
    }
    uint32_t crc = 0xffffffffu;
    crc = tt_crc_update(crc, (const uint8_t *)AGENT_WINDOW, loader.image_length);
    loader.observed_crc = ~crc;
    if (loader.observed_crc != loader.expected_crc) loader.error = TT_LOADER_ERROR_CRC;
    else if (!valid_header()) loader.error = TT_LOADER_ERROR_HEADER;
    else { loader.error = 0; loader.state = TT_LOADER_VERIFIED; }
}

static uint32_t invoke_agent(uint32_t command, uint8_t *data, uint32_t *length) {
    loader.mailbox.last_command = command;
#ifdef TT_AGENT_LOADER_HOST_TEST
    uint32_t status = tt_loader_test_agent_call(&loader.mailbox, command, data, length);
#else
    tt_agent_entry_fn entry = (tt_agent_entry_fn)(uintptr_t)
        (TT_AGENT_WINDOW_START + TT_AGENT_ENTRY_OFFSET + 1u);
    __asm__ volatile("dsb\n isb" ::: "memory");
    uint32_t status = entry(&loader.mailbox, command, data, length);
    __asm__ volatile("dsb" ::: "memory");
#endif
    loader.mailbox.last_status = status;
    if (status != 0) loader.error = TT_LOADER_ERROR_AGENT;
    return status;
}

__attribute__((section(".loader.code"), used))
uint32_t tt_agent_loader(uint32_t setup0, uint32_t setup1, uint8_t *data,
                         uint16_t *actual, uint32_t phase) {
    uint8_t type = (uint8_t)setup0;
    uint8_t request = (uint8_t)(setup0 >> 8);
    uint16_t command = (uint16_t)(setup0 >> 16);
    uint16_t packet = (uint16_t)setup1;
    uint16_t length = (uint16_t)(setup1 >> 16);
    if (request != 0x69) return 0;

    if (command == TT_LOADER_INFO && type == 0xc0 && phase == 1 &&
        packet == 0 && length == 32) {
        put32(data, 0x314c5454u); /* TTL1 */
        put32(data + 4, TT_AGENT_ABI_VERSION);
        put32(data + 8, TT_AGENT_WINDOW_START);
        put32(data + 12, TT_AGENT_WINDOW_END);
        put32(data + 16, TT_AGENT_ENTRY_OFFSET);
        put32(data + 20, TT_LOADER_MAX_CHUNK);
        put32(data + 24, sizeof(loader));
#ifdef TT_AGENT_COMMAND_OUT_V2
        put32(data + 28, TT_LOADER_FEATURE_COMMAND_OUT);
#else
        put32(data + 28, 0);
#endif
        *actual = 32;
        return 1;
    }
    if (command == TT_AGENT_STATUS && type == 0xc0 && phase == 1 &&
        packet == 0 && length == 48) {
        put32(data, 0x31535441u); /* ATS1 */
        put32(data + 4, loader.state);
        put32(data + 8, loader.error);
        put32(data + 12, loader.image_length);
        put32(data + 16, loader.received);
        put32(data + 20, loader.expected_crc);
        put32(data + 24, loader.observed_crc);
        put32(data + 28, loader.mailbox.generation);
        put32(data + 32, loader.mailbox.state);
        put32(data + 36, loader.mailbox.heartbeat);
        put32(data + 40, loader.mailbox.last_status);
        put32(data + 44, loader.mailbox.last_fault);
        *actual = 48;
        return 1;
    }
    /* The stock callback sees every OUT SETUP in phase 1. Claim a known
     * command there so USB schedules its data phase. A zero-length VERIFY has
     * no phase 2 and therefore executes while accepting SETUP. */
    if (type == 0x40 && phase == 1 && packet == 0 &&
        command == TT_AGENT_VERIFY && length == 0) {
        verify_image();
        return 1;
    }
    if (type == 0x40 && phase == 1 &&
        (command == TT_AGENT_BEGIN || command == TT_AGENT_CHUNK ||
         command == TT_AGENT_START || command == TT_AGENT_STOP)) return 1;
    if (command == TT_AGENT_BEGIN && type == 0x40 && phase == 2 &&
        packet == 0 && length == 16) {
        reset_session();
        if (get32(data) != TT_AGENT_MAGIC ||
            get32(data + 4) < TT_AGENT_ENTRY_OFFSET + 2u ||
            get32(data + 4) > TT_AGENT_WINDOW_END - TT_AGENT_WINDOW_START ||
            get32(data + 12) != TT_AGENT_ABI_VERSION) {
            loader.error = TT_LOADER_ERROR_LENGTH;
        } else {
            loader.image_length = get32(data + 4);
            loader.expected_crc = get32(data + 8);
            ++loader.mailbox.generation;
            loader.state = TT_LOADER_RECEIVING;
        }
        return 1;
    }
    if (command == TT_AGENT_CHUNK && type == 0x40 && phase == 2) {
        uint32_t offset = (uint32_t)packet * TT_LOADER_MAX_CHUNK;
        if (loader.state != TT_LOADER_RECEIVING || length == 0 ||
            length > TT_LOADER_MAX_CHUNK || offset != loader.received ||
            offset + length > loader.image_length) {
            loader.error = TT_LOADER_ERROR_SEQUENCE;
        } else {
            for (uint32_t i = 0; i != length; ++i) AGENT_WINDOW[offset + i] = data[i];
            loader.received += length;
        }
        return 1;
    }
    if (command == TT_AGENT_START && type == 0x40 && phase == 2 &&
        packet == 0 && length == 4) {
        if (loader.state != TT_LOADER_VERIFIED || get32(data) != TT_LOADER_CONFIRM) {
            loader.error = TT_LOADER_ERROR_STATE;
        } else {
            uint32_t n = 0;
            loader.mailbox.state = 1;
            if (invoke_agent(TT_AGENT_CMD_START, data, &n) == 0)
                loader.state = TT_LOADER_ACTIVE;
        }
        return 1;
    }
    if (command == TT_AGENT_COMMAND && type == 0xc0 && phase == 1 &&
        loader.state == TT_LOADER_ACTIVE && length <= TT_LOADER_MAX_CHUNK) {
        uint32_t n = length;
        if (invoke_agent(packet, data, &n) != 0 || n > length) *actual = 0;
        else *actual = (uint16_t)n;
        return 1;
    }
#ifdef TT_AGENT_COMMAND_OUT_V2
    if (command == TT_AGENT_COMMAND_OUT && type == 0x40 && phase == 1 &&
        loader.state == TT_LOADER_ACTIVE && length <= TT_LOADER_MAX_CHUNK)
        return 1;
    if (command == TT_AGENT_COMMAND_OUT && type == 0x40 && phase == 2 &&
        loader.state == TT_LOADER_ACTIVE && length <= TT_LOADER_MAX_CHUNK) {
        uint32_t n = length;
        (void)invoke_agent(packet, data, &n);
        return 1;
    }
#endif
    if (command == TT_AGENT_STOP && type == 0x40 && phase == 2 &&
        packet == 0 && length == 4) {
        if (loader.state == TT_LOADER_ACTIVE && get32(data) == TT_LOADER_CONFIRM) {
            uint32_t n = 0;
            (void)invoke_agent(TT_AGENT_CMD_STOP, data, &n);
        }
        reset_session();
        ++loader.mailbox.generation;
        return 1;
    }
    return 0;
}
