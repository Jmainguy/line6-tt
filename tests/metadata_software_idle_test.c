#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-software-idle.h"
int main(void) {
    for(unsigned head=0;head<8;++head) for(unsigned count=0;count<=8;++count) {
        struct tt_submission_state sub={0};struct tt_reader_events events={.head=head};
        struct tt_completion_bindings binding={0};
        for(unsigned i=0;i<count;++i) assert(tt_events_push(&events,9,2));
        struct tt_reader_events original=events;
        assert(tt_metadata_software_idle(&sub,&events,&binding));
        assert(!memcmp(&events,&original,sizeof events));
        for(unsigned i=0;i<count;++i) {
            unsigned index=(head+i)&7u;
            events.queue[index].code=3;
            assert(!tt_metadata_software_idle(&sub,&events,&binding));
            events=original;
            events.queue[index].serial=0;
            assert(!tt_metadata_software_idle(&sub,&events,&binding));
            events=original;
            events.queue[index].epoch=UINT32_MAX;
            assert(!tt_metadata_software_idle(&sub,&events,&binding));
            events=original;
        }
        if(count) {
            struct tt_reader_event claimed;
            assert(tt_events_claim(&events,&claimed)==TT_EVENT_TAKEN);
            assert(tt_metadata_software_idle(&sub,&events,&binding));
            events.active.code=3;
            assert(!tt_metadata_software_idle(&sub,&events,&binding));
        }
    }
    struct tt_submission_state sub={0};struct tt_reader_events events={0};
    struct tt_completion_bindings binding={0};struct tt_submission_token token;
    assert(tt_submission_reserve(&sub,0,9,1,&token)); /* unrelated OUT owner */
    assert(tt_metadata_software_idle(&sub,&events,&binding));
    binding.event_serial[0]=7;
    assert(tt_metadata_software_idle(&sub,&events,&binding));
    binding.event_serial[1]=7;
    assert(!tt_metadata_software_idle(&sub,&events,&binding));binding.event_serial[1]=0;
    assert(tt_submission_reserve(&sub,1,9,1,&token));
    assert(!tt_metadata_software_idle(&sub,&events,&binding));
    assert(tt_submission_arm(&sub,1,token,9));
    assert(!tt_metadata_software_idle(&sub,&events,&binding));
    assert(tt_submission_complete(&sub,1,&token));
    assert(!tt_metadata_software_idle(&sub,&events,&binding));
    assert(tt_submission_release(&sub,1,token,1));
    assert(tt_metadata_software_idle(&sub,&events,&binding));
    events.active.code=1;
    assert(!tt_metadata_software_idle(&sub,&events,&binding));events.active.code=0;
    events.count=9;
    assert(!tt_metadata_software_idle(&sub,&events,&binding));assert(events.failed);
    assert(!tt_metadata_software_idle(0,&events,&binding));
    assert(!tt_metadata_software_idle(&sub,0,&binding));
    assert(!tt_metadata_software_idle(&sub,&events,0));
    return 0;
}
