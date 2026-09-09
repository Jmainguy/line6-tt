#include <stdint.h>
#include "tt-agent-abi.h"
#include "phase10-control-core.h"

enum { P10_READY=1,P10_QUEUED=2,P10_BUSY=3,P10_COMPLETE=4,P10_FAILED=5,P10_RETIRED=6 };
/* The loader owns 0x20002400..0x20004000 while an agent is active.  Keep the
 * upper 2 KiB exclusively for the worker stack; the linker independently
 * prevents the image/runtime below it from crossing P10_STACK_BASE. */
enum { P10_STACK_BASE=0x20003800u,P10_STACK_BYTES=0x800u };
enum { OP_NONE=0,OP_CLEAN_ENABLE=0x181,OP_CLEAN_RESTORE=0x182,OP_BT_PAGE=0x183,
       OP_SET_BASE=0x190,OP_MASTER_BASE=0x1a0,OP_RESTORE_ALL=0x1c0,OP_PRESET_BASE=0x1e0,
       OP_TONE_BASE=0x200,OP_TONE_STRIDE=101,OP_TONE_COUNT=23 };
static const uint32_t root_properties[5]={0x399u,0x39au,0x39bu,0x261u,0x25fu};
static const uint8_t descriptor_indices[4]={1,4,5,6};
static const uint32_t master_words[25]={0x00000000u,0x3db851ecu,0x3dd70a3du,0x3deb851fu,0x3e23d70au,
    0x3e4ccccdu,0x3e75c28fu,0x3e8f5c29u,0x3ea3d70au,0x3eb851ecu,0x3ecccccdu,0x3ee147aeu,
    0x3ef5c28fu,0x3f051eb8u,0x3f1020c5u,0x3f1b645au,0x3f26a7f0u,0x3f31eb85u,0x3f3ced91u,
    0x3f483127u,0x3f533333u,0x3f5e76c9u,0x3f69ba5eu,0x3f74bc6au,0x3f800000u};
static const uint32_t master_normalized[25]={0x00000000u,0x3d2aaaabu,0x3daaaaabu,0x3e000000u,0x3e2aaaabu,
    0x3e555555u,0x3e800000u,0x3e955555u,0x3eaaaaabu,0x3ec00000u,0x3ed55555u,0x3eeaaaabu,
    0x3f000000u,0x3f0aaaabu,0x3f155555u,0x3f200000u,0x3f2aaaabu,0x3f355555u,0x3f400000u,
    0x3f4aaaabu,0x3f555555u,0x3f600000u,0x3f6aaaabu,0x3f755555u,0x3f800000u};
static const uint32_t effect_properties[10]={0x240u,0x23fu,0x23eu,0x23du,0x23cu,
    0x241u,0x242u,0x243u,0x245u,0x246u};
/* Closed host selectors in saved-state descriptor order, with the two
 * deliberately excluded states removed.  These are catalog keys, not raw
 * host-provided IDs. */
static const uint16_t tone_properties[OP_TONE_COUNT]={
    0x214u,0x216u,0x210u,0x212u,0x237u,0x238u,0x239u,0x23au,0x23bu,
    0x23cu,0x241u,0x242u,0x243u,0x240u,0x23fu,0x23eu,0x23du,0x21cu,
    0x245u,0x246u,0x248u,0x249u,0x24au};
static const uint8_t tone_tags[OP_TONE_COUNT]={
    3,3,3,3,1,1,1,1,1,1,1,1,1,1,1,1,1,3,1,1,2,2,2};

struct p10_runtime {
    uint32_t generation,nonce,phase,task_id,root,amp;
    uint32_t pending,command_epoch,completed_epoch,shutdown;
    uint32_t last_operation,last_result,first_error;
    struct tt_scalar_journal journals[5];
    struct tt_scalar_journal master_journal;
    struct tt_scalar_journal preset_journal;
    struct tt_scalar_journal tone_journals[OP_TONE_COUNT];
    uint32_t clean_valid,original_model,original_ordinal,effect_valid_mask;
    uint8_t effect_original[10];
};
__attribute__((section(".agent.runtime"))) static volatile struct p10_runtime runtime={0};

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void barrier(void){__asm__ volatile("dsb\nisb":::"memory");}
static void clear_runtime(void){volatile uint32_t *p=(volatile uint32_t *)&runtime;
    for(uint32_t i=0;i<sizeof(runtime)/4;++i)p[i]=0;}
