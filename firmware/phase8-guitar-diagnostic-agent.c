#include <stdint.h>
#include "tt-agent-abi.h"

struct descriptor { uint32_t key; uint8_t tag,pad[3]; uint32_t wire,lo,hi; };
static const uint8_t wires[10]={15,14,13,12,11,16,17,18,20,21};
static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase8_guitar_diagnostic(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command!=0x140)return 2;
    if(!data||*length<64)return 3;
    const volatile uint32_t *service=(const volatile uint32_t *)0x100162c4u;
    uint32_t root=*(const volatile uint32_t *)0x100041b0u,guitar=service[6];
    uint32_t descriptors=service[7],bad=0xffffffffu,bad_key=0,bad_tag=0,bad_wire=0;
    if(descriptors){const struct descriptor *d=(const struct descriptor *)(uintptr_t)descriptors;
        for(uint32_t i=0;i<10;++i){uint32_t wire=wires[i];const struct descriptor *p=&d[wire-1];
            if(p->key!=wire+0x231u||p->tag!=1||p->pad[0]||p->pad[1]||p->pad[2]||p->wire!=wire){
                bad=i;bad_key=p->key;bad_tag=(uint32_t)p->tag|(uint32_t)p->pad[0]<<8|
                    (uint32_t)p->pad[1]<<16|(uint32_t)p->pad[2]<<24;bad_wire=p->wire;break;}}}
    data[0]='P';data[1]='8';data[2]='D';data[3]='1';put32(data+4,root);put32(data+8,service[1]);
    put32(data+12,root?*(const volatile uint32_t *)(uintptr_t)(root+8):0);
    put32(data+16,root?*(const volatile uint32_t *)(uintptr_t)(root+12):0);
    put32(data+20,guitar);put32(data+24,descriptors);put32(data+28,service[8]);
    put32(data+32,service[9]);put32(data+36,service[5]);
    put32(data+40,guitar?*(const volatile uint32_t *)(uintptr_t)(guitar+4):0);
    put32(data+44,guitar?*(const volatile uint32_t *)(uintptr_t)(guitar+8):0);
    put32(data+48,bad);put32(data+52,bad_key);put32(data+56,bad_tag);put32(data+60,bad_wire);
    *length=64;return 0;
}
