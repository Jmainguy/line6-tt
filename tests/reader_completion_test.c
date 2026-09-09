#include <assert.h>
#include <string.h>
#include "tt-reader-completion.h"
_Static_assert(sizeof(struct tt_completion_bindings)==8,"binding size");
int main(void) {
    for(unsigned d=0;d<2;++d) {
        struct tt_submission_state sub={0};
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_submission_token token,other,resolved;
        struct tt_reader_event event;
        assert(tt_submission_reserve(&sub,d,7,1,&token));
        assert(tt_submission_arm(&sub,d,token,7));
        assert(tt_submission_reserve(&sub,1-d,7,1,&other));
        assert(tt_submission_arm(&sub,1-d,other,7));
        /* A newer SETUP is queued before old transfer completion. */
        assert(tt_events_push(&events,8,1));
        assert(tt_completion_publish(&sub,&events,&binding,d));
        assert(tt_completion_publish(&sub,&events,&binding,1-d));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(!tt_completion_resolve(&sub,&events,&binding,&event,&resolved));
        assert(tt_events_retire(&events,&event));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(event.code==2+d && event.epoch==7);
        assert(!tt_events_current(&events,event.serial,8));
        assert(tt_completion_resolve(&sub,&events,&binding,&event,&resolved));
        assert(resolved.serial==token.serial && resolved.epoch==7);
        struct tt_reader_event old=event,wrong=event;
        ++wrong.serial;
        assert(!tt_completion_resolve(&sub,&events,&binding,&wrong,&resolved));
        assert(!tt_completion_retire(&sub,&events,&binding,&event,0));
        assert(tt_completion_retire(&sub,&events,&binding,&event,1));
        assert(!event.serial && !binding.event_serial[d]);
        assert(binding.event_serial[1-d] && events.count==1);
        assert(sub.slot[1-d].token.serial==other.serial);
        assert(!tt_completion_retire(&sub,&events,&binding,&old,1));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        assert(tt_completion_retire(&sub,&events,&binding,&event,1));
        /* Overflow must retain submission ownership and fail both domains. */
        assert(tt_submission_reserve(&sub,d,8,1,&token));
        assert(tt_submission_arm(&sub,d,token,8));
        for(unsigned i=0;i<8;++i) assert(tt_events_push(&events,8,1));
        struct tt_reader_events before=events;
        assert(!tt_completion_publish(&sub,&events,&binding,d));
        assert(sub.failed && events.failed && !binding.event_serial[d]);
        assert(sub.slot[d].phase==TT_SUBMISSION_DONE);
        assert(sub.slot[d].token.serial==token.serial);
        assert(!memcmp(before.queue,events.queue,sizeof(events.queue)));
    }
    return 0;
}
