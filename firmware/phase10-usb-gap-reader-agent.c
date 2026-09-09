#include <stdint.h>
#include "tt-agent-abi.h"

enum { PAGE_BYTES=64, PAGES=14 };

static void copy(uint8_t *dst,const volatile uint8_t *src,uint32_t count){
    for(uint32_t i=0;i<count;++i)dst[i]=src[i];
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_usb_gap_reader_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;++mailbox->heartbeat;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command==TT_AGENT_CMD_CAPABILITIES){
        if(*length<16)return 3;
        data[0]='U';data[1]='G';data[2]='R';data[3]='1';
        data[4]=PAGE_BYTES;data[5]=PAGES;data[6]=2;data[7]=0;
        for(uint32_t i=8;i<16;++i)data[i]=0;
        *length=16;return 0;
    }
    if(command>=0x300u&&command<0x300u+PAGES){
        if(*length<PAGE_BYTES)return 3;
        copy(data,(const volatile uint8_t *)(uintptr_t)(0x2000d480u+(command-0x300u)*PAGE_BYTES),PAGE_BYTES);
        *length=PAGE_BYTES;return 0;
    }
    if(command>=0x320u&&command<0x320u+PAGES){
        if(*length<PAGE_BYTES)return 3;
        copy(data,(const volatile uint8_t *)(uintptr_t)(0x2000d880u+(command-0x320u)*PAGE_BYTES),PAGE_BYTES);
        *length=PAGE_BYTES;return 0;
    }
    return 2;
}
