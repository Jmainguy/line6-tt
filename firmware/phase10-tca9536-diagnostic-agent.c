#include <stdint.h>

#include "phase10-lpc-i2c0.h"
#include "tt-agent-abi.h"

static void put32(uint8_t *p, uint32_t v) {
    p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); p[2]=(uint8_t)(v>>16); p[3]=(uint8_t)(v>>24);
}

static uint32_t enter_critical(void) {
    uint32_t value;
    __asm__ volatile("mrs %0, primask\ncpsid i" : "=r"(value) :: "memory");
    return value;
}

static void leave_critical(uint32_t value) {
    if (!(value & 1u)) __asm__ volatile("cpsie i" ::: "memory");
}

static uint32_t inspect(uint8_t *data, uint32_t *length) {
    static const uint8_t registers[4] = {0x00u, 0x01u, 0x03u, 0x50u};
    struct tt_lpc_i2c0 bus;
    uint8_t values[4] = {0xffu,0xffu,0xffu,0xffu};
    uint32_t saved_primask;
    uint32_t completed = 0u;
    uint32_t index;
    if (*length < 36u) return 3u;
    tt_lpc_i2c0_init(&bus);
    saved_primask = enter_critical();
    for (index=0u; index<4u; ++index) {
        if (!tt_lpc_i2c0_read_reg(&bus, 0x41u, registers[index], &values[index])) break;
        ++completed;
    }
    leave_critical(saved_primask);
    data[0]='T'; data[1]='C'; data[2]='A'; data[3]='R';
    put32(data+4, completed==4u ? 0u : 1u);
    put32(data+8, completed);
    put32(data+12, bus.last_error);
    put32(data+16, bus.last_status);
    put32(data+20, values[0]);
    put32(data+24, values[1]);
    put32(data+28, values[2]);
    put32(data+32, values[3]);
    *length=36u;
    return 0u;
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_tca9536_diagnostic_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command, uint8_t *data, uint32_t *length) {
    if (mailbox->magic!=TT_AGENT_MAILBOX_MAGIC ||
        mailbox->abi_version!=TT_AGENT_ABI_VERSION || !length) return 1u;
    if (command==TT_AGENT_CMD_START) { mailbox->state=2u; ++mailbox->heartbeat; *length=0u; return 0u; }
    if (command==TT_AGENT_CMD_STOP) { mailbox->state=0u; *length=0u; return 0u; }
    if (command==TT_AGENT_CMD_CAPABILITIES) {
        if (*length<16u) return 3u;
        data[0]='T';data[1]='C';data[2]='A';data[3]='D';
        put32(data+4,TT_AGENT_ABI_VERSION);put32(data+8,0x0001fc06u);put32(data+12,1u);
        *length=16u;return 0u;
    }
    if (command==23u) return inspect(data,length);
    return 2u;
}
