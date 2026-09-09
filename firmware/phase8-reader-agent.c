#include <stdint.h>
#include "tt-agent-abi.h"
#include "tt-read-lifecycle.h"
#include "tt-priority-control-policy.h"
#include "tt-read-snapshot.h"
#include "tt-read-submit.h"
#include "tt-transient-patch.h"
#include "phase8-reader-stock-manifest.h"

extern const uint8_t __reader_load_start[];
extern const uint8_t __reader_load_end[];
extern const uint8_t __reader_exec_start[];
extern const uint8_t __reader_exec_end[];
extern const uint8_t __reader_state_start[];
extern const uint8_t __reader_state_end[];
extern const uint8_t __reader_protocol_state_start[];
extern const uint8_t __reader_protocol_state_end[];
extern const uint8_t __fixed_patch_load[],__streamed_patch_load[];
extern const uint8_t __notification_patch_load[],__id_patch_load[];
extern const uint8_t __reply_patch_load[],__close_patch_load[],__model_patch_load[];
extern struct tt_read_lifecycle tt_probe_state;
extern struct tt_scalar_read_binding tt_probe_policy[16];
extern uint32_t tt_probe_policy_count;
extern void tt_probe_policy_revoke(void);
extern int tt_probe_policy_prepare(uint32_t,uint32_t,uint32_t,uint32_t *);
extern int tt_probe_submit_and_kick(void);
extern int tt_probe_result(uint32_t,struct tt_read_result *);

