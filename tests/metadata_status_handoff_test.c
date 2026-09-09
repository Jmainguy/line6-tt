#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-status-handoff.h"
int main(void) {
    for(unsigned early=0;early<2;++early) for(unsigned fault=0;fault<9;++fault) {
        struct tt_submission_state sub={0};
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_CUSTOM,.epoch=9};
        struct tt_metadata_completion_status in_status={0},out_status={0};
        struct tt_submission_token in,out,resolved;
        struct tt_reader_event event;
        assert(tt_submission_reserve(&sub,1,9,1,&in));
        assert(tt_submission_arm(&sub,1,in,9));
        assert(tt_metadata_status_capture(&in_status,&sub,in,0x8000,1));
        assert(tt_completion_publish(&sub,&events,&binding,1));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(tt_submission_reserve(&sub,0,9,1,&out));
        assert(tt_submission_arm(&sub,0,out,9));
        if(early)assert(tt_metadata_out_completion_publish(&lease,&sub,&events,&binding,
            &out_status,out,0x8000,1));
        struct tt_submission_token supplied=out;
        if(fault==1)++supplied.serial;
        if(fault==2)++event.serial;
        if(fault==3)in_status.original=0x8040;
        if(fault==4)lease.phase=TT_TAKEOVER_FAILED;
        if(fault==5)sub.slot[0].phase=TT_SUBMISSION_PREPARED;
        if(fault==6)++binding.event_serial[1];
        if(fault==7)++in.serial;
        struct tt_submission_state before=sub;
        struct tt_reader_events old_events=events;
        struct tt_completion_bindings old_binding=binding;
        assert(tt_metadata_status_handoff(&lease,&sub,&events,&binding,&event,in,supplied,
            &in_status,fault==8?10:9)==(fault==0));
        assert(!memcmp(&sub,&before,sizeof sub));
        if(fault) {
            assert(!memcmp(&events,&old_events,sizeof events));
            assert(!memcmp(&binding,&old_binding,sizeof binding));
            continue;
        }
        assert(!events.active.serial && !event.serial && !binding.event_serial[1]);
        assert(events.count==early && events.serial==old_events.serial);
        assert(!memcmp(events.queue,old_events.queue,sizeof events.queue));
        if(!early)assert(tt_metadata_out_completion_publish(&lease,&sub,&events,&binding,
            &out_status,out,0x8000,1));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(event.code==2);
        assert(tt_completion_resolve(&sub,&events,&binding,&event,&resolved));
        assert(resolved.serial==out.serial && resolved.epoch==out.epoch);
        assert(sub.slot[1].phase==TT_SUBMISSION_DONE && lease.phase==TT_TAKEOVER_CUSTOM);
    }
}
