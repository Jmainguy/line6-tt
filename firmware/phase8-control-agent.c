#include <stdint.h>
#include "tt-agent-abi.h"
#include "phase8-control-core.h"

static void put32(uint8_t *p,uint32_t v) {
    p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);p[2]=(uint8_t)(v>>16);p[3]=(uint8_t)(v>>24);
}
static int32_t stock_write(uint32_t service,uint32_t property,uint32_t value) {
    typedef int32_t (*fn_t)(uint32_t,uint32_t,uint32_t);
    return ((fn_t)(uintptr_t)0x10088029u)(service,property,value);
}
static void stock_delay(uint32_t ticks) {
    typedef void (*fn_t)(uint32_t);
    ((fn_t)(uintptr_t)0x100168adu)(ticks);
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase8_control_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length) {
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;++mailbox->heartbeat;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command==TT_AGENT_CMD_CAPABILITIES){
        if(*length<24)return 3;data[0]='P';data[1]='8';data[2]='C';data[3]='2';
        put32(data+4,TT_AGENT_ABI_VERSION);put32(data+8,0x240);put32(data+12,64);
        put32(data+16,5);put32(data+20,0x1f);*length=24;return 0;
    }
    if(command==19){
        if(*length<12||!data)return 3;
        uint32_t nonce=mailbox->generation^0xa5c31f27u;
        mailbox->heartbeat=nonce;
        data[0]='C';data[1]='H';data[2]='L';data[3]='1';
        put32(data+4,mailbox->generation);put32(data+8,nonce);*length=12;return 0;
    }
    if(command==21){
        if(*length<36||!data)return 3;
        uint32_t nonce=mailbox->generation^0xa5c31f27u;
        if(mailbox->heartbeat!=nonce)return 7;
        mailbox->heartbeat=0;
        static const uint32_t properties[5]={0x240u,0x23fu,0x23eu,0x23du,0x242u};
        struct tt_boolean_group_result r;
        uint32_t status=tt_bounded_boolean_group_disable(
            (volatile uint8_t *)(uintptr_t)0x1000553cu,properties,5,64,
            stock_write,stock_delay,&r);
        data[0]='P';data[1]='8';data[2]='G';data[3]='1';
        put32(data+4,status);put32(data+8,5);put32(data+12,r.original_mask);
        put32(data+16,r.set_verified_mask);put32(data+20,r.restore_verified_mask);
        put32(data+24,(uint32_t)r.first_set_error);
        put32(data+28,(uint32_t)r.first_restore_error);put32(data+32,64);
        *length=36;return 0;
    }
    if(command!=20)return 2;
    if(*length<32||!data)return 3;
    uint32_t nonce=mailbox->generation^0xa5c31f27u;
    if(mailbox->heartbeat!=nonce)return 7;
    mailbox->heartbeat=0; /* consume the one-use arm before any write */
    uint32_t requested=1u-*(const volatile uint8_t *)(uintptr_t)0x1000553cu;
    struct tt_pulse_result r;
    uint32_t status=tt_bounded_boolean_pulse(
        (volatile uint8_t *)(uintptr_t)0x1000553cu,0x240u,requested,64,
        stock_write,stock_delay,&r);
    data[0]='P';data[1]='8';data[2]='R';data[3]='2';
    put32(data+4,status);put32(data+8,r.original);put32(data+12,r.requested);
    put32(data+16,(uint32_t)r.set_status);put32(data+20,r.set_shadow);
    put32(data+24,(uint32_t)r.restore_status);put32(data+28,r.restored_shadow);
    *length=32;return 0; /* preserve the diagnostic record; host checks status */
}
