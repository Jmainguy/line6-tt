#include <assert.h>
#include "../firmware/tt-metadata-out-irq.h"
#include "../firmware/tt-metadata-out-dispatch.h"
struct model {
    unsigned mask,initial,fault,reads,writes,signals;
    uint32_t bits;
    struct tt_reader_events *events;
    struct tt_metadata_completion_status *status;
};
static uint32_t enter(void *p){struct model *m=p;uint32_t old=m->mask;m->mask=1;return old;}
static void leave(void *p,uint32_t mask){struct model *m=p;assert(m->mask==1);m->mask=mask;}
static int read32(void *p,uintptr_t a,uint32_t *v) {
    struct model *m=p;assert(m->mask==1);++m->reads;
    if(a==0x400061bc){*v=m->bits;return m->fault!=1;}
    assert(a==0x2000d004 && m->reads==2);*v=m->fault==6?0x8040:0x8000;
    return m->fault!=2;
}
static int write32(void *p,uintptr_t a,uint32_t v) {
    struct model *m=p;assert(m->mask==1 && a==0x400061bc && v==1);
    assert(m->events->count==1 && m->status->owner.serial==2);
    ++m->writes;
    if(m->fault==3)return 0;
    m->bits&=~v;return 1;
}
static int signal(void *p) {
    struct model *m=p;assert(m->mask==m->initial);++m->signals;
    return m->fault!=4;
}
int main(void) {
    const struct tt_metadata_out_irq_ops ops={enter,leave,read32,write32,signal};
    for(unsigned mask=0;mask<2;++mask)for(unsigned fault=0;fault<10;++fault) {
        struct tt_submission_state sub={0};struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};struct tt_metadata_completion_status status={0};
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_CUSTOM,.epoch=9};
        struct tt_submission_token in,out;
        assert(tt_submission_reserve(&sub,1,9,1,&in));
        assert(tt_submission_reserve(&sub,0,9,1,&out));
        assert(tt_submission_arm(&sub,0,out,9));
        if(fault==5)for(unsigned i=0;i<8;++i)assert(tt_events_push(&events,9,1));
        if(fault==7)++out.serial;
        struct model m={mask,mask,fault,0,0,0,fault==8?0x90008:0x90009,&events,&status};
        unsigned result=tt_metadata_out_irq(&lease,&sub,&events,&binding,&status,out,
            fault==9?0:1,&ops,&m);
        assert(m.mask==mask && sub.slot[0].token.serial==2 && lease.phase==TT_TAKEOVER_CUSTOM);
        assert(result==(fault==0 || fault==6?TT_OUT_IRQ_POSTED:fault==8?TT_OUT_IRQ_NONE:TT_OUT_IRQ_ERROR));
        assert(m.signals==(fault==8 || fault==9?0:1));
        assert(m.writes==(fault==0 || fault==3 || fault==4 || fault==6?1:0));
        assert((m.bits&0x90008)==0x90008);
        if(fault==9)assert(!m.reads && !sub.failed && !events.failed);
        if(fault==1 || fault==2 || fault==3 || fault==4 || fault==5 || fault==7)
            assert(sub.failed && events.failed);
        if(fault==0 || fault==3 || fault==4 || fault==6)
            assert(status.owner.serial==2 && binding.event_serial[0]==1);
    }
    for(unsigned fault=0;fault<10;++fault) {
        struct tt_submission_state sub={0};struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};struct tt_metadata_completion_status status={0};
        struct tt_metadata_takeover lease={0};struct tt_metadata_prime_observer observer={0};
        struct tt_submission_token saved={0};
        struct model m={1,1,0,0,0,0,0x90009,&events,&status};
        if(fault) {
            lease.phase=TT_TAKEOVER_CUSTOM;lease.epoch=9;
            struct tt_submission_token in;
            assert(tt_submission_reserve(&sub,1,9,1,&in));
            assert(tt_submission_reserve(&sub,0,9,1,&saved));
            assert(tt_submission_arm(&sub,0,saved,9));
            assert(tt_metadata_prime_observer_begin_direction(&observer,&sub,saved,100,10,4,0));
        }
        if(fault==2)lease.phase=TT_TAKEOVER_DRAIN;
        if(fault==3)lease.phase=TT_TAKEOVER_IDLE;
        if(fault==4)++saved.serial;
        if(fault==5)++observer.owner.epoch;
        if(fault==8)m.bits=0x90008;
        if(fault==9)observer.result=TT_META_PRIME_FAILED;
        unsigned result=tt_metadata_out_dispatch(&lease,&sub,&events,&binding,&status,
            &saved,&observer,fault==6,fault==7?0:1,&ops,&m);
        assert(result==(!fault?TT_OUT_ROUTE_LEGACY:fault==1 || fault==8?TT_OUT_ROUTE_OWNED:TT_OUT_ROUTE_ERROR));
        if(fault!=1 && fault!=8)assert(!m.reads && !m.writes && !m.signals);
        if(fault==8)assert(m.reads==1 && !m.writes && !m.signals);
        if(fault==1)assert(m.reads==2 && m.writes==1 && m.signals==1);
    }
}
