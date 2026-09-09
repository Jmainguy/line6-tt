#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-cancel-finish.h"
int main(void) {
    for(unsigned fault=0;fault<7;++fault) {
        struct tt_submission_state sub={0};
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_metadata_prime_observer observer={0};
        struct tt_owned_flush attempt={0};
        struct tt_metadata_completion_status original={0};
        struct tt_metadata_publication pub={9,0};
        for(unsigned cycle=0;cycle<3;++cycle) {
            uint32_t epoch=9+cycle;
            pub.generation=epoch;
            struct tt_submission_token token;
            assert(tt_submission_reserve(&sub,1,epoch,1,&token));
            assert(token.serial==cycle+1);
            assert(tt_submission_arm(&sub,1,token,epoch));
            assert(tt_metadata_prime_observer_begin(&observer,&sub,token,100,10,4));
            if(fault!=1) assert(tt_metadata_status_capture(&original,&sub,token,0x8040,1));
            assert(tt_completion_publish(&sub,&events,&binding,1));
            struct tt_reader_event event;
            assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
            assert(tt_owned_flush_begin(&attempt,&sub,1,token,epoch,100,10,4));
            /* Fixture establishes completed flush and exclusion; production
             * must obtain these from controller/lifecycle integration. */
            attempt.flush.issued=1;attempt.flush.result=TT_FLUSH_DONE;
            assert(tt_events_push(&events,epoch+1,1));
            struct tt_reader_event queued=events.queue[(events.head+events.count-1)&7];
            if(fault==2) ++original.owner.serial;
            if(fault==3) ++original.owner.epoch;
            if(fault==4) original=(struct tt_metadata_completion_status){.original=0x8000};
            struct tt_owned_flush old_attempt=attempt;
            struct tt_metadata_prime_observer old_observer=observer;
            struct tt_metadata_completion_status old_original=original;
            uint32_t event_serial=events.serial;
            int ok=tt_metadata_cancel_finish(TT_USB_CONTEXT,TT_FLUSH_DONE,event.serial,
                event.epoch,&pub,&observer,&sub,&events,&binding,&attempt,&original,
                epoch,fault==5?0:fault==6?2:1);
            assert(ok==(fault<2));
            assert(events.serial==event_serial && sub.serial==cycle+1 && pub.generation==epoch);
            assert(events.count==1 && !memcmp(&events.queue[events.head],&queued,sizeof queued));
            if(!ok) {
                assert(!memcmp(&attempt,&old_attempt,sizeof attempt));
                assert(!memcmp(&observer,&old_observer,sizeof observer));
                assert(!memcmp(&original,&old_original,sizeof original));
                assert(sub.slot[1].phase==TT_SUBMISSION_DONE && binding.event_serial[1]==event.serial);
                break;
            }
            assert(!memcmp(&attempt,&(struct tt_owned_flush){0},sizeof attempt));
            assert(!memcmp(&observer,&(struct tt_metadata_prime_observer){0},sizeof observer));
            assert(!memcmp(&original,&(struct tt_metadata_completion_status){0},sizeof original));
            assert(sub.slot[1].phase==TT_SUBMISSION_IDLE && !binding.event_serial[1]);
            assert(!tt_metadata_cancel_finish(TT_USB_CONTEXT,TT_FLUSH_DONE,event.serial,
                event.epoch,&pub,&observer,&sub,&events,&binding,&attempt,&original,epoch,1));
            assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
            assert(event.serial==queued.serial && event.code==1);
            assert(tt_events_retire(&events,&event));
        }
    }
    return 0;
}
