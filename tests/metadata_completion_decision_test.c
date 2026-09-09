#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-completion-decision.h"
int main(void) {
    for(unsigned mode=0;mode<5;++mode) for(unsigned fault=0;fault<28;++fault) {
        struct tt_metadata_publication pub={9,0};
        struct tt_setup_epoch epoch={9};
        struct tt_setup_capture capture={9,0x002a69c0,20u<<16};
        struct tt_submission_state sub={0};
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_reader_event event={0};
        struct tt_submission_token token;
        assert(tt_submission_reserve(&sub,1,9,1,&token));
        assert(tt_submission_arm(&sub,1,token,9));
        struct tt_metadata_completion_status status={0};
        assert(tt_metadata_status_capture(&status,&sub,token,0x8000,1));
        assert(tt_completion_publish(&sub,&events,&binding,1));
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        struct tt_metadata_prime_observer obs={.owner=token,.result=mode};
        struct tt_metadata_task_fields fields={TT_USB_EP0_IN_BUFFER+20u,0};
        uint32_t setup0=0x002a69c0,setup1=20u<<16,pending=0,phase=3;
        uintptr_t ctx=TT_USB_CONTEXT;
        if(fault==1) ++ctx;
        if(fault==2) phase=1;
        if(fault==3) setup0^=0x80;
        if(fault==4) setup1=0;
        if(fault==5) pub.armed=1;
        if(fault==6) ++epoch.current;
        if(fault==7) pending=1;
        if(fault==8) ++capture.generation;
        if(fault==9) --fields.cursor;
        if(fault==10) fields.remaining=20;
        if(fault==11) ++obs.owner.serial;
        if(fault==12) ++obs.owner.epoch;
        if(fault==13) event.code=2;
        if(fault==14) ++event.serial;
        if(fault==15) ++binding.event_serial[1];
        if(fault==16) events.active.serial=0;
        if(fault==17) sub.slot[1].phase=TT_SUBMISSION_ARMED;
        if(fault==18) ++pub.generation;
        if(fault==19) { ++sub.slot[1].token.serial; ++sub.serial; }
        if(fault==20) status.owner.serial=0;
        if(fault==21) ++status.owner.serial;
        if(fault==22) ++status.owner.epoch;
        if(fault==23) status.original|=0x80;
        if(fault==24) status.original|=0x40;
        if(fault==25) status.original|=0x20;
        if(fault==26) status.original|=8;
        if(fault==27) status.original|=0x10000;
        struct tt_submission_state before_sub=sub;
        struct tt_reader_events before_events=events;
        struct tt_completion_bindings before_binding=binding;
        enum tt_metadata_completion_decision want=!fault && mode<=TT_META_PRIME_COMPLETION ?
            TT_META_COMPLETION_COMPLETE:TT_META_COMPLETION_CANCEL;
        for(unsigned repeat=0;repeat<2;++repeat)
            assert(tt_metadata_completion_decide(ctx,setup0,setup1,phase,&pub,&capture,
                &epoch,pending,&sub,&events,&binding,&event,&obs,&fields,&status)==want);
        assert(!memcmp(&sub,&before_sub,sizeof sub));
        assert(!memcmp(&events,&before_events,sizeof events));
        assert(!memcmp(&binding,&before_binding,sizeof binding));
        if(want==TT_META_COMPLETION_COMPLETE) {
            assert(tt_completion_retire(&sub,&events,&binding,&event,1));
            assert(tt_metadata_completion_decide(ctx,setup0,setup1,phase,&pub,&capture,
                &epoch,pending,&sub,&events,&binding,&event,&obs,&fields,&status)==TT_META_COMPLETION_CANCEL);
        }
    }
    assert(tt_metadata_completion_decide(0,0x002a68c0,0,3,0,0,0,0,0,0,0,0,0,0,0)==TT_META_COMPLETION_LEGACY);
    assert(tt_metadata_completion_decide(TT_USB_CONTEXT,0x002a69c0,20u<<16,3,
        0,0,0,0,0,0,0,0,0,0,0)==TT_META_COMPLETION_CANCEL);
    return 0;
}