static uint32_t enter(void){uint32_t v;__asm__ volatile("mrs %0, primask\ncpsid i":"=r"(v)::"memory");return v;}
static void leave(uint32_t v){if(!(v&1u))__asm__ volatile("cpsie i":::"memory");}
static void delay(uint32_t ticks){typedef void (*fn)(uint32_t);((fn)(uintptr_t)0x100168adu)(ticks);}

static int topology(uint32_t *root_out,uint32_t *amp_out){
    const volatile uint32_t *services=(const volatile uint32_t *)0x100162c4u;
    const volatile uint32_t *d=(const volatile uint32_t *)0x10006940u;
    uint32_t root=*(const volatile uint32_t *)0x100041b0u;
    if(!root||root!=services[1]||services[2]!=(uint32_t)(uintptr_t)d||
       services[4]!=8u||*(const volatile uint32_t *)(uintptr_t)(root+4)==0||
       *(const volatile uint32_t *)(uintptr_t)(root+8)!=0||
       *(const volatile uint32_t *)(uintptr_t)(root+12)!=0xffffffffu)return 0;
    static const uint32_t keys[8]={0x25du,0x399u,0x25fu,0x260u,0x39au,0x39bu,0x261u,0x262u};
    static const uint32_t wires[8]={1,2,3,4,5,6,7,8};
    static const uint32_t tags[8]={3,1,2,3,1,1,1,3};
    for(uint32_t i=0;i<8;++i){const volatile uint32_t *e=d+i*5;
        if(e[0]!=keys[i]||e[1]!=tags[i]||e[2]!=wires[i])return 0;}
    const volatile uint32_t *guitar_service=services+5,*amp_service=services+50;
    uint32_t guitar=guitar_service[1],amp=amp_service[1];
    if(guitar_service[0]!=0x254u||guitar!=0x10004388u||guitar_service[2]!=0x10006eb0u||
       guitar_service[3]!=25u||guitar_service[4]!=25u||amp_service[0]!=0x217u||
       amp!=0x100044a8u||amp_service[2]!=0x10006c18u||amp_service[3]!=5u||amp_service[4]!=5u||
       *(const volatile uint32_t *)(uintptr_t)(amp+8)!=guitar||
       *(const volatile uint32_t *)(uintptr_t)(amp+12)!=7u)return 0;
    *root_out=root;*amp_out=amp;return 1;
}
static int stack_unowned(void){
    const volatile uint32_t *tasks=(const volatile uint32_t *)0x10007748u;
    for(uint32_t i=0;i<16;++i){const volatile uint32_t *t=tasks+i*11;
        if((t[4]&1u)&&!(t[4]&4u)&&t[0]<P10_STACK_BASE+P10_STACK_BYTES&&t[1]>P10_STACK_BASE)return 0;}
    return 1;
}
static int tone_journals_live(void){for(uint32_t i=0;i<OP_TONE_COUNT;++i)if(runtime.tone_journals[i].valid)return 1;return 0;}
static int journals_live(void){if(runtime.clean_valid||runtime.effect_valid_mask||runtime.master_journal.valid||runtime.preset_journal.valid)return 1;
    for(uint32_t i=0;i<5;++i)if(runtime.journals[i].valid)return 1;
    return tone_journals_live();}

