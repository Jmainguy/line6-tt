#include <stdint.h>
#include "tt-agent-abi.h"

enum { I2C_BASE=0x400a1000u, SFSI2C0=0x40086c84u, WAIT_LIMIT=1000000u };
enum { PROBE_OK_NACK=0, PROBE_ACK=1, PROBE_PRECONDITION=2, PROBE_START_TIMEOUT=3,
       PROBE_START_STATUS=4, PROBE_ADDRESS_TIMEOUT=5, PROBE_ADDRESS_STATUS=6,
       PROBE_RESTORE=7 };

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static uint32_t enter_critical(void){uint32_t v;__asm__ volatile("mrs %0, primask\ncpsid i":"=r"(v)::"memory");return v;}
static void leave_critical(uint32_t v){if(!(v&1u))__asm__ volatile("cpsie i":::"memory");}
static void barrier(void){__asm__ volatile("dsb\nisb":::"memory");}

static uint32_t probe(uint8_t *data,uint32_t *length){
    volatile uint32_t *const i2c=(volatile uint32_t *)(uintptr_t)I2C_BASE;
    volatile uint32_t *const sfs=(volatile uint32_t *)(uintptr_t)SFSI2C0;
    uint32_t saved_primask,old_sfs,old_con,old_dat,old_sclh,old_scll,start_status=0,address_status=0;
    uint32_t start_wait=0,address_wait=0,stop_wait=0,result=PROBE_PRECONDITION;
    if(*length<52)return 3;
    saved_primask=enter_critical();
    old_sfs=*sfs;old_con=i2c[0];old_dat=i2c[2];old_sclh=i2c[4];old_scll=i2c[5];
    /* Pinned normal-boot baseline only. Refuse unknown ownership/state. */
    if(old_sfs!=0u||old_con!=0u||i2c[1]!=0xf8u||old_sclh!=4u||old_scll!=4u)
        goto out;
    *sfs=0x00000808u;              /* Standard/Fast, SCL/SDA receivers on. */
    i2c[6]=0x6cu;                  /* Clear AA, SI, STA, I2EN. */
    i2c[4]=900u;i2c[5]=900u;      /* 180 MHz / (900+900) = 100 kHz. */
    i2c[0]=0x40u;i2c[0]=0x20u;    /* Enable, then START. */
    barrier();
    while(!(i2c[0]&0x08u)&&start_wait++<WAIT_LIMIT){}
    if(!(i2c[0]&0x08u)){result=PROBE_START_TIMEOUT;goto restore;}
    start_status=i2c[1];
    if(start_status!=0x08u&&start_status!=0x10u){result=PROBE_START_STATUS;goto restore;}
    i2c[2]=0x82u;                  /* 7-bit 0x41, write; no payload follows. */
    i2c[6]=0x28u;                  /* Clear START and SI. */
    barrier();
    while(!(i2c[0]&0x08u)&&address_wait++<WAIT_LIMIT){}
    if(!(i2c[0]&0x08u)){result=PROBE_ADDRESS_TIMEOUT;goto restore;}
    address_status=i2c[1];
    if(address_status==0x20u)result=PROBE_OK_NACK;
    else if(address_status==0x18u)result=PROBE_ACK;
    else result=PROBE_ADDRESS_STATUS;
restore:
    i2c[0]=0x10u;                 /* STOP while SI is still asserted. */
    i2c[6]=0x08u;                 /* Release SI so STOP can finish. */
    while((i2c[0]&0x10u)&&stop_wait++<WAIT_LIMIT){}
    i2c[6]=0x64u;                 /* Clear AA, STA and I2EN. */
    barrier();
    i2c[2]=old_dat;i2c[4]=old_sclh;i2c[5]=old_scll;*sfs=old_sfs;barrier();
    if(*sfs!=old_sfs||i2c[0]!=old_con||i2c[2]!=old_dat||i2c[4]!=old_sclh||i2c[5]!=old_scll)
        result=PROBE_RESTORE;
out:
    leave_critical(saved_primask);
    data[0]='I';data[1]='2';data[2]='C';data[3]='P';
    put32(data+4,result);put32(data+8,start_status);put32(data+12,address_status);
    put32(data+16,start_wait);put32(data+20,address_wait);
    put32(data+24,old_sfs);put32(data+28,old_con);put32(data+32,old_sclh);put32(data+36,old_scll);
    put32(data+40,*sfs);put32(data+44,i2c[0]);put32(data+48,stop_wait);*length=52;return 0;
}

static uint32_t repair_first_probe_dat(uint8_t *data,uint32_t *length){
    volatile uint32_t *const i2c=(volatile uint32_t *)(uintptr_t)I2C_BASE;
    volatile uint32_t *const sfs=(volatile uint32_t *)(uintptr_t)SFSI2C0;
    uint32_t saved=enter_critical(),result=PROBE_PRECONDITION,before=i2c[2];
    if(*length<16){leave_critical(saved);return 3;}
    /* One exact repair for v1's discovered shifted DAT residue. */
    if(*sfs==0u&&i2c[0]==0u&&i2c[1]==0xf8u&&before==4u){
        i2c[2]=0u;barrier();result=i2c[2]==0u?0u:PROBE_RESTORE;
    }
    leave_critical(saved);
    data[0]='I';data[1]='2';data[2]='C';data[3]='R';put32(data+4,result);
    put32(data+8,before);put32(data+12,i2c[2]);*length=16;return 0;
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_i2c_probe_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){mailbox->state=2;++mailbox->heartbeat;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){mailbox->state=0;*length=0;return 0;}
    if(command==TT_AGENT_CMD_CAPABILITIES){if(*length<16)return 3;
        data[0]='I';data[1]='2';data[2]='C';data[3]='P';put32(data+4,TT_AGENT_ABI_VERSION);
        put32(data+8,0x0001fc06u);put32(data+12,1u);*length=16;return 0;}
    if(command==21)return probe(data,length);
    if(command==22)return repair_first_probe_dat(data,length);
    return 2;
}
