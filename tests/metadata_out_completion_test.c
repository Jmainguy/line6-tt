#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-out-completion.h"
int main(void) {
    for(unsigned fault=0;fault<12;++fault) {
        struct tt_submission_state sub={0};
        struct tt_submission_token in,out,resolved;
        struct tt_reader_events events={0};
        struct tt_completion_bindings bindings={0};
        struct tt_metadata_completion_status status={0};
        struct tt_metadata_takeover lease={.phase=TT_TAKEOVER_CUSTOM,.epoch=9};
        assert(tt_submission_reserve(&sub,1,9,1,&in));
        assert(tt_submission_arm(&sub,1,in,9));
        assert(tt_submission_complete(&sub,1,&in));
        assert(tt_submission_reserve(&sub,0,9,1,&out));
        assert(tt_submission_arm(&sub,0,out,9));
        const struct tt_submission_slot saved_in=sub.slot[1];
        struct tt_submission_token supplied=out;
        if(fault==1)++supplied.serial;
        if(fault==2)++supplied.epoch;
        if(fault==3)lease.phase=TT_TAKEOVER_DRAIN;
        if(fault==4)status.owner=in;
        if(fault==5)bindings.event_serial[0]=99;
        if(fault==6)sub.slot[0].phase=TT_SUBMISSION_PREPARED;
        if(fault==7)for(unsigned i=0;i<TT_EVENT_CAPACITY;++i)assert(tt_events_push(&events,9,1));
        uint32_t original=fault==8?0x8040:fault==9?0x18000:0x8000;
        int proof=fault==10?0:fault==11?2:1;
        int accepted=tt_metadata_out_completion_publish(&lease,&sub,&events,&bindings,
            &status,supplied,original,proof);
        assert(!memcmp(&saved_in,&sub.slot[1],sizeof saved_in));
        assert(lease.phase==(fault==3?TT_TAKEOVER_DRAIN:TT_TAKEOVER_CUSTOM));
        if(fault==0 || fault==8 || fault==9) {
            assert(accepted && sub.slot[0].phase==TT_SUBMISSION_DONE);
            struct tt_reader_event event;
            assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
            assert(event.code==2 && event.epoch==9);
            assert(tt_completion_resolve(&sub,&events,&bindings,&event,&resolved));
            assert(resolved.serial==out.serial && resolved.epoch==out.epoch);
            assert(tt_metadata_status_success(&status,resolved)==(fault==0));
            struct tt_reader_events saved_events=events;
            assert(!tt_metadata_out_completion_publish(&lease,&sub,&events,&bindings,
                &status,out,original,1));
            assert(!memcmp(&saved_events,&events,sizeof events));
        } else if(fault==7) {
            assert(!accepted && sub.failed && events.failed);
            assert(sub.slot[0].phase==TT_SUBMISSION_DONE && status.owner.serial==out.serial);
            assert(events.count==TT_EVENT_CAPACITY && !bindings.event_serial[0]);
        } else {
            assert(!accepted && !events.count && !sub.failed);
            assert(sub.slot[0].phase==(fault==6?TT_SUBMISSION_PREPARED:TT_SUBMISSION_ARMED));
        }
    }
}