static int32_t read_control(uint32_t selector,uint32_t *value){
    if(selector>=5||!value)return -1;
    uint32_t record[2]={0,0};typedef int32_t (*fn)(uint32_t,uint32_t,void *);
    int32_t status=((fn)(uintptr_t)0x10087fc1u)(0,root_properties[selector],record);
    uint32_t tag=selector==4?2u:1u;
    if(status>=0){if(record[0]!=tag||record[1]>1u)return -18;*value=record[1];}
    return status;
}
static int32_t write_control(uint32_t selector,uint32_t value){
    if(selector>=5||value>1u)return -1;
    if(selector==4){typedef int32_t (*fn)(uint32_t);return ((fn)(uintptr_t)0x1008807fu)(value);}
    float normalized=value?1.0f:0.0f;typedef int32_t (*fn)(uint32_t,const void *,float *);
    return ((fn)(uintptr_t)0x100879e9u)(runtime.root,
        (const void *)(uintptr_t)(0x10006940u+20u*descriptor_indices[selector]),&normalized);
}
static int32_t read_master(uint32_t selector,uint32_t *value){
    if(selector||!value)return -1;uint32_t record[2]={0,0};typedef int32_t (*fn)(uint32_t,uint32_t,void *);
    int32_t status=((fn)(uintptr_t)0x10087fc1u)(0,0x260u,record);if(status<0)return status;
    if(record[0]!=3u)return -18;for(uint32_t i=0;i<25;++i)if(record[1]==master_words[i]){*value=i;return status;}
    return -18;
}
static int32_t write_master(uint32_t selector,uint32_t value){
    if(selector||value>=25u)return -1;uint32_t record[2]={3u,master_normalized[value]};
    typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t,void *);
    return ((fn)(uintptr_t)0x10085fb1u)(0,0x260u,1,record);
}
static int32_t read_preset(uint32_t selector,uint32_t *value){
    if(selector||!value)return -1;uint32_t current=*(const volatile uint32_t *)(uintptr_t)0x100054d4u;
    if(current>3u)return -18;*value=current;return 0;
}
static int32_t write_preset(uint32_t selector,uint32_t value){
    if(selector||value>3u)return -1;typedef int32_t (*fn)(uint32_t);
    return ((fn)(uintptr_t)0x100864a5u)(value);
}
static uint32_t normalized_percent_bits(uint32_t percent){
    if(percent==0)return 0;if(percent>=100)return 0x3f800000u;
    uint32_t shift=0,scaled=percent;while(scaled<100u){scaled<<=1;shift++;}
    uint32_t numerator=(scaled-100u)<<23;
    uint32_t mantissa=numerator/100u,remainder=numerator%100u;
    if(remainder>50u||(remainder==50u&&(mantissa&1u)))mantissa++;
    return ((127u-shift)<<23)|(mantissa&0x7fffffu);
}
static int tone_bits_valid(uint32_t selector,uint32_t bits){
    if(selector>=OP_TONE_COUNT)return 0;
    if(tone_tags[selector]==3u)return (bits&0x80000000u)==0&&bits<=0x3f800000u;
    return bits<=1u;
}
static int32_t read_tone(uint32_t selector,uint32_t *value){
    if(selector>=OP_TONE_COUNT||!value)return -1;uint32_t record[2]={0,0};
    typedef int32_t (*fn)(uint32_t,uint32_t,void *);
    int32_t status=((fn)(uintptr_t)0x10087fc1u)(1,tone_properties[selector],record);
    if(status>=0){if(record[0]!=tone_tags[selector]||!tone_bits_valid(selector,record[1]))return -18;*value=record[1];}
    return status;
}
static int32_t write_tone(uint32_t selector,uint32_t bits){
    if(!tone_bits_valid(selector,bits))return -1;uint32_t record[2]={tone_tags[selector],bits};
    typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t,void *);
    return ((fn)(uintptr_t)0x10085fb1u)(1,tone_properties[selector],1,record);
}
static int32_t get_effect(uint32_t property,uint8_t *value){
    uint32_t record[2]={0,0};typedef int32_t (*fn)(uint32_t,uint32_t,void *);
    int32_t status=((fn)(uintptr_t)0x10087fc1u)(1,property,record);
    if(status>=0){if(record[0]!=1u||record[1]>1u)return -18;*value=(uint8_t)record[1];}return status;
}
static int32_t set_effect(uint32_t property,uint32_t value){typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t);
    return ((fn)(uintptr_t)0x10088029u)(1,property,value);}
static int32_t write_effect_verified(uint32_t property,uint8_t target){int32_t status=set_effect(property,target);
    if(status<0)return status;delay(64);for(uint32_t i=0;i<16;++i){uint8_t value=0xff;
        status=get_effect(property,&value);if(status<0)return status;if(value==target)return 0;delay(16);}return -17;}
static int32_t catalog_record(uint32_t global,uint32_t record[14]){typedef int32_t (*fn)(uint32_t,void *);
    return ((fn)(uintptr_t)0x10081951u)(global,record);}
static int32_t resolve_model(uint32_t symbol,uint32_t *ordinal,uint32_t *global){typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t *,uint32_t *);
    return ((fn)(uintptr_t)0x10082dc3u)(runtime.amp,symbol,ordinal,global);}
static int32_t select_model(uint32_t ordinal){typedef int32_t (*fn)(uint32_t,uint32_t);
    return ((fn)(uintptr_t)0x10083059u)(runtime.amp,ordinal);}
