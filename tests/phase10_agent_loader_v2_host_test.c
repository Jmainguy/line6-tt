#include <assert.h>
#include <stdint.h>
#include <string.h>

#define TT_AGENT_LOADER_HOST_TEST
#define TT_AGENT_COMMAND_OUT_V2
#include "../firmware/phase6-agent-loader.c"

uint8_t tt_loader_test_window[TT_AGENT_WINDOW_END - TT_AGENT_WINDOW_START];
static uint8_t observed[64];
static uint32_t observed_length;
static uint32_t observed_command;

uint32_t tt_loader_test_agent_call(volatile struct tt_agent_mailbox *mailbox,
                                   uint32_t command, uint8_t *data, uint32_t *length) {
    if (command == TT_AGENT_CMD_START || command == TT_AGENT_CMD_STOP) {
        mailbox->state = command == TT_AGENT_CMD_START ? 2 : 0;
        *length = 0;
        return 0;
    }
    observed_command = command;
    observed_length = *length;
    memcpy(observed, data, *length);
    *length = 0;
    return 0;
}

static uint32_t s0(uint8_t type, uint16_t command) {
    return type | (0x69u << 8) | ((uint32_t)command << 16);
}

static uint32_t s1(uint16_t packet, uint16_t length) {
    return packet | ((uint32_t)length << 16);
}

static void put(uint8_t *p, uint32_t value) { memcpy(p, &value, 4); }

int main(void) {
    uint8_t data[64] = {0};
    uint8_t image[96] = {0};
    uint16_t actual = 0;
    put(image, TT_AGENT_MAGIC);
    put(image + 4, TT_AGENT_ABI_VERSION);
    put(image + 8, sizeof(image));
    put(image + 12, TT_AGENT_ENTRY_OFFSET);
    uint32_t crc = ~tt_crc_update(0xffffffffu, image, sizeof(image));

    assert(tt_agent_loader(s0(0xc0, TT_LOADER_INFO), s1(0, 32), data, &actual, 1));
    assert(actual == 32 && get32(data + 28) == TT_LOADER_FEATURE_COMMAND_OUT);

    put(data, TT_AGENT_MAGIC);
    put(data + 4, sizeof(image));
    put(data + 8, crc);
    put(data + 12, TT_AGENT_ABI_VERSION);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_BEGIN), s1(0, 16), data, &actual, 1));
    assert(tt_agent_loader(s0(0x40, TT_AGENT_BEGIN), s1(0, 16), data, &actual, 2));
    memcpy(data, image, 64);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_CHUNK), s1(0, 64), data, &actual, 2));
    memcpy(data, image + 64, 32);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_CHUNK), s1(1, 32), data, &actual, 2));
    assert(tt_agent_loader(s0(0x40, TT_AGENT_VERIFY), s1(0, 0), data, &actual, 1));
    put(data, TT_LOADER_CONFIRM);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_START), s1(0, 4), data, &actual, 2));

    memcpy(data, "outbound", 8);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_COMMAND_OUT), s1(0x234, 8), data, &actual, 1));
    assert(tt_agent_loader(s0(0x40, TT_AGENT_COMMAND_OUT), s1(0x234, 8), data, &actual, 2));
    assert(observed_command == 0x234 && observed_length == 8);
    assert(memcmp(observed, "outbound", 8) == 0);

    /* Wrong direction, oversize and inactive sessions are never claimed. */
    assert(!tt_agent_loader(s0(0xc0, TT_AGENT_COMMAND_OUT), s1(0x234, 8), data, &actual, 1));
    assert(!tt_agent_loader(s0(0x40, TT_AGENT_COMMAND_OUT), s1(0x234, 65), data, &actual, 1));
    put(data, TT_LOADER_CONFIRM);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_STOP), s1(0, 4), data, &actual, 2));
    assert(!tt_agent_loader(s0(0x40, TT_AGENT_COMMAND_OUT), s1(0x234, 8), data, &actual, 1));
    return 0;
}
