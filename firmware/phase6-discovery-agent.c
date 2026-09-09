#include <stdint.h>

#include "tt-agent-abi.h"

static void put32(uint8_t *p, uint32_t v) {
    p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); p[2]=(uint8_t)(v>>16); p[3]=(uint8_t)(v>>24);
}

static uint32_t reply_caps(uint8_t *data, uint32_t *length) {
    if (*length < 16) return 3;
    data[0]='D'; data[1]='S'; data[2]='C'; data[3]='1';
    put32(data+4,TT_AGENT_ABI_VERSION); put32(data+8,0x0001fc06u); put32(data+12,1);
    *length=16; return 0;
}

static uint32_t reply_effects(uint8_t *data, uint32_t *length) {
    if (*length < 16) return 3;
    const volatile uint8_t *fx=(const volatile uint8_t *)(uintptr_t)0x1000553cu;
    const volatile uint32_t *wah=(const volatile uint32_t *)(uintptr_t)0x10007480u;
    data[0]='F';data[1]='X';data[2]='R';data[3]='2';
    for(uint32_t i=0;i!=5;++i)data[4+i]=fx[i];
    data[9]=data[10]=data[11]=0; put32(data+12,*wah); *length=16; return 0;
}

static uint32_t reply_i2s(uint8_t *data, uint32_t *length) {
    static const uint8_t offsets[12]={0,4,0x10,0x14,0x18,0x1c,0x20,0x24,0x28,0x2c,0x30,0x34};
    if (*length < 56) return 3;
    const volatile uint8_t *base=(const volatile uint8_t *)(uintptr_t)0x400a2000u;
    data[0]='I';data[1]='2';data[2]='S';data[3]='3';put32(data+4,12);
    for(uint32_t i=0;i!=12;++i)put32(data+8+i*4,*(const volatile uint32_t *)(base+offsets[i]));
    *length=56; return 0;
}

static uint32_t reply_ring(uint8_t *data,uint32_t *length,uint32_t capture) {
    if(*length<48)return 3;
    const volatile uint32_t *source=(const volatile uint32_t *)(uintptr_t)
        (capture?0x20000f38u:0x20000810u);
    data[0]='R';data[1]='N';data[2]='G';data[3]='2';put32(data+4,capture);
    for(uint32_t i=0;i!=10;++i)put32(data+8+i*4,source[i]);
    *length=48;return 0;
}

static uint32_t reply_controls(uint8_t *data,uint32_t *length) {
    /* Static catalog identity plus live Root pointer. Values are not claimed. */
    static const uint8_t controls[20]={
        0x99,0x03,2,1, 0x9a,0x03,5,1, 0x9b,0x03,6,1,
        0x61,0x02,7,1, 0x5f,0x02,3,2};
    if(*length<32)return 3;
    data[0]='C';data[1]='T';data[2]='L';data[3]='1';put32(data+4,5);
    for(uint32_t i=0;i!=20;++i)data[8+i]=controls[i];
    put32(data+28,*(const volatile uint32_t *)(uintptr_t)0x10003f60u);
    *length=32;return 0;
}

static uint32_t reply_tx(uint8_t *data,uint32_t *length) {
    if(*length<36)return 3;
    const volatile uint8_t *source=(const volatile uint8_t *)(uintptr_t)0x10003fccu;
    data[0]='D';data[1]='T';data[2]='X';data[3]='2';
    for(uint32_t i=0;i!=32;++i)data[4+i]=source[i];
    *length=36;return 0;
}

static uint32_t reply_preset(uint8_t *data,uint32_t *length) {
    if(*length<16)return 3;
    data[0]='P';data[1]='S';data[2]='T';data[3]='1';
    put32(data+4,*(const volatile uint32_t *)(uintptr_t)0x100054d4u);
    put32(data+8,*(const volatile uint32_t *)(uintptr_t)0x100162bcu);
    put32(data+12,*(const volatile uint32_t *)(uintptr_t)0x100162b8u);
    *length=16;return 0;
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_discovery_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length) {
    if(mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;++mailbox->heartbeat;*length=0;return 0;}
    if(command==TT_AGENT_CMD_CAPABILITIES)return reply_caps(data,length);
    if(command==TT_AGENT_CMD_HEARTBEAT){if(*length<8)return 3;++mailbox->heartbeat;
        data[0]='H';data[1]='B';data[2]='T';data[3]='2';put32(data+4,mailbox->heartbeat);*length=8;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command==10)return reply_effects(data,length);
    if(command==11)return reply_i2s(data,length);
    if(command==12||command==13)return reply_ring(data,length,command-12);
    if(command==14)return reply_controls(data,length);
    if(command==15)return reply_tx(data,length);
    if(command==16)return reply_preset(data,length);
    return 2;
}
