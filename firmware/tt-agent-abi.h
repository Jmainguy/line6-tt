#ifndef TT_AGENT_ABI_H
#define TT_AGENT_ABI_H

#include <stdint.h>

enum {
    TT_AGENT_MAGIC = 0x31544741u,       /* AGT1 */
    TT_AGENT_ABI_VERSION = 1u,
    TT_AGENT_WINDOW_START = 0x20002400u,
    TT_AGENT_WINDOW_END = 0x20004000u,
    TT_AGENT_ENTRY_OFFSET = 32u,
    TT_AGENT_MAILBOX_MAGIC = 0x3142584du, /* MXB1 */
    TT_AGENT_CMD_START = 0u,
    TT_AGENT_CMD_CAPABILITIES = 1u,
    TT_AGENT_CMD_HEARTBEAT = 2u,
    TT_AGENT_CMD_TRANSFORM = 3u,
    TT_AGENT_CMD_STOP = 4u,
};

struct tt_agent_header {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t image_length;
    uint32_t entry_offset;
    uint32_t capabilities;
    uint32_t reserved[3];
};

struct tt_agent_mailbox {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t generation;
    uint32_t state;
    uint32_t heartbeat;
    uint32_t last_command;
    uint32_t last_status;
    uint32_t last_fault;
};

typedef uint32_t (*tt_agent_entry_fn)(volatile struct tt_agent_mailbox *,
                                      uint32_t, uint8_t *, uint32_t *);

#endif