static uint32_t restore_clean(void){int32_t first=0;
    for(uint32_t i=10;i>0;--i){uint32_t j=i-1;if(!(runtime.effect_valid_mask&(1u<<j)))continue;
        int32_t status=write_effect_verified(effect_properties[j],runtime.effect_original[j]);
        if(status>=0)runtime.effect_valid_mask&=~(1u<<j);else if(!first)first=status;}
    if(runtime.clean_valid&&*(const volatile uint32_t *)(uintptr_t)(runtime.amp+16)!=runtime.original_model){
        int32_t status=select_model(runtime.original_ordinal);if(status<0&&!first)first=status;}
    if(runtime.clean_valid&&*(const volatile uint32_t *)(uintptr_t)(runtime.amp+16)==runtime.original_model)
        runtime.clean_valid=0;
    return (first||runtime.clean_valid||runtime.effect_valid_mask)?TT_CONTROL_COMPENSATION_FAILED:TT_CONTROL_OK;
}
static uint32_t enable_clean(void){
    if(runtime.clean_valid||runtime.effect_valid_mask||tone_journals_live())return TT_CONTROL_INVALID;
    uint32_t record[14],global=0,original_ordinal=0,bypass_ordinal=0,current=*(const volatile uint32_t *)(uintptr_t)(runtime.amp+16);
    int32_t status=catalog_record(current,record);
    if(status<0||(status=resolve_model(record[2],&original_ordinal,&global))<0||global!=current||
       (status=resolve_model(0x60u,&bypass_ordinal,&global))<0||bypass_ordinal!=64u||global!=66u)return TT_CONTROL_READ_FAILED;
    runtime.original_model=current;runtime.original_ordinal=original_ordinal;
    for(uint32_t i=0;i<10;++i){uint8_t value=0xff;status=get_effect(effect_properties[i],&value);
        if(status<0){restore_clean();return TT_CONTROL_READ_FAILED;}runtime.effect_original[i]=value;runtime.effect_valid_mask|=1u<<i;}
    runtime.clean_valid=1;barrier();status=select_model(bypass_ordinal);
    if(status<0||*(const volatile uint32_t *)(uintptr_t)(runtime.amp+16)!=66u){
        return restore_clean()==TT_CONTROL_OK?TT_CONTROL_WRITE_FAILED:TT_CONTROL_COMPENSATION_FAILED;}
    for(uint32_t i=0;i<10;++i){status=write_effect_verified(effect_properties[i],0);
        if(status<0)return restore_clean()==TT_CONTROL_OK?TT_CONTROL_WRITE_FAILED:TT_CONTROL_COMPENSATION_FAILED;}
    return TT_CONTROL_OK;
}

