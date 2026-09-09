#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-transfer-finish.h"
#include "../firmware/tt-metadata-finish-controller.h"
struct controller {unsigned reads,fault;struct tt_setup_epoch *epoch;};
static uint32_t read32(void *p,uintptr_t address) {
    struct controller *c=p;
    const uintptr_t order[]={0x400061ac,0x400061b0,0x400061b4,0x400061b8,0x400061bc,0x400061ac};
    assert(c->reads<6 && address==order[c->reads]);
    unsigned index=c->reads++;
    if(c->fault>=1 && c->fault<=8 && index==1+(c->fault-1)/2)
        return c->fault&1?1:0x10000;
    if(c->fault==9 && index==0)return 1;
    if(c->fault==10 && index==5)return 1;
    if(c->fault==11 && index==5)++c->epoch->current;
    return address==0x400061ac?0:0x80008; /* unrelated audio bits */
}
struct state {
    struct tt_submission_state sub;
    struct tt_reader_events events;
    struct tt_completion_bindings binding;
    struct tt_metadata_takeover lease;
    struct tt_metadata_completion_status in_status,out_status;
    struct tt_metadata_prime_observer in_observer,out_observer;
    struct tt_submission_token out;
    struct tt_reader_event event;
    struct tt_metadata_publication pub;
};
int main(void) {
    for(unsigned hardware=0;hardware<15;++hardware) for(unsigned fault=0;fault<15;++fault) {
        struct state s={0};
        s.lease.phase=TT_TAKEOVER_CUSTOM;s.lease.epoch=9;s.pub.generation=9;
        struct tt_submission_token in;
        assert(tt_submission_reserve(&s.sub,1,9,1,&in));
        assert(tt_submission_arm(&s.sub,1,in,9));
        assert(tt_metadata_prime_observer_begin(&s.in_observer,&s.sub,in,100,10,4));
        assert(tt_metadata_status_capture(&s.in_status,&s.sub,in,0x8000,1));
        assert(tt_completion_publish(&s.sub,&s.events,&s.binding,1));
        assert(tt_events_claim(&s.events,&s.event)==TT_EVENT_TAKEN);
        assert(tt_submission_reserve(&s.sub,0,9,1,&s.out));
        assert(tt_submission_arm(&s.sub,0,s.out,9));
        assert(tt_metadata_prime_observer_begin_direction(&s.out_observer,&s.sub,s.out,101,10,4,0));
        assert(tt_metadata_status_handoff(&s.lease,&s.sub,&s.events,&s.binding,&s.event,
            in,s.out,&s.in_status,9));
        assert(tt_metadata_out_completion_publish(&s.lease,&s.sub,&s.events,&s.binding,
            &s.out_status,s.out,0x8000,1));
        assert(tt_events_claim(&s.events,&s.event)==TT_EVENT_TAKEN);
        assert(tt_events_push(&s.events,10,1)); /* Never consume the next SETUP. */
        if(fault==1)s.in_status.original=0x8040;
        if(fault==2)s.out_status.original=0x18000;
        if(fault==3)++s.out.serial;
        if(fault==4)++s.event.serial;
        if(fault==5)s.binding.event_serial[1]=1;
        if(fault==6)++s.in_observer.owner.serial;
        if(fault==7)++s.out_observer.owner.epoch;
        if(fault==8)s.pub.armed=1;
        if(fault==9)s.sub.slot[1].phase=TT_SUBMISSION_ARMED;
        if(fault==12)s.in_observer.result=TT_META_PRIME_FAILED;
        if(fault==13)s.out_observer.result=TT_META_PRIME_CANCEL;
        struct state before=s;
        struct tt_setup_epoch epoch={9};
        struct controller controller={0,hardware,&epoch};
        const struct tt_cancel_io io={read32,0,0};
        int idle=tt_metadata_finish_controller_idle(&io,&controller,&epoch,9,
            hardware==12?0:1,hardware==13,hardware==14);
        assert(idle==(hardware==0));
        assert(controller.reads<=6);
        if(hardware>=12)assert(!controller.reads);
        assert((idle && tt_metadata_transfer_finish(&s.lease,&s.sub,&s.events,&s.binding,&s.event,in,
            &s.out,&s.in_status,&s.out_status,&s.in_observer,&s.out_observer,&s.pub,
            fault==10?10:9,fault==11?2:fault==14?0:1))==(fault==0 && hardware==0));
        if(fault || hardware) {assert(!memcmp(&s,&before,sizeof s));continue;}
        assert(s.sub.serial==2 && !s.sub.failed && !s.sub.slot[0].phase && !s.sub.slot[1].phase);
        assert(!s.lease.phase && !s.lease.epoch && !s.out.serial);
        assert(!s.in_status.owner.serial && !s.out_status.owner.serial);
        assert(!s.in_observer.owner.serial && !s.out_observer.owner.serial);
        assert(!memcmp(&s.pub,&before.pub,sizeof s.pub));
        assert(s.events.serial==before.events.serial && s.events.count==1);
        assert(!memcmp(s.events.queue,before.events.queue,sizeof s.events.queue));
        assert(tt_events_claim(&s.events,&s.event)==TT_EVENT_TAKEN && s.event.epoch==10);
        assert(tt_takeover_begin(&s.lease,&s.sub,10,200,10,4,1));
        assert(tt_submission_reserve(&s.sub,1,10,1,&in) && in.serial==3);
    }
}
