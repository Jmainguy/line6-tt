#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-fault-retire.h"
struct state {
    struct tt_metadata_takeover lease;
    struct tt_submission_state sub;
    struct tt_reader_events events;
    struct tt_completion_bindings binding;
    struct tt_metadata_out_fault fault;
    struct tt_metadata_fault_drain drain;
    struct tt_fault_event_receipt receipt;
    struct tt_submission_token out;
    struct tt_metadata_completion_status status[2];
    struct tt_metadata_prime_observer observer[2];
    struct tt_metadata_publication pub;
    struct tt_metadata_fault_archive archive;
};
int main(void) {
    for(unsigned fault=0;fault<13;++fault) {
        struct state s={0};
        s.lease.phase=TT_TAKEOVER_FAILED;s.lease.epoch=9;
        s.sub=(struct tt_submission_state){.slot={{{2,9},2},{{1,9},3}},.serial=2,.failed=1};
        s.events=(struct tt_reader_events){.serial=3,.count=1,.failed=1};
        s.events.queue[0]=(struct tt_reader_event){3,10,1};
        s.fault=(struct tt_metadata_out_fault){.latched=1,.flush_attempted=1,.wake_attempted=1,.errors=8,.owner={2,9}};
        s.drain.initialized=1;
        for(unsigned d=0;d<2;++d) {
            s.drain.owner[d]=s.sub.slot[d].token;
            s.drain.flush[d]=(struct tt_flush_state){.epoch=9,.issued=1,.direction=d,.result=TT_FLUSH_DONE};
            s.observer[d].owner=s.sub.slot[d].token;
        }
        s.out=s.sub.slot[0].token;s.pub.generation=9;
        s.receipt=(struct tt_fault_event_receipt){9,2,1,3};
        struct tt_metadata_fault_retirement r={&s.lease,&s.sub,&s.events,&s.binding,&s.fault,
            &s.drain,&s.receipt,&s.out,{&s.status[0],&s.status[1]},
            {&s.observer[0],&s.observer[1]},&s.pub,&s.archive};
        if(fault==1)s.lease.epoch=10;
        if(fault==2)s.sub.slot[0].token.serial=3;
        if(fault==3)s.binding.event_serial[0]=2;
        if(fault==4)s.events.queue[0].epoch=9;
        if(fault==5)s.drain.flush[1].result=TT_FLUSH_PENDING;
        if(fault==6)s.pub.armed=1;
        if(fault==7)s.receipt.epoch=10;
        if(fault==8)s.status[0].owner.serial=3;
        if(fault==9)s.observer[1].owner.epoch=10;
        if(fault==10)s.out.serial=3;
        if(fault==11)s.events.active.epoch=9;
        struct state before=s;
        assert(tt_metadata_fault_retire(&r,9,fault==12?0:1)==!fault);
        if(fault)assert(!memcmp(&s,&before,sizeof s));
        else {
            assert(!s.lease.phase && !s.fault.latched && !s.receipt.epoch && !s.drain.initialized);
            assert(s.sub.serial==2 && !s.sub.failed && !s.sub.slot[0].phase && !s.sub.slot[1].phase);
            assert(s.events.serial==3 && s.events.count==1 && s.events.queue[0].epoch==10 && !s.events.failed);
            assert(s.pub.generation==9);
            assert(!memcmp(&s.archive.diagnostic,&before.fault,sizeof s.fault));
            assert(!memcmp(&s.archive.receipt,&before.receipt,sizeof s.receipt));
            before=s;assert(!tt_metadata_fault_retire(&r,9,1));assert(!memcmp(&s,&before,sizeof s));
        }
    }
}