static uint32_t execute(uint32_t operation){
    if(operation==OP_CLEAN_ENABLE)return enable_clean();
    if(operation==OP_CLEAN_RESTORE)return restore_clean();
    if(operation==OP_BT_PAGE){
        /* This is the exact stock front-panel state-handler path. State 1
         * acquires the firmware's Bluetooth lock, sends the fixed bounded
         * "SET BT PAGEMODE 4 8000 1" command, then releases the lock. */
        uint32_t state=1;typedef void (*fn)(uint32_t *);
        ((fn)(uintptr_t)0x1008733du)(&state);return TT_CONTROL_OK;
    }
    if(operation>=OP_SET_BASE&&operation<OP_SET_BASE+10u){
        uint32_t encoded=operation-OP_SET_BASE,selector=encoded>>1,target=encoded&1u;
        return tt_scalar_set_journaled((struct tt_scalar_journal *)&runtime.journals[selector],
            selector,target,1,64,read_control,write_control,delay);
    }
    if(operation>=OP_MASTER_BASE&&operation<OP_MASTER_BASE+25u)
        return tt_scalar_set_journaled((struct tt_scalar_journal *)&runtime.master_journal,
            0,operation-OP_MASTER_BASE,24,64,read_master,write_master,delay);
    if(operation>=OP_PRESET_BASE&&operation<OP_PRESET_BASE+4u)
        return tt_scalar_set_journaled((struct tt_scalar_journal *)&runtime.preset_journal,
            0,operation-OP_PRESET_BASE,3,64,read_preset,write_preset,delay);
    if(operation>=OP_TONE_BASE&&operation<OP_TONE_BASE+OP_TONE_COUNT*OP_TONE_STRIDE){
        if(runtime.clean_valid||runtime.effect_valid_mask)return TT_CONTROL_INVALID;
        uint32_t encoded=operation-OP_TONE_BASE,selector=encoded/OP_TONE_STRIDE,percent=encoded%OP_TONE_STRIDE;
        uint32_t target=tone_tags[selector]==3u?normalized_percent_bits(percent):(percent==100u?1u:0u);
        if(tone_tags[selector]!=3u&&percent!=0u&&percent!=100u)return TT_CONTROL_INVALID;
        return tt_scalar_set_journaled((struct tt_scalar_journal *)&runtime.tone_journals[selector],
            selector,target,0xffffffffu,64,read_tone,write_tone,delay);
    }
    if(operation==OP_RESTORE_ALL){
        for(uint32_t i=OP_TONE_COUNT;i>0;--i){uint32_t selector=i-1;
            uint32_t status=tt_scalar_restore((struct tt_scalar_journal *)&runtime.tone_journals[selector],
                selector,0xffffffffu,64,read_tone,write_tone,delay);if(status)return status;}
        uint32_t preset=tt_scalar_restore((struct tt_scalar_journal *)&runtime.preset_journal,
            0,3,64,read_preset,write_preset,delay);if(preset)return preset;
        uint32_t master=tt_scalar_restore((struct tt_scalar_journal *)&runtime.master_journal,
            0,24,64,read_master,write_master,delay);if(master)return master;
        for(uint32_t i=5;i>0;--i){uint32_t selector=i-1;
            uint32_t status=tt_scalar_restore((struct tt_scalar_journal *)&runtime.journals[selector],
                selector,1,64,read_control,write_control,delay);
            if(status)return status;}
        return 0;
    }
    return TT_CONTROL_INVALID;
}
static void worker(void *context){volatile struct p10_runtime *r=(volatile struct p10_runtime *)context;
    uint32_t seen=0;for(;;){
        if(r->shutdown&&!journals_live()&&r->command_epoch==r->completed_epoch){r->phase=P10_RETIRED;barrier();return;}
        if(r->command_epoch==seen){delay(1);continue;}
        seen=r->command_epoch;r->phase=P10_BUSY;barrier();r->last_operation=r->pending;
        r->last_result=execute(r->pending);if(r->last_result&&!r->first_error)r->first_error=r->last_result;
        r->completed_epoch=seen;r->phase=r->last_result?P10_FAILED:P10_COMPLETE;barrier();
    }}
