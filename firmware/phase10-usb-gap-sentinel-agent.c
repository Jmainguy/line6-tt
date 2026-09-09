#include <stdint.h>
#include "tt-agent-abi.h"

enum { POOL_BYTES=416, PAGE_BYTES=64, PAGES=7, DWELL_ROUNDS=4096 };
static uint8_t capture_backup[POOL_BYTES];
static uint8_t playback_backup[POOL_BYTES];

static void copy_from_volatile(uint8_t *dst,const volatile uint8_t *src,uint32_t count){
    for(uint32_t i=0;i<count;++i)dst[i]=src[i];
}
static void copy_to_volatile(volatile uint8_t *dst,const uint8_t *src,uint32_t count){
    for(uint32_t i=0;i<count;++i)dst[i]=src[i];
}
static uint8_t sentinel(uint32_t address){
    uint32_t x=address^0x96a55ac3u;
    x^=x>>16;x*=0x45d9f3bu;x^=x>>16;
    return (uint8_t)x;
}
static uint32_t mismatch(const volatile uint8_t *p,uint32_t base){
    uint32_t n=0;
    for(uint32_t i=0;i<POOL_BYTES;++i)if(p[i]!=sentinel(base+i))++n;
    return n;
}
static uint32_t restored(const volatile uint8_t *p,const uint8_t *backup){
    uint32_t n=0;
    for(uint32_t i=0;i<POOL_BYTES;++i)if(p[i]!=backup[i])++n;
    return n;
}
static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}

__attribute__((section(".agent.entry"),used))
uint32_t tt_usb_gap_sentinel_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    volatile uint8_t *capture=(volatile uint8_t *)(uintptr_t)0x2000d480u;
    volatile uint8_t *playback=(volatile uint8_t *)(uintptr_t)0x2000d880u;
    if(mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;++mailbox->heartbeat;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command==TT_AGENT_CMD_CAPABILITIES){
        if(*length<24)return 3;
        data[0]='U';data[1]='G';data[2]='S';data[3]='1';
        put32(data+4,POOL_BYTES);put32(data+8,DWELL_ROUNDS);
        put32(data+12,0x2000d480u);put32(data+16,0x2000d880u);
        put32(data+20,0);*length=24;return 0;
    }
    if(command>=0x340u&&command<0x340u+PAGES){
        uint32_t offset=(command-0x340u)*PAGE_BYTES;
        uint32_t count=POOL_BYTES-offset;if(count>PAGE_BYTES)count=PAGE_BYTES;
        if(*length<count)return 3;copy_from_volatile(data,capture+offset,count);*length=count;return 0;
    }
    if(command>=0x350u&&command<0x350u+PAGES){
        uint32_t offset=(command-0x350u)*PAGE_BYTES;
        uint32_t count=POOL_BYTES-offset;if(count>PAGE_BYTES)count=PAGE_BYTES;
        if(*length<count)return 3;copy_from_volatile(data,playback+offset,count);*length=count;return 0;
    }
    if(command==0x360u){
        uint32_t capture_mismatch=0,playback_mismatch=0;
        copy_from_volatile(capture_backup,capture,POOL_BYTES);
        copy_from_volatile(playback_backup,playback,POOL_BYTES);
        for(uint32_t i=0;i<POOL_BYTES;++i){capture[i]=sentinel(0x2000d480u+i);playback[i]=sentinel(0x2000d880u+i);}
        __asm__ volatile("dsb" ::: "memory");
        for(uint32_t round=0;round<DWELL_ROUNDS;++round){
            uint32_t offset=(round*64u)%POOL_BYTES;
            if(capture[offset]!=sentinel(0x2000d480u+offset))++capture_mismatch;
            if(playback[offset]!=sentinel(0x2000d880u+offset))++playback_mismatch;
        }
        capture_mismatch+=mismatch(capture,0x2000d480u);
        playback_mismatch+=mismatch(playback,0x2000d880u);
        copy_to_volatile(capture,capture_backup,POOL_BYTES);
        copy_to_volatile(playback,playback_backup,POOL_BYTES);
        __asm__ volatile("dsb" ::: "memory");
        uint32_t capture_restore=restored(capture,capture_backup);
        uint32_t playback_restore=restored(playback,playback_backup);
        if(*length<32)return 3;
        data[0]='U';data[1]='G';data[2]='P';data[3]='1';
        put32(data+4,POOL_BYTES);put32(data+8,DWELL_ROUNDS);
        put32(data+12,capture_mismatch);put32(data+16,playback_mismatch);
        put32(data+20,capture_restore);put32(data+24,playback_restore);
        put32(data+28,(capture_restore|playback_restore)?1u:0u);
        *length=32;return (capture_restore|playback_restore)?4u:0u;
    }
    return 2;
}
