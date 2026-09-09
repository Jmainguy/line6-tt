#include <stdint.h>
#include "tt-agent-abi.h"

enum { CLEAN_READY=1,CLEAN_QUEUED=2,CLEAN_PREPARE=3,CLEAN_ACTIVE=4,
       CLEAN_RESTORE=5,CLEAN_COMPLETE=6,CLEAN_FAILED=7,CLEAN_RETIRED=8 };
enum { CLEAN_STACK_BASE=0x2000d200u,CLEAN_STACK_BYTES=0x600u,CLEAN_TICKS=10000000u };
static const uint32_t properties[10]={0x240u,0x23fu,0x23eu,0x23du,0x23cu,
    0x241u,0x242u,0x243u,0x245u,0x246u};
struct clean_runtime {
    uint32_t generation,nonce,phase,task_id,amp,original_model,original_ordinal;
    uint32_t applied_model,final_model,original_mask,disabled_mask,restored_mask;
    int32_t task_status,model_apply_status,model_restore_status,first_error;
    uint32_t command_epoch,completed_epoch,shutdown;
};
__attribute__((section(".agent.runtime"))) static volatile struct clean_runtime runtime={0};

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void barrier(void){__asm__ volatile("dsb\nisb":::"memory");}
static void clear_runtime(void){volatile uint32_t *p=(volatile uint32_t *)&runtime;
    for(uint32_t i=0;i<sizeof(runtime)/4;++i)p[i]=0;}
static uint32_t enter(void){uint32_t v;__asm__ volatile("mrs %0, primask\ncpsid i":"=r"(v)::"memory");return v;}
static void leave(uint32_t v){if(!(v&1u))__asm__ volatile("cpsie i":::"memory");}
static int topology(uint32_t *amp_out){
    const volatile uint32_t *services=(const volatile uint32_t *)0x100162c4u;
    const volatile uint32_t *guitar_service=services+5,*amp_service=services+50;
    uint32_t root=*(const volatile uint32_t *)0x100041b0u;
    uint32_t guitar=guitar_service[1],amp=amp_service[1];
    if(!root||root!=services[1]||guitar_service[0]!=0x254u||guitar!=0x10004388u||
       guitar_service[2]!=0x10006eb0u||guitar_service[3]!=25||guitar_service[4]!=25||
       amp_service[0]!=0x217u||amp!=0x100044a8u||amp_service[2]!=0x10006c18u||
       amp_service[3]!=5||amp_service[4]!=5||
       *(const volatile uint32_t *)(uintptr_t)(amp+8)!=guitar||
       *(const volatile uint32_t *)(uintptr_t)(amp+12)!=7)return 0;
    *amp_out=amp;return 1;
}
static int stack_unowned(void){
    const volatile uint32_t *tasks=(const volatile uint32_t *)0x10007748u;
    for(uint32_t i=0;i<16;++i){const volatile uint32_t *t=tasks+i*11;
        if((t[4]&1u)&&!(t[4]&4u)&&
           ((t[0]>=CLEAN_STACK_BASE&&t[0]<CLEAN_STACK_BASE+CLEAN_STACK_BYTES)||
            (t[1]>CLEAN_STACK_BASE&&t[1]<=CLEAN_STACK_BASE+CLEAN_STACK_BYTES)))return 0;}
    return 1;
}
static int32_t get_property(uint32_t property,uint8_t *value){
    uint32_t result[2]={0,0};
    typedef int32_t (*fn)(uint32_t,uint32_t,void *);
    int32_t status=((fn)(uintptr_t)0x10087fc1u)(1,property,result);
    /* Stock scalar records are {type_tag, value}; tag 1 is boolean. */
    if(status>=0){if(result[0]!=1u)return -18;*value=(uint8_t)result[1];}
    return status;
}
static int32_t set_property(uint32_t property,uint32_t value){
    typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t);
    return ((fn)(uintptr_t)0x10088029u)(1,property,value);
}
static int32_t catalog_record(uint32_t global,uint32_t record[14]){
    typedef int32_t (*fn)(uint32_t,void *);return ((fn)(uintptr_t)0x10081951u)(global,record);
}
static int32_t resolve(uint32_t amp,uint32_t symbol,uint32_t *ordinal,uint32_t *global){
    typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t *,uint32_t *);
    return ((fn)(uintptr_t)0x10082dc3u)(amp,symbol,ordinal,global);
}
static int32_t select_model(uint32_t amp,uint32_t ordinal){
    typedef int32_t (*fn)(uint32_t,uint32_t);return ((fn)(uintptr_t)0x10083059u)(amp,ordinal);
}
static void delay(uint32_t ticks){typedef void (*fn)(uint32_t);((fn)(uintptr_t)0x100168adu)(ticks);}
static int32_t write_verified(uint32_t property,uint8_t target){
    int32_t status=set_property(property,target);if(status<0)return status;
    /* The writer queues work to the DSP service.  Give its reply task time to
     * commit the property before asking the synchronous reader to verify it. */
    delay(64);
    for(uint32_t i=0;i<16;++i){uint8_t value=0xff;status=get_property(property,&value);
        if(status<0)return status;if(value==target)return 0;delay(16);}
    return -17;
}

