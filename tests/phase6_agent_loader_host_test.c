#include <assert.h>
#include <stdint.h>
#include <string.h>

#define TT_AGENT_LOADER_HOST_TEST
#include "../firmware/phase6-agent-loader.c"

uint8_t tt_loader_test_window[TT_AGENT_WINDOW_END - TT_AGENT_WINDOW_START];

uint32_t tt_loader_test_agent_call(volatile struct tt_agent_mailbox *mailbox,
                                   uint32_t command, uint8_t *data, uint32_t *length) {
    if (command == TT_AGENT_CMD_START || command == TT_AGENT_CMD_STOP) {
        mailbox->state = command == TT_AGENT_CMD_START ? 2 : 0;
        *length = 0;
        return 0;
    }
    if (command == TT_AGENT_CMD_HEARTBEAT && *length >= 8) {
        ++mailbox->heartbeat;
        memcpy(data, "HBT1", 4);
        memcpy(data + 4, (const void *)&mailbox->heartbeat, 4);
        *length = 8;
        return 0;
    }
    return 2;
}

static uint32_t s0(uint8_t type, uint16_t command) {
    return type | (0x69u << 8) | ((uint32_t)command << 16);
}

static uint32_t s1(uint16_t packet, uint16_t length) {
    return packet | ((uint32_t)length << 16);
}

static void put(uint8_t *p, uint32_t v) { memcpy(p, &v, 4); }

int main(void) {
    uint8_t data[64] = {0};
    uint16_t actual = 0;
    assert(!tt_agent_loader(s0(0xc0, TT_LOADER_INFO) ^ (1u << 8), s1(0, 32), data, &actual, 1));
    assert(tt_agent_loader(s0(0xc0, TT_LOADER_INFO), s1(0, 32), data, &actual, 1));
    assert(actual == 32 && memcmp(data, "TTL1", 4) == 0);
    assert(get32(data + 8) == TT_AGENT_WINDOW_START);
    assert(get32(data + 12) == TT_AGENT_WINDOW_END);

    uint8_t image[96] = {0};
    put(image, TT_AGENT_MAGIC);
    put(image + 4, TT_AGENT_ABI_VERSION);
    put(image + 8, sizeof(image));
    put(image + 12, TT_AGENT_ENTRY_OFFSET);
    uint32_t crc = ~tt_crc_update(0xffffffffu, image, sizeof(image));
    put(data, TT_AGENT_MAGIC); put(data + 4, sizeof(image));
    put(data + 8, crc); put(data + 12, TT_AGENT_ABI_VERSION);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_BEGIN), s1(0, 16), data, &actual, 1));
    assert(loader.state == TT_LOADER_IDLE);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_BEGIN), s1(0, 16), data, &actual, 2));
    memcpy(data, image, 64);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_CHUNK), s1(0, 64), data, &actual, 2));
    memcpy(data, image + 64, 32);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_CHUNK), s1(1, 32), data, &actual, 2));
    assert(tt_agent_loader(s0(0x40, TT_AGENT_VERIFY), s1(0, 0), data, &actual, 1));
    assert(loader.state == TT_LOADER_VERIFIED && loader.error == 0);
    put(data, TT_LOADER_CONFIRM);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_START), s1(0, 4), data, &actual, 2));
    assert(loader.state == TT_LOADER_ACTIVE && loader.mailbox.state == 2);
    memset(data, 0, 8); actual = 0;
    assert(tt_agent_loader(s0(0xc0, TT_AGENT_COMMAND), s1(TT_AGENT_CMD_HEARTBEAT, 8), data, &actual, 1));
    assert(actual == 8 && memcmp(data, "HBT1", 4) == 0 && get32(data + 4) == 1);
    put(data, TT_LOADER_CONFIRM);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_STOP), s1(0, 4), data, &actual, 2));
    assert(loader.state == TT_LOADER_IDLE && loader.mailbox.state == 0);

    /* Out-of-order data and corrupt images fail closed. */
    put(data, TT_AGENT_MAGIC); put(data + 4, sizeof(image));
    put(data + 8, crc ^ 1); put(data + 12, TT_AGENT_ABI_VERSION);
    assert(tt_agent_loader(s0(0x40, TT_AGENT_BEGIN), s1(0, 16), data, &actual, 2));
    assert(tt_agent_loader(s0(0x40, TT_AGENT_CHUNK), s1(1, 1), data, &actual, 2));
    assert(loader.error == TT_LOADER_ERROR_SEQUENCE && loader.received == 0);
    return 0;
}
