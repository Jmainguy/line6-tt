#include <stdint.h>
#include "tt-agent-abi.h"
static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase8_model_diagnostic(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command>=0x160&&command<0x170){
        if(!data||*length<52)return 3;
        uint32_t index=command-0x160;
        const volatile uint32_t *task=(const volatile uint32_t *)0x10007748u+index*11u;
        data[0]='P';data[1]='8';data[2]='T';data[3]='1';put32(data+4,index);
        for(uint32_t i=0;i<11;++i)put32(data+8+i*4,task[i]);
        *length=52;return 0;
    }
    if(command!=0x141)return 2;
    if(!data||*length<64)return 3;
    const volatile uint32_t *services=(const volatile uint32_t *)0x100162c4u;
    const volatile uint32_t *amp_service=services+10u*5u;
    uint32_t root=*(const volatile uint32_t *)0x100041b0u;
    uint32_t guitar=services[6],amp=amp_service[1];
    uint32_t values[15]={root,services[1],guitar,
        amp_service[0],amp,amp_service[2],amp_service[3],amp_service[4],
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+4):0,
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+8):0,
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+12):0,
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+16):0,
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+20):0,
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+24):0,
        amp?*(const volatile uint32_t *)(uintptr_t)(amp+28):0};
    data[0]='P';data[1]='8';data[2]='M';data[3]='1';
    for(uint32_t i=0;i<15;++i)put32(data+4+i*4,values[i]);
    *length=64;return 0;
}