static void clean_once(volatile struct clean_runtime *r){
    uint8_t originals[10]={0},value=0;uint32_t record[14],global=0,bypass_ordinal=0;
    r->phase=CLEAN_PREPARE;barrier();
    uint32_t current=*(const volatile uint32_t *)(uintptr_t)(r->amp+16);
    int32_t status=catalog_record(current,record);
    if(status<0||(status=resolve(r->amp,record[2],(uint32_t *)&r->original_ordinal,&global))<0||global!=current||
       (status=resolve(r->amp,0x60u,&bypass_ordinal,&global))<0||bypass_ordinal!=64u||global!=66u){r->first_error=status<0?status:-14;goto failed;}
    r->original_model=current;
    for(uint32_t i=0;i<10;++i){status=get_property(properties[i],&value);
        if(status<0||value>1u){r->first_error=status<0?status:-15;goto failed;}
        originals[i]=value;r->original_mask|=(uint32_t)value<<i;}
    r->model_apply_status=select_model(r->amp,bypass_ordinal);
    r->applied_model=*(const volatile uint32_t *)(uintptr_t)(r->amp+16);
    if(r->model_apply_status<0||r->applied_model!=66u){r->first_error=r->model_apply_status<0?r->model_apply_status:-16;goto restore;}
    for(uint32_t i=0;i<10;++i){r->disabled_mask|=1u<<i;barrier();status=write_verified(properties[i],0);
        if(status<0){r->first_error=status;goto restore;}
    }
    r->phase=CLEAN_ACTIVE;barrier();delay(CLEAN_TICKS);
restore:
    r->phase=CLEAN_RESTORE;barrier();
    for(uint32_t i=10;i>0;--i){uint32_t j=i-1;
        if(!(r->disabled_mask&(1u<<j)))continue;
        status=write_verified(properties[j],originals[j]);
        if(status>=0)r->restored_mask|=1u<<j;
        else if(!r->first_error)r->first_error=status;}
    if(r->original_model&&*(const volatile uint32_t *)(uintptr_t)(r->amp+16)!=r->original_model)
        r->model_restore_status=select_model(r->amp,r->original_ordinal);
    r->final_model=*(const volatile uint32_t *)(uintptr_t)(r->amp+16);barrier();
    if(!r->first_error&&r->disabled_mask==0x3ffu&&r->restored_mask==0x3ffu&&
       r->model_restore_status>=0&&r->final_model==r->original_model){r->phase=CLEAN_COMPLETE;barrier();return;}
failed:r->phase=CLEAN_FAILED;barrier();
}

static void clean_worker(void *context){
    volatile struct clean_runtime *r=(volatile struct clean_runtime *)context;
    uint32_t seen=0;
    for(;;){
        if(r->shutdown){r->phase=CLEAN_RETIRED;barrier();return;}
        if(r->command_epoch==seen){delay(1);continue;}
        seen=r->command_epoch;clean_once(r);r->completed_epoch=seen;barrier();
    }
}

