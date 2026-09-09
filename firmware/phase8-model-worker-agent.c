#include <stdint.h>
#include "tt-agent-abi.h"

enum { MODEL_READY=1,MODEL_QUEUED=2,MODEL_RUNNING=3,MODEL_COMPLETE=4,MODEL_FAILED=5 };
enum { MODEL_STACK_BASE=0x2000d480u,MODEL_STACK_BYTES=0x380u };
struct model_runtime {
    uint32_t generation,nonce,phase,task_id;
    uint32_t amp,peer,original_global,original_ordinal;
    uint32_t bypass_ordinal,bypass_global,applied_global,final_global;
    int32_t resolve_status,task_status,apply_status,restore_status;
};
__attribute__((section(".agent.runtime"))) static volatile struct model_runtime runtime={0};

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void barrier(void){__asm__ volatile("dsb\nisb":::"memory");}
static void clear_runtime(void){volatile uint32_t *p=(volatile uint32_t *)&runtime;
    for(uint32_t i=0;i<sizeof(runtime)/4;++i)p[i]=0;}
static uint32_t enter(void){uint32_t v;__asm__ volatile("mrs %0, primask\ncpsid i":"=r"(v)::"memory");return v;}
static void leave(uint32_t v){if(!(v&1u))__asm__ volatile("cpsie i":::"memory");}
static int topology(uint32_t *amp_out,uint32_t *peer_out){
    const volatile uint32_t *services=(const volatile uint32_t *)0x100162c4u;
    const volatile uint32_t *amp_service=services+50;
    uint32_t root=*(const volatile uint32_t *)0x100041b0u;
    uint32_t guitar=services[6],amp=amp_service[1];
    if(!root||root!=services[1]||guitar!=0x10004388u||amp_service[0]!=0x217u||
       amp!=0x100044a8u||amp_service[2]!=0x10006c18u||amp_service[3]!=5||
       amp_service[4]!=5||*(const volatile uint32_t *)(uintptr_t)(amp+8)!=guitar||
       *(const volatile uint32_t *)(uintptr_t)(amp+12)!=7)return 0;
    uint32_t peer=*(const volatile uint32_t *)(uintptr_t)(amp+4);
    if(!peer)return 0;
    *amp_out=amp;*peer_out=peer;return 1;
}
static int stack_unowned(void){
    const volatile uint32_t *tasks=(const volatile uint32_t *)0x10007748u;
    for(uint32_t i=0;i<16;++i){const volatile uint32_t *t=tasks+i*11;
        if((t[4]&1u)&&((t[0]>=MODEL_STACK_BASE&&t[0]<MODEL_STACK_BASE+MODEL_STACK_BYTES)||
                       (t[1]>MODEL_STACK_BASE&&t[1]<=MODEL_STACK_BASE+MODEL_STACK_BYTES)))return 0;}
    return 1;
}
static int32_t catalog_record(uint32_t global,uint32_t record[14]){
    typedef int32_t (*fn)(uint32_t,void *);
    return ((fn)(uintptr_t)0x10081951u)(global,record);
}
static int32_t resolve(uint32_t amp,uint32_t symbol,uint32_t *ordinal,uint32_t *global){
    typedef int32_t (*fn)(uint32_t,uint32_t,uint32_t *,uint32_t *);
    return ((fn)(uintptr_t)0x10082dc3u)(amp,symbol,ordinal,global);
}
static int32_t select_model(uint32_t amp,uint32_t ordinal){
    typedef int32_t (*fn)(uint32_t,uint32_t);
    return ((fn)(uintptr_t)0x10083059u)(amp,ordinal);
}
static void model_worker(void *context){
    volatile struct model_runtime *r=(volatile struct model_runtime *)context;
    r->phase=MODEL_RUNNING;barrier();
    r->apply_status=select_model(r->amp,r->bypass_ordinal);
    r->applied_global=*(const volatile uint32_t *)(uintptr_t)(r->amp+16);barrier();
    /* Restore whenever local identity differs, including a negative stock
     * return after the DSP/local state had already changed. */
    if(r->applied_global!=r->original_global)
        r->restore_status=select_model(r->amp,r->original_ordinal);
    else r->restore_status=0;
    r->final_global=*(const volatile uint32_t *)(uintptr_t)(r->amp+16);barrier();
    r->phase=(r->apply_status>=0&&r->applied_global==66u&&r->restore_status>=0&&
              r->final_global==r->original_global)?MODEL_COMPLETE:MODEL_FAILED;
    barrier();
}
static uint32_t prepare_transaction(void){
    uint32_t amp=0,peer=0,record[14],original_ordinal=0,original_global=0;
    uint32_t bypass_ordinal=0,bypass_global=0;
    uint32_t saved=enter();
    int valid=topology(&amp,&peer)&&stack_unowned()&&runtime.phase==MODEL_READY;
    leave(saved);if(!valid)return 12;
    uint32_t current=*(const volatile uint32_t *)(uintptr_t)(amp+16);
    int32_t status=catalog_record(current,record);
    if(status<0)return 13;
    status=resolve(amp,record[2],&original_ordinal,&original_global);
    if(status<0||original_global!=current)return 14;
    status=resolve(amp,0x60u,&bypass_ordinal,&bypass_global);
    if(status<0||bypass_ordinal!=64u||bypass_global!=66u||current==66u)return 15;
    runtime.amp=amp;runtime.peer=peer;runtime.original_global=current;
    runtime.original_ordinal=original_ordinal;runtime.bypass_ordinal=bypass_ordinal;
    runtime.bypass_global=bypass_global;runtime.applied_global=current;
    runtime.final_global=current;runtime.resolve_status=0;runtime.task_status=-1;
    runtime.apply_status=-1;runtime.restore_status=-1;runtime.phase=MODEL_QUEUED;barrier();
    typedef int32_t (*create_fn)(void (*)(void *),uint32_t,uint8_t *,uint32_t,void *);
    /* EP0 runs at 0x50. The earlier 0x4a worker could remain ready forever
     * while EP0 serviced polling requests. 0x51 permits the bounded worker to
     * preempt only long enough to apply and restore the model. */
    int32_t task=((create_fn)(uintptr_t)0x10009329u)(model_worker,0x51u,
        (uint8_t *)(uintptr_t)MODEL_STACK_BASE,MODEL_STACK_BYTES,(void *)&runtime);
    if(task<0){runtime.task_status=task;runtime.phase=MODEL_FAILED;barrier();return 16;}
    runtime.task_id=(uint32_t)task;barrier();
    /* Every recovered stock constructor caller starts the returned slot with
     * this API. It atomically changes flags 1 -> 3 and requests scheduling. */
    typedef int32_t (*start_fn)(uint32_t);
    int32_t started=((start_fn)(uintptr_t)0x1001684du)((uint32_t)task);
    runtime.task_status=started;
    if(started<0){runtime.phase=MODEL_FAILED;barrier();return 17;}
    return 0;
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase8_model_worker(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_START){
        uint32_t amp=0,peer=0;
        if(!topology(&amp,&peer))return 12;
        if(!stack_unowned())return 17;
        clear_runtime();runtime.generation=mailbox->generation;
        runtime.phase=MODEL_READY;runtime.amp=amp;runtime.peer=peer;
        mailbox->state=2;*length=0;return 0;}
    if(command==TT_AGENT_CMD_STOP){
        if(runtime.phase==MODEL_QUEUED||runtime.phase==MODEL_RUNNING)return 7;
        if((runtime.phase==MODEL_FAILED||runtime.phase==MODEL_COMPLETE)&&runtime.original_global&&
           *(const volatile uint32_t *)(uintptr_t)(runtime.amp+16)!=runtime.original_global)return 16;
        mailbox->state=0;runtime.phase=0;*length=0;return 0;}
    if(command==1){
        if(!data||*length<24)return 3;data[0]='P';data[1]='8';data[2]='W';data[3]='1';
        put32(data+4,MODEL_STACK_BASE);put32(data+8,MODEL_STACK_BYTES);
        put32(data+12,runtime.amp);put32(data+16,runtime.peer);put32(data+20,runtime.phase);
        *length=24;return 0;}
    if(command==0x150){
        if(!data||*length<12||runtime.phase!=MODEL_READY)return 3;
        runtime.nonce=mailbox->generation^0xa5c31f27u;
        data[0]='M';data[1]='W';data[2]='A';data[3]='1';put32(data+4,mailbox->generation);
        put32(data+8,runtime.nonce);*length=12;return 0;}
    if(command==0x151){
        if(runtime.nonce!=(mailbox->generation^0xa5c31f27u))return 3;runtime.nonce=0;
        uint32_t status=prepare_transaction();if(!data||*length<8)return 3;
        data[0]='M';data[1]='W';data[2]='Q';data[3]='1';put32(data+4,status);*length=8;return 0;}
    if(command==0x152){
        if(!data||*length<64)return 3;data[0]='M';data[1]='W';data[2]='S';data[3]='1';
        uint32_t values[15]={runtime.generation,runtime.phase,runtime.task_id,
            runtime.amp,runtime.peer,runtime.original_global,runtime.original_ordinal,
            runtime.bypass_ordinal,runtime.bypass_global,runtime.applied_global,
            runtime.final_global,(uint32_t)runtime.resolve_status,
            (uint32_t)runtime.task_status,(uint32_t)runtime.apply_status,
            (uint32_t)runtime.restore_status};
        for(uint32_t i=0;i<15;++i)put32(data+4+i*4,values[i]);*length=64;return 0;}
    if(command==0x153){
        if(!data||*length<28||runtime.task_id>=16u)return 3;
        const volatile uint32_t *task=(const volatile uint32_t *)0x10007748u+runtime.task_id*11u;
        data[0]='P';data[1]='8';data[2]='T';data[3]='2';
        put32(data+4,runtime.task_id);put32(data+8,task[0]);put32(data+12,task[1]);
        put32(data+16,task[4]);put32(data+20,task[7]);put32(data+24,task[10]);
        *length=28;return 0;}
    return 2;
}
