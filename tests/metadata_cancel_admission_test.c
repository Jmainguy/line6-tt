#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-cancel-admission.h"
int main(void) {
    for(unsigned fault=0;fault<13;++fault) for(unsigned newer=0;newer<2;++newer) {
        struct tt_metadata_publication pub={9,0};
        struct tt_submission_state sub={0};
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_reader_event event;
        struct tt_submission_token token;
        struct tt_owned_flush attempt={0},empty={0};
        assert(tt_submission_reserve(&sub,1,9,1,&token));
        assert(tt_submission_arm(&sub,1,token,9));
        assert(tt_completion_publish(&sub,&events,&binding,1));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        struct tt_metadata_prime_observer obs={.owner=token};
        uint32_t serial=event.serial,epoch=event.epoch,current=9+newer;
        uint32_t reason=2,timeout=20,steps=4;uintptr_t context=TT_USB_CONTEXT;
        if(fault==1) ++serial;
        if(fault==2) ++epoch;
        if(fault==3) ++events.active.serial; /* replacement after handoff */
        if(fault==4) binding.event_serial[1]=0;
        if(fault==5) ++obs.owner.serial;
        if(fault==6) ++pub.generation;
        if(fault==7) pub.armed=1;
        if(fault==8) current=8;
        if(fault==9) reason=1;
        if(fault==10) ++context;
        if(fault==11) timeout=0;
        if(fault==12) steps=0;
        struct tt_submission_state sub_before=sub;
        struct tt_reader_events events_before=events;
        int ok=tt_metadata_cancel_begin(context,reason,serial,epoch,&pub,&obs,
            &sub,&events,&binding,&attempt,current,100,timeout,steps);
        assert(ok==!fault);
        assert(!memcmp(&sub,&sub_before,sizeof sub));
        assert(!memcmp(&events,&events_before,sizeof events));
        if(ok) {
            assert(attempt.owner.serial==token.serial && attempt.owner.epoch==9);
            assert(attempt.flush.epoch==current && attempt.flush.remaining==4);
            struct tt_owned_flush before=attempt;
            assert(!tt_metadata_cancel_begin(context,reason,serial,epoch,&pub,&obs,
                &sub,&events,&binding,&attempt,current,101,timeout,steps));
            assert(!memcmp(&attempt,&before,sizeof attempt));
        } else assert(!memcmp(&attempt,&empty,sizeof attempt));
    }
    return 0;
}