static uint32_t start_task(void){
    if(runtime.task_id)return 0;uint32_t saved=enter();int valid=stack_unowned();leave(saved);if(!valid)return 12;
    typedef int32_t (*create_fn)(void (*)(void *),uint32_t,uint8_t *,uint32_t,void *);
    int32_t task=((create_fn)(uintptr_t)0x10009329u)(worker,0x4au,(uint8_t *)(uintptr_t)P10_STACK_BASE,
        P10_STACK_BYTES,(void *)&runtime);if(task<0)return 16;runtime.task_id=(uint32_t)task;barrier();
    typedef int32_t (*start_fn)(uint32_t);return ((start_fn)(uintptr_t)0x1001684du)((uint32_t)task)<0?17u:0u;
}
static uint32_t queue(uint32_t operation){
    if(runtime.shutdown||runtime.command_epoch!=runtime.completed_epoch||runtime.phase==P10_QUEUED||runtime.phase==P10_BUSY)return 7;
    if(!runtime.task_id)return 12;
    runtime.pending=operation;runtime.phase=P10_QUEUED;runtime.command_epoch++;barrier();
    return 0;
}
static int task_retired(void){if(!runtime.task_id||runtime.task_id>=16)return 0;
    const volatile uint32_t *t=(const volatile uint32_t *)0x10007748u+runtime.task_id*11u;return (t[4]&5u)==5u;}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase10_interface(volatile struct tt_agent_mailbox *mailbox,uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){uint32_t root=0,amp=0;if(!topology(&root,&amp))return 12;if(!stack_unowned())return 13;
        clear_runtime();runtime.generation=mailbox->generation;runtime.phase=P10_READY;runtime.root=root;runtime.amp=amp;mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){
        if(journals_live()||runtime.command_epoch!=runtime.completed_epoch||
           (runtime.task_id&&!task_retired()))return 7;
        mailbox->state=0;*length=0;return 0;
    }
    if(command==0x17f){if(!data||*length<12||runtime.shutdown||runtime.command_epoch!=runtime.completed_epoch)return 3;
        uint32_t status=start_task();data[0]='P';data[1]='1';data[2]='0';data[3]='W';
        put32(data+4,status);put32(data+8,runtime.task_id);*length=12;return 0;}
    if(command==0x180){if(!data||*length<12||runtime.shutdown||runtime.command_epoch!=runtime.completed_epoch)return 3;
        runtime.nonce=mailbox->generation^0x10face01u;data[0]='P';data[1]='1';data[2]='0';data[3]='A';
        put32(data+4,mailbox->generation);put32(data+8,runtime.nonce);*length=12;return 0;}
    if(command==OP_CLEAN_ENABLE||command==OP_CLEAN_RESTORE||command==OP_BT_PAGE||
       (command>=OP_SET_BASE&&command<OP_SET_BASE+10u)||
       (command>=OP_MASTER_BASE&&command<OP_MASTER_BASE+25u)||
       (command>=OP_PRESET_BASE&&command<OP_PRESET_BASE+4u)||
       (command>=OP_TONE_BASE&&command<OP_TONE_BASE+OP_TONE_COUNT*OP_TONE_STRIDE)||command==OP_RESTORE_ALL){
        if(runtime.nonce!=(mailbox->generation^0x10face01u)||!data||*length<8)return 3;runtime.nonce=0;
        uint32_t status=queue(command);data[0]='P';data[1]='1';data[2]='0';data[3]='Q';put32(data+4,status);*length=8;return 0;}
    if(command==0x1d0){if(!data||*length<64)return 3;data[0]='P';data[1]='1';data[2]='0';data[3]='S';
        uint32_t valid=0,applied=0;for(uint32_t i=0;i<5;++i){if(runtime.journals[i].valid)valid|=1u<<i;
            if(runtime.journals[i].applied)applied|=1u<<i;}
        if(runtime.master_journal.valid)valid|=1u<<5;if(runtime.preset_journal.valid)valid|=1u<<6;
        uint32_t values[15]={runtime.generation,runtime.phase,runtime.task_id,runtime.root,runtime.pending,
            runtime.command_epoch,runtime.completed_epoch,runtime.shutdown,runtime.last_operation,runtime.last_result,
            runtime.first_error,valid,applied,(uint32_t)journals_live(),runtime.clean_valid};
        for(uint32_t i=0;i<15;++i)put32(data+4+i*4,values[i]);*length=64;return 0;}
    if(command==0x1d1){if(!data||*length<64)return 3;data[0]='P';data[1]='1';data[2]='0';data[3]='J';
        uint32_t values[15]={runtime.original_model,runtime.original_ordinal,runtime.effect_valid_mask,
            runtime.master_journal.original,runtime.master_journal.applied,
            runtime.journals[0].original,runtime.journals[0].applied,
            runtime.journals[1].original,runtime.journals[1].applied,
            runtime.journals[2].original,runtime.journals[2].applied,
            runtime.journals[3].original,runtime.journals[3].applied,
            runtime.journals[4].original,runtime.journals[4].applied};
        for(uint32_t i=0;i<15;++i)put32(data+4+i*4,values[i]);*length=64;return 0;}
    if(command==0x1d2){if(!data||*length<16)return 3;data[0]='P';data[1]='1';data[2]='0';data[3]='P';
        put32(data+4,runtime.preset_journal.valid);put32(data+8,runtime.preset_journal.original);
        put32(data+12,runtime.preset_journal.applied);*length=16;return 0;}
    if(command==0x1d3){if(!data||*length<16)return 3;uint32_t valid=0,changed=0;
        for(uint32_t i=0;i<OP_TONE_COUNT;++i){if(runtime.tone_journals[i].valid)valid|=1u<<i;
            if(runtime.tone_journals[i].valid&&runtime.tone_journals[i].applied!=runtime.tone_journals[i].original)changed|=1u<<i;}
        data[0]='P';data[1]='1';data[2]='0';data[3]='E';put32(data+4,valid);put32(data+8,changed);
        put32(data+12,OP_TONE_COUNT);*length=16;return 0;}
    if(command==0x1de){if(!data||*length<12)return 3;data[0]='P';data[1]='1';data[2]='0';data[3]='T';
        put32(data+4,runtime.task_id);put32(data+8,(uint32_t)task_retired());*length=12;return 0;}
    if(command==0x1df){if(!data||*length<8||journals_live()||runtime.command_epoch!=runtime.completed_epoch)return 3;
        runtime.shutdown=1;barrier();data[0]='P';data[1]='1';data[2]='0';data[3]='X';put32(data+4,runtime.task_id);*length=8;return 0;}
    return 2;
}