#ifdef TT_SYSTEM_PROFILE
enum { READER_CONTROL_COUNT=4 };
#elif defined(TT_RATE_PROFILE)
enum { READER_CONTROL_COUNT=1 };
#elif defined(TT_GUITAR_PROFILE)
enum { READER_CONTROL_COUNT=10 };
#else
enum { READER_CONTROL_COUNT=5 };
#endif
#ifdef TT_SYSTEM_PROFILE
enum { READER_EXEC_CAPACITY=0x6d0, READER_EXEC_BYTES=0x624,
#elif defined(TT_RATE_PROFILE)
enum { READER_EXEC_CAPACITY=0x6d0, READER_EXEC_BYTES=0x618,
#else
enum { READER_EXEC_CAPACITY=0x6d0, READER_EXEC_BYTES=0x6c4,
#endif
       READER_PATCH_COUNT=7, READER_QUERY_BASE=0x100, READER_RESULT=0x110,
       READER_WRITE_ARM=0x118, READER_WRITE_BASE=0x120, READER_RESTORE=0x130 };
struct reader_runtime {
    uint32_t active_tag;
    uint32_t host_token,last_id;
    uint32_t write_nonce,journal_selector,journal_original;
    uint8_t original_near[READER_EXEC_BYTES];
    struct tt_transient_patch patches[READER_PATCH_COUNT];
};
__attribute__((section(".agent.runtime"))) static struct reader_runtime runtime;
#ifdef TT_GUITAR_PROFILE
static const uint8_t guitar_wires[10]={15,14,13,12,11,16,17,18,20,21};
#endif

static uint32_t generation_tag(uint32_t generation){
    uint32_t tag=generation^0x38523850u;return tag?tag:0xffffffffu;
}
#ifndef TT_RATE_PROFILE
static int32_t write_output(uint32_t selector,uint32_t value){
#ifdef TT_GUITAR_PROFILE
    if(selector>=READER_CONTROL_COUNT||value>1)return -1;
    uint32_t wire=guitar_wires[selector];
    typedef int32_t (*guitar_proc_fn)(uint32_t,uint32_t,uint32_t);
    return ((guitar_proc_fn)(uintptr_t)0x10088029u)(1,wire+0x231u,value);
#else
    static const uint8_t descriptor_indices[4]={1,4,5,6};
    if(selector>=READER_CONTROL_COUNT||value>1)return -1;
    if(selector==4){
        typedef int32_t (*guitar_fn)(uint32_t);
        return ((guitar_fn)(uintptr_t)0x1008807fu)(value);
    }
    uint32_t root=*(const volatile uint32_t *)(uintptr_t)0x100041b0u;
    float normalized=value?1.0f:0.0f;
    typedef int32_t (*setter_fn)(uint32_t,const void *,float *);
    return ((setter_fn)(uintptr_t)0x100879e9u)(root,
        (const void *)(uintptr_t)(0x10006940u+20u*descriptor_indices[selector]),
        &normalized);
#endif
}
#endif

static const uint8_t id_original[]=TT_READER_ID_ORIGINAL;
static const uint8_t fixed_original[]=TT_READER_FIXED_ORIGINAL;
static const uint8_t streamed_original[]=TT_READER_STREAMED_ORIGINAL;
static const uint8_t notification_original[]=TT_READER_NOTIFICATION_ORIGINAL;
static const uint8_t reply_original[]=TT_READER_REPLY_ORIGINAL;
static const uint8_t close_original[]=TT_READER_CLOSE_ORIGINAL;
static const uint8_t model_original[]=TT_READER_MODEL_ORIGINAL;

static void put32(uint8_t *p,uint32_t v){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static void copy(volatile uint8_t *d,const uint8_t *s,uint32_t n){for(uint32_t i=0;i<n;++i)d[i]=s[i];}
static int same(const volatile uint8_t *a,const uint8_t *b,uint32_t n){for(uint32_t i=0;i<n;++i)if(a[i]!=b[i])return 0;return 1;}
static void zero(volatile uint8_t *p,uint32_t n){for(uint32_t i=0;i<n;++i)p[i]=0;}
static uint32_t enter_critical(void){uint32_t v;__asm__ volatile("mrs %0, primask\ncpsid i":"=r"(v)::"memory");return v;}
static void leave_critical(uint32_t v){if(!(v&1u))__asm__ volatile("cpsie i":::"memory");}
static void barrier(void){__asm__ volatile("dsb\nisb":::"memory");}
static void set_patch(struct tt_transient_patch *p,uint32_t address,uint32_t length,
    const uint8_t *expected,const uint8_t *replacement){
    p->address=(volatile uint8_t *)(uintptr_t)address;p->length=(uint8_t)length;
    for(uint32_t i=0;i<TT_TRANSIENT_PATCH_BYTES_MAX;++i){
        p->expected[i]=i<length?expected[i]:0;p->replacement[i]=i<length?replacement[i]:0;}
}
static void prepare_patches(void){
    set_patch(&runtime.patches[0],TT_READER_REPLY_ADDRESS,TT_READER_REPLY_LENGTH,reply_original,__reply_patch_load);
    set_patch(&runtime.patches[1],TT_READER_CLOSE_ADDRESS,TT_READER_CLOSE_LENGTH,close_original,__close_patch_load);
    set_patch(&runtime.patches[2],TT_READER_MODEL_ADDRESS,TT_READER_MODEL_LENGTH,model_original,__model_patch_load);
    set_patch(&runtime.patches[3],TT_READER_FIXED_ADDRESS,TT_READER_FIXED_LENGTH,fixed_original,__fixed_patch_load);
    set_patch(&runtime.patches[4],TT_READER_STREAMED_ADDRESS,TT_READER_STREAMED_LENGTH,streamed_original,__streamed_patch_load);
    set_patch(&runtime.patches[5],TT_READER_NOTIFICATION_ADDRESS,TT_READER_NOTIFICATION_LENGTH,notification_original,__notification_patch_load);
    set_patch(&runtime.patches[6],TT_READER_ID_ADDRESS,TT_READER_ID_LENGTH,id_original,__id_patch_load);
}
static int activate_policy(void){
#ifdef TT_RATE_PROFILE
    uint32_t saved=enter_critical();
    const volatile uint32_t *meta=(const volatile uint32_t *)0x10003fccu;
    int valid=*(const volatile uint32_t *)(uintptr_t)0x10003f74u==0x10003f7cu&&
        *(const volatile uint32_t *)(uintptr_t)0x10004138u==3u&&
        meta[0]==0x10008a0cu&&meta[1]==512u;
    leave_critical(saved);return valid;
#else
    uint32_t saved=enter_critical();
    const volatile uint32_t *context_root=(const volatile uint32_t *)0x100041b0u;
    const volatile uint32_t *service=(const volatile uint32_t *)0x100162c4u;
    uint32_t root=*context_root,service_root=service[1];
#ifdef TT_GUITAR_PROFILE
    int valid=root&&root==service_root&&
        *(const volatile uint32_t *)(uintptr_t)(root+8)==0&&
        *(const volatile uint32_t *)(uintptr_t)(root+12)==0xffffffffu;
    const volatile uint32_t *guitar_service=service+5;
    uint32_t guitar=guitar_service[1],descriptor_pointer=guitar_service[2];
    const struct tt_runtime_property_descriptor *guitar_descriptors=
        (const struct tt_runtime_property_descriptor *)(uintptr_t)descriptor_pointer;
    valid=valid&&guitar_service[0]==0x254u&&guitar==0x10004388u&&
        descriptor_pointer==0x10006eb0u&&guitar_service[3]==25&&guitar_service[4]==25&&
        *(const volatile uint32_t *)(uintptr_t)(guitar+4)!=0&&
        *(const volatile uint32_t *)(uintptr_t)(guitar+8)==root;
    for(uint32_t i=0;valid&&i<READER_CONTROL_COUNT;++i){
        uint32_t wire=guitar_wires[i];
        const struct tt_runtime_property_descriptor *d=&guitar_descriptors[wire-1];
        valid=d->catalog_key==wire+0x231u&&d->tag==1&&
            !d->padding[0]&&!d->padding[1]&&!d->padding[2]&&d->wire_property_id==wire;
    }
    if(valid){
        uint32_t peer=*(const volatile uint32_t *)(uintptr_t)(guitar+4);
        for(uint32_t i=0;i<READER_CONTROL_COUNT;++i){
            tt_probe_policy[i].object_handle=peer;
            tt_probe_policy[i].wire_property_id=guitar_wires[i];
            tt_probe_policy[i].enabled_scalar=1;
        }
        tt_probe_policy_count=READER_CONTROL_COUNT;
    }
    int result=valid;
#else
    const struct tt_runtime_property_descriptor *descriptors=
        (const struct tt_runtime_property_descriptor *)(uintptr_t)0x10006940u;
    int valid=root&&root==service_root&&
        *(const volatile uint32_t *)(uintptr_t)(root+8)==0&&
        *(const volatile uint32_t *)(uintptr_t)(root+12)==0xffffffffu&&
        *(const volatile uint32_t *)(uintptr_t)(root+4)!=0&&
        tt_priority_control_descriptors_valid(service[2],descriptors,service[4]);
    int result=valid&&tt_priority_control_policy_build(tt_probe_policy,
        &tt_probe_policy_count,*(const volatile uint32_t *)(uintptr_t)(root+4));
#endif
    leave_critical(saved);return result;
#endif
}
static uint32_t start_reader(uint32_t generation){
    uint32_t length=(uint32_t)(__reader_exec_end-__reader_exec_start);
    uint32_t tag=generation_tag(generation);
    if(runtime.active_tag==tag)return 6;
    runtime.active_tag=0;
    if(length!=READER_EXEC_BYTES||length>READER_EXEC_CAPACITY||
       length!=(uint32_t)(__reader_load_end-__reader_load_start))return 6;
    copy(runtime.original_near,__reader_exec_start,length);
    copy((volatile uint8_t *)__reader_exec_start,__reader_load_start,length);barrier();
    if(!same(__reader_exec_start,__reader_load_start,length)){
        copy((volatile uint8_t *)__reader_exec_start,runtime.original_near,length);barrier();return 8;}
    zero((volatile uint8_t *)__reader_protocol_state_start,
         (uint32_t)(__reader_protocol_state_end-__reader_protocol_state_start));
    prepare_patches();struct tt_transient_patch_result result;
    uint32_t status=tt_transient_patch_install(runtime.patches,READER_PATCH_COUNT,
        enter_critical,leave_critical,barrier,&result);
    if(status){copy((volatile uint8_t *)__reader_exec_start,runtime.original_near,length);barrier();return 9;}
    if(!activate_policy()){
        status=tt_transient_patch_restore(runtime.patches,READER_PATCH_COUNT,
            enter_critical,leave_critical,barrier,&result);
        copy((volatile uint8_t *)__reader_exec_start,runtime.original_near,length);barrier();
        return status?13:12;
    }
    runtime.host_token=0;runtime.last_id=0;runtime.write_nonce=0;
    runtime.journal_selector=0;runtime.journal_original=0;
    runtime.active_tag=tag;return 0;
}
static uint32_t stop_reader(uint32_t generation){
    if(runtime.active_tag!=generation_tag(generation))return 0;
    if(tt_probe_state.phase==TT_READ_PREPARED||tt_probe_state.phase==TT_READ_INFLIGHT)return 7;
#ifndef TT_RATE_PROFILE
    if(runtime.journal_selector){
        if(write_output(runtime.journal_selector-1,runtime.journal_original)<0)return 16;
        runtime.journal_selector=0;runtime.journal_original=0;
    }
#endif
    tt_probe_policy_revoke();struct tt_transient_patch_result result;
    uint32_t status=tt_transient_patch_restore(runtime.patches,READER_PATCH_COUNT,
        enter_critical,leave_critical,barrier,&result);
    if(status)return 10;
    uint32_t length=(uint32_t)(__reader_exec_end-__reader_exec_start);
    copy((volatile uint8_t *)__reader_exec_start,runtime.original_near,length);barrier();
    if(!same(__reader_exec_start,runtime.original_near,length))return 11;
    runtime.active_tag=0;return 0;
}
static uint32_t query_reader(uint32_t selector,uint8_t *data,uint32_t *length){
    if(!data||*length<16||selector>=READER_CONTROL_COUNT)return 3;
    uint32_t token=(runtime.host_token&~15u)+16u+selector,id=0;
    if(token<runtime.host_token||!token)return 14;
    int prepared=tt_probe_policy_prepare(token,5000,selector,&id);
    int submitted=prepared==TT_HOST_PREPARED?tt_probe_submit_and_kick():TT_SUBMIT_REJECTED;
    if(prepared==TT_HOST_PREPARED){runtime.host_token=token;runtime.last_id=id;}
    data[0]='R';data[1]='Q';data[2]='P';data[3]='1';
    put32(data+4,(uint32_t)prepared);put32(data+8,(uint32_t)submitted);put32(data+12,id);
    *length=16;return 0;
}
static uint32_t arm_writer(uint32_t generation,uint8_t *data,uint32_t *length){
#ifdef TT_RATE_PROFILE
    (void)generation;(void)data;(void)length;return 2;
#else
    if(!data||*length<12||runtime.journal_selector)return 3;
    runtime.write_nonce=generation^0xa5c31f27u;
    data[0]='R';data[1]='Q';data[2]='A';data[3]='1';
    put32(data+4,generation);put32(data+8,runtime.write_nonce);*length=12;return 0;
#endif
}
static uint32_t write_reader(uint32_t generation,uint32_t selector,uint8_t *data,uint32_t *length){
#ifdef TT_RATE_PROFILE
    (void)generation;(void)selector;(void)data;(void)length;return 2;
#else
    if(!data||*length<16||selector>=READER_CONTROL_COUNT||runtime.journal_selector||
       runtime.write_nonce!=(generation^0xa5c31f27u)||(runtime.host_token&15u)!=selector)return 3;
    runtime.write_nonce=0;
    struct tt_read_result before;
    if(!tt_probe_result(runtime.last_id,&before)||before.phase!=TT_READ_COMPLETE||
       before.error||before.value_bits>1)return 15;
    uint32_t requested=1u-before.value_bits;
    runtime.journal_selector=selector+1;runtime.journal_original=before.value_bits;barrier();
    int32_t status=write_output(selector,requested);
    data[0]='R';data[1]='Q';data[2]='W';data[3]='1';put32(data+4,(uint32_t)status);
    put32(data+8,before.value_bits);put32(data+12,requested);*length=16;return 0;
#endif
}
static uint32_t restore_reader(uint8_t *data,uint32_t *length){
#ifdef TT_RATE_PROFILE
    (void)data;(void)length;return 2;
#else
    if(!data||*length<16||!runtime.journal_selector)return 3;
    uint32_t selector=runtime.journal_selector-1,original=runtime.journal_original;
    int32_t status=write_output(selector,original);
    if(status>=0){runtime.journal_selector=0;runtime.journal_original=0;barrier();}
    data[0]='R';data[1]='Q';data[2]='X';data[3]='1';put32(data+4,(uint32_t)status);
    put32(data+8,selector);put32(data+12,original);*length=16;return 0;
#endif
}
static uint32_t result_reader(uint8_t *data,uint32_t *length){
    if(!data||*length<20||!runtime.last_id)return 3;
    struct tt_read_result result;
    if(!tt_probe_result(runtime.last_id,&result))return 15;
    data[0]='R';data[1]='Q';data[2]='R';data[3]='1';
    put32(data+4,result.phase);put32(data+8,result.request_id);
    put32(data+12,(uint32_t)result.error);put32(data+16,result.value_bits);
    *length=20;return 0;
}

__attribute__((section(".agent.entry"),used))
uint32_t tt_phase8_reader_agent(volatile struct tt_agent_mailbox *mailbox,
    uint32_t command,uint8_t *data,uint32_t *length){
    if(!mailbox||mailbox->magic!=TT_AGENT_MAILBOX_MAGIC||
       mailbox->abi_version!=TT_AGENT_ABI_VERSION||!length)return 1;
    if(command==TT_AGENT_CMD_STOP){uint32_t s=stop_reader(mailbox->generation);if(!s)mailbox->state=0;*length=0;return s;}
    if(command==TT_AGENT_CMD_START){uint32_t s=start_reader(mailbox->generation);if(!s)mailbox->state=2;*length=0;return s;}
    if(runtime.active_tag==generation_tag(mailbox->generation)&&
       command>=READER_QUERY_BASE&&command<READER_QUERY_BASE+READER_CONTROL_COUNT)
        return query_reader(command-READER_QUERY_BASE,data,length);
    if(runtime.active_tag==generation_tag(mailbox->generation)&&command==READER_RESULT)
        return result_reader(data,length);
    if(runtime.active_tag==generation_tag(mailbox->generation)&&command==READER_WRITE_ARM)
        return arm_writer(mailbox->generation,data,length);
    if(runtime.active_tag==generation_tag(mailbox->generation)&&
       command>=READER_WRITE_BASE&&command<READER_WRITE_BASE+READER_CONTROL_COUNT)
        return write_reader(mailbox->generation,command-READER_WRITE_BASE,data,length);
    if(runtime.active_tag==generation_tag(mailbox->generation)&&command==READER_RESTORE)
        return restore_reader(data,length);
    if(command!=TT_AGENT_CMD_CAPABILITIES)return 2;
    if(!data||*length<28)return 3;
    data[0]='P';data[1]='8';
#ifdef TT_GUITAR_PROFILE
    data[2]='G';
#elif defined(TT_PBEN_PROFILE)
    data[2]='B';
#elif defined(TT_SYSTEM_PROFILE)
    data[2]='Q';
#elif defined(TT_RATE_PROFILE)
    data[2]='S';
#else
    data[2]='R';
#endif
    data[3]='1';
    put32(data+4,(uint32_t)(uintptr_t)__reader_exec_start);
    put32(data+8,(uint32_t)(__reader_exec_end-__reader_exec_start));
    put32(data+12,(uint32_t)(uintptr_t)__reader_load_start);
    put32(data+16,(uint32_t)(__reader_load_end-__reader_load_start));
    put32(data+20,(uint32_t)(uintptr_t)__reader_state_start);
    put32(data+24,(uint32_t)(__reader_state_end-__reader_state_start));
    *length=28;return 0;
}
