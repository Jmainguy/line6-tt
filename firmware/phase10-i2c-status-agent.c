#include <stdint.h>
#include "tt-agent-abi.h"

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}

__attribute__((section(".agent.entry"),used))
uint32_t tt_i2c_status_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;++mailbox->heartbeat;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command==TT_AGENT_CMD_HEARTBEAT){if(*length<8)return 3;++mailbox->heartbeat;
        data[0]='H';data[1]='B';data[2]='T';data[3]='2';put32(data+4,mailbox->heartbeat);*length=8;return 0;}
    if(command==TT_AGENT_CMD_CAPABILITIES){if(*length<16)return 3;
        data[0]='I';data[1]='2';data[2]='C';data[3]='S';put32(data+4,TT_AGENT_ABI_VERSION);
        put32(data+8,0x0001fc06u);put32(data+12,1u);*length=16;return 0;}
    if(command==20){
        static const uint8_t offsets[8]={0x00,0x04,0x08,0x0c,0x10,0x14,0x18,0x1c};
        const volatile uint8_t *i2c=(const volatile uint8_t *)(uintptr_t)0x400a1000u;
        if(*length<56)return 3;
        data[0]='I';data[1]='2';data[2]='C';data[3]='0';
        put32(data+4,*(const volatile uint32_t *)(uintptr_t)0x40086c84u);
        put32(data+8,8u);
        for(uint32_t i=0;i<8;++i)
            put32(data+12+4*i,*(const volatile uint32_t *)(i2c+offsets[i]));
        put32(data+44,*(const volatile uint32_t *)(uintptr_t)0x40050080u);
        put32(data+48,*(const volatile uint32_t *)(uintptr_t)0x40051210u);
        put32(data+52,*(const volatile uint32_t *)(uintptr_t)0x40051214u);
        *length=56;return 0;
    }
    return 2;
}