static uint32_t queue(void){
    uint32_t amp=0;if(!topology(&amp)||runtime.phase!=CLEAN_READY||runtime.shutdown)return 12;
    runtime.amp=amp;runtime.phase=CLEAN_QUEUED;runtime.command_epoch++;barrier();
    if(runtime.task_id)return 0;
    uint32_t saved=enter();int valid=stack_unowned();leave(saved);if(!valid)return 12;
    typedef int32_t (*create_fn)(void (*)(void *),uint32_t,uint8_t *,uint32_t,void *);
    /* Stay below DSP reply (0x4b) and EP0 (0x50); synchronous getters need
     * the reply task to preempt this worker. Stock start-task makes 0x4a run. */
    int32_t task=((create_fn)(uintptr_t)0x10009329u)(clean_worker,0x4au,
        (uint8_t *)(uintptr_t)CLEAN_STACK_BASE,CLEAN_STACK_BYTES,(void *)&runtime);
    if(task<0){runtime.task_status=task;runtime.completed_epoch=runtime.command_epoch;
        runtime.phase=CLEAN_FAILED;return 16;}
    runtime.task_id=(uint32_t)task;barrier();
    typedef int32_t (*start_fn)(uint32_t);runtime.task_status=((start_fn)(uintptr_t)0x1001684du)((uint32_t)task);
    if(runtime.task_status<0){runtime.completed_epoch=runtime.command_epoch;
        runtime.phase=CLEAN_FAILED;return 17;}return 0;
}

static int task_retired(void){
    if(!runtime.task_id||runtime.task_id>=16)return 0;
    const volatile uint32_t *t=(const volatile uint32_t *)0x10007748u+runtime.task_id*11u;
    return (t[4]&5u)==5u;
}

static void reset_session(void){
    runtime.original_model=0;runtime.original_ordinal=0;runtime.applied_model=0;
    runtime.final_model=0;runtime.original_mask=0;runtime.disabled_mask=0;
    runtime.restored_mask=0;runtime.model_apply_status=0;runtime.model_restore_status=0;
    runtime.first_error=0;runtime.phase=CLEAN_READY;barrier();
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase9_clean_session(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){uint32_t amp=0;if(!topology(&amp)||!stack_unowned())return 12;
        clear_runtime();runtime.generation=mailbox->generation;runtime.phase=CLEAN_READY;runtime.amp=amp;mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){if(runtime.task_id&&!task_retired())return 7;
        if(runtime.original_model&&runtime.final_model!=runtime.original_model)return 16;mailbox->state=0;*length=0;return 0;}
    if(command==0x170){if(!data||*length<12||runtime.shutdown||
            (runtime.phase!=CLEAN_READY&&runtime.phase!=CLEAN_COMPLETE&&runtime.phase!=CLEAN_FAILED)||
            runtime.command_epoch!=runtime.completed_epoch)return 3;
        reset_session();
        runtime.nonce=mailbox->generation^0x39c11ea5u;data[0]='C';data[1]='9';data[2]='A';data[3]='1';
        put32(data+4,mailbox->generation);put32(data+8,runtime.nonce);*length=12;return 0;}
    if(command==0x171){if(runtime.nonce!=(mailbox->generation^0x39c11ea5u)||!data||*length<8)return 3;
        runtime.nonce=0;uint32_t status=queue();data[0]='C';data[1]='9';data[2]='Q';data[3]='1';put32(data+4,status);*length=8;return 0;}
    if(command==0x172){if(!data||*length<64)return 3;data[0]='C';data[1]='9';data[2]='S';data[3]='1';
        uint32_t values[15]={runtime.generation,runtime.phase,runtime.task_id,runtime.amp,
            runtime.original_model,runtime.original_ordinal,runtime.applied_model,runtime.final_model,
            runtime.original_mask,runtime.disabled_mask,runtime.restored_mask,(uint32_t)runtime.task_status,
            (uint32_t)runtime.model_apply_status,(uint32_t)runtime.model_restore_status,(uint32_t)runtime.first_error};
        for(uint32_t i=0;i<15;++i)put32(data+4+i*4,values[i]);*length=64;return 0;}
    if(command==0x173){if(!data||*length<8||runtime.command_epoch!=runtime.completed_epoch)return 3;
        runtime.shutdown=1;barrier();data[0]='C';data[1]='9';data[2]='X';data[3]='1';put32(data+4,runtime.task_id);*length=8;return 0;}
    if(command==0x174){if(!data||*length<12)return 3;data[0]='C';data[1]='9';data[2]='T';data[3]='1';
        put32(data+4,runtime.task_id);put32(data+8,(uint32_t)task_retired());*length=12;return 0;}
    return 2;
}
