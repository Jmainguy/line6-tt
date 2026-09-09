#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-fault-reconcile.h"
struct model {uint32_t now,busy,complete,setup;unsigned reads,writes;};
static uint32_t now(void *p){return ((struct model *)p)->now;}
static uint32_t read32(void *p,uintptr_t a){struct model *m=p;++m->reads;
    if(a==0x400061ac)return m->setup;
    if(a==0x400061bc)return m->complete;
    assert(a==0x400061b0 || a==0x400061b4 || a==0x400061b8);return m->busy;
}
static int write32(void *p,uintptr_t a,uint32_t v){struct model *m=p;++m->writes;
    assert(a==0x400061b4 && v==0x10000);return 1;
}
int main(void){
    const struct tt_cancel_io ops={read32,write32,now};
    for(unsigned fault=0;fault<10;++fault){
        struct tt_metadata_fault_drain drain={0};
        struct tt_metadata_out_fault diagnostic={.latched=1,.flush_attempted=1,.owner={2,9}};
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_FAILED,.epoch=9};
        struct tt_submission_state sub={.slot={{{2,9},3},{{1,9},3}},.serial=2,.failed=1};
        struct tt_reader_events events={.active={1,9,3},.serial=3,.count=2,.failed=1};
        events.queue[0]=(struct tt_reader_event){2,9,2};
        events.queue[1]=(struct tt_reader_event){3,10,1};
        struct tt_completion_bindings binding={{2,1}};
        struct tt_fault_event_receipt receipt={0};struct tt_setup_epoch epoch={9};
        struct model m={.now=100};
        assert(tt_metadata_fault_drain_begin(&drain,&diagnostic,&lease,&sub,9,100,10,4));
        assert(tt_metadata_fault_drain_step(&drain,&lease,&sub,9,&ops,&m)==TT_FLUSH_PENDING);
        assert(tt_metadata_fault_drain_step(&drain,&lease,&sub,9,&ops,&m)==TT_FLUSH_DONE);
        if(fault==1)m.complete=1;
        if(fault==2)m.complete=0x10000;
        if(fault==3)m.busy=1;
        if(fault==4)m.setup=1;
        if(fault==5)drain.flush[0].result=TT_FLUSH_PENDING;
        if(fault==6)++sub.slot[0].token.serial;
        if(fault==7)++epoch.current;
        struct tt_reader_events old_events=events;
        struct tt_completion_bindings old_binding=binding;
        struct tt_submission_state old_sub=sub;
        unsigned writes=m.writes;
        assert(tt_metadata_fault_reconcile(&drain,&lease,&sub,&events,&binding,&receipt,&epoch,
            9,fault==8?0:1,fault==9,&ops,&m)==!fault);
        assert(m.writes==writes && !memcmp(&sub,&old_sub,sizeof sub));
        assert(lease.phase==TT_TAKEOVER_FAILED);
        if(fault){assert(!memcmp(&events,&old_events,sizeof events));assert(!memcmp(&binding,&old_binding,sizeof binding));}
        else {assert(events.failed==1 && events.count==1 && events.queue[0].epoch==10);
            assert(receipt.removed==2 && !binding.event_serial[0] && !binding.event_serial[1]);}
    }
}
