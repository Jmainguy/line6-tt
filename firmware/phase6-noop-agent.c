#include <stdint.h>

#include "tt-agent-abi.h"

__attribute__((section(".agent.entry"), used))
uint32_t tt_noop_agent(volatile struct tt_agent_mailbox *mailbox,
                       uint32_t command, uint8_t *data, uint32_t *length) {
    if (mailbox->magic != TT_AGENT_MAILBOX_MAGIC ||
        mailbox->abi_version != TT_AGENT_ABI_VERSION || !length) return 1;
    if (command == TT_AGENT_CMD_START) {
        mailbox->state = 2;
        ++mailbox->heartbeat;
        *length = 0;
        return 0;
    }
    if (command == TT_AGENT_CMD_CAPABILITIES && *length >= 16) {
        data[0] = 'N'; data[1] = 'O'; data[2] = 'P'; data[3] = '1';
        data[4] = 1; data[5] = data[6] = data[7] = 0;
        data[8] = 7; data[9] = data[10] = data[11] = 0;
        uint32_t generation = mailbox->generation;
        for (uint32_t i = 0; i != 4; ++i) data[12 + i] = (uint8_t)(generation >> (i * 8));
        *length = 16;
        return 0;
    }
    if (command == TT_AGENT_CMD_HEARTBEAT && *length >= 8) {
        ++mailbox->heartbeat;
        data[0] = 'H'; data[1] = 'B'; data[2] = 'T'; data[3] = '1';
        for (uint32_t i = 0; i != 4; ++i)
            data[4 + i] = (uint8_t)(mailbox->heartbeat >> (i * 8));
        *length = 8;
        return 0;
    }
    if (command == TT_AGENT_CMD_TRANSFORM && *length <= 64) {
        for (uint32_t i = 0; i != *length; ++i) data[i] ^= 0xa5u;
        ++mailbox->heartbeat;
        return 0;
    }
    if (command == TT_AGENT_CMD_STOP) {
        mailbox->state = 0;
        *length = 0;
        return 0;
    }
    return 2;
}
