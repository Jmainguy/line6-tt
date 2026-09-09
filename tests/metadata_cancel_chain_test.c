/* Compose production policy helpers with a deterministic controller model.
 * The model owns all descriptor users and attribution: not live proof. */
#define main metadata_transmit_regressions
#include "metadata_transmit_test.c"
#undef main
#include "../firmware/tt-metadata-cancel-admission.h"
#include "../firmware/tt-reader-completion-ack.h"
#include "../firmware/tt-metadata-cancel-retire.h"
struct hardware {
    uint32_t complete,flush,prime,active,tick;
    unsigned writes,reads,acks,fail_write;
    struct tt_submission_state *sub;
};
static uint32_t read_hw(void *p,uintptr_t a) {
    struct hardware *h=p;++h->reads;
    if(a==0x400061b4) return h->flush;
    if(a==0x400061b0) return h->prime;
    if(a==0x400061b8) return h->active;
    assert(0);return 0;
}
static int write_hw(void *p,uintptr_t a,uint32_t v) {
    struct hardware *h=p;assert(a==0x400061b4 && v==0x10000);
    ++h->writes;h->flush=v;return !h->fail_write;
}
static uint32_t clock_hw(void *p) {return ((struct hardware *)p)->tick;}
static int read_ack(void *p,uintptr_t a,uint32_t *v) {
    struct hardware *h=p;assert(a==0x400061bc);*v=h->complete;return 1;
}
static int write_ack(void *p,uintptr_t a,uint32_t v) {
    struct hardware *h=p;assert(a==0x400061bc && v==0x10000);
    assert(h->sub->slot[1].phase==TT_SUBMISSION_DONE);
    h->complete&=~v;++h->acks;return 1;
}
int main(void) {
    assert(metadata_transmit_regressions()==0);
    for(unsigned fault=0;fault<24;++fault) {
        struct tt_metadata_publication pub={9,1};
        struct tt_setup_epoch epoch={9};
        struct tt_setup_capture capture={9,0x002a69c0,20u<<16};
        struct tt_submission_state sub={0};
        struct tt_metadata_prime_observer observer={0};
        struct fixture tx={.qh_token=0x5a5a5a5a};
        int result=tt_metadata_transmit_start(&pub,&capture,&epoch,&sub,&observer,1,10,2,&io,&tx);
        assert(result==TT_META_TX_ACTIVE && tx.writes==11);
        struct tt_metadata_task_fields fields={TT_USB_EP0_IN_BUFFER,20};
        assert(tt_metadata_task_account(TT_USB_CONTEXT,0x002a69c0,20u<<16,&pub,
            &capture,&epoch,0,&sub,&observer,result,&fields)==TT_META_TASK_SUBMITTED);
        struct tt_reader_events events={0};
        struct tt_completion_bindings binding={0};
        struct tt_reader_event event;
        struct tt_metadata_completion_status original={0};
        assert(tt_metadata_status_capture(&original,&sub,observer.owner,0x8000,1));
        /* Simulated completed descriptor, no other writer/re-prime, exact
         * attribution to the submitted token. Preserve OUT pending bit. */
        struct hardware h={.complete=0x10001,.tick=101,.sub=&sub};
        const struct tt_completion_ack_ops ack={read_ack,write_ack,tt_completion_publish};
        assert(tt_completion_capture_pending(&sub,&events,&binding,1,
            observer.owner,1,&ack,&h)==TT_COMPLETION_ACK_PUBLISHED);
        assert(h.complete==1 && h.acks==1);
        assert(tt_events_claim(&events,&event)==TT_EVENT_TAKEN);
        ++epoch.current; /* SETUP change: keep old completion for cleanup */
        assert(tt_metadata_completion_decide(TT_USB_CONTEXT,0x002a69c0,20u<<16,3,
            &pub,&capture,&epoch,0,&sub,&events,&binding,&event,&observer,&fields,&original)==TT_META_COMPLETION_CANCEL);
        uint32_t saved_serial=event.serial,saved_epoch=event.epoch;
        if(fault==4) ++events.active.serial;
        struct tt_owned_flush attempt={0};
        int admitted=tt_metadata_cancel_begin(TT_USB_CONTEXT,2,saved_serial,saved_epoch,
            &pub,&observer,&sub,&events,&binding,&attempt,epoch.current,h.tick,10,4);
        if(fault==4) {
            assert(!admitted && !h.writes && !h.reads);
            assert(sub.slot[1].phase==TT_SUBMISSION_DONE && binding.event_serial[1]);
            continue;
        }
        assert(admitted);
        const struct tt_cancel_io flush_io={read_hw,write_hw,clock_hw};
        if(fault==2) h.fail_write=1;
        if(fault==3) h.tick=111;
        if(fault==5) ++epoch.current;
        enum tt_flush_result status=TT_FLUSH_PENDING;
        unsigned turns=0;
        while(status==TT_FLUSH_PENDING && turns<5) {
            if(turns && fault!=1) h.flush=0; /* controller finishes the flush */
            status=tt_owned_flush_step(&attempt,&sub,epoch.current,&flush_io,&h);
            ++turns;
        }
        assert(turns<=5 && status!=TT_FLUSH_PENDING);
        if(fault==1 || fault==2 || fault==3 || fault==5) {
            assert(status==TT_FLUSH_FAILED);
            assert(sub.slot[1].phase==TT_SUBMISSION_DONE && binding.event_serial[1]);
            assert(event.serial==saved_serial && events.active.serial==saved_serial);
            continue;
        }
        assert(status==TT_FLUSH_DONE && h.writes==1);
        if(fault==6) h.prime=0x10000; /* later controller activity vetoes reuse */
        if(fault==7) ++events.active.serial; /* DONE cannot retire a replacement */
        if(fault==8) ++attempt.owner.serial;
        if(fault==9) ++attempt.owner.epoch;
        if(fault==10) ++epoch.current;
        if(fault==11) attempt.flush.issued=0;
        if(fault==12) attempt.flush.result=TT_FLUSH_PENDING;
        if(fault==13) pub.armed=1;
        if(fault==14) ++observer.owner.serial;
        int quiescent=!(h.flush || h.prime || h.active || (h.complete&0x10000));
        if(fault==15) quiescent=2; /* truthy is not the exact permission value */
        if(fault==16) ++saved_serial;
        if(fault==17) attempt.flush.direction=0;
        if(fault==18) attempt.flush.timeout=0;
        if(fault==19) ++pub.generation;
        if(fault==20) binding.event_serial[1]=0;
        if(fault==21) status=TT_FLUSH_FAILED;
        if(fault==22) h.complete|=0x10000,quiescent=0;
        struct tt_owned_flush saved_attempt=attempt;
        assert(tt_metadata_cancel_retire(TT_USB_CONTEXT+(fault==23),status,saved_serial,saved_epoch,
            &pub,&observer,&sub,&events,&binding,&attempt,epoch.current,quiescent)==(fault==0));
        assert(!memcmp(&attempt,&saved_attempt,sizeof(attempt)));
        if(!fault) {
            assert(sub.slot[1].phase==TT_SUBMISSION_IDLE && !binding.event_serial[1]);
            assert(!events.active.serial);
            assert(!tt_metadata_cancel_retire(TT_USB_CONTEXT,status,saved_serial,saved_epoch,
                &pub,&observer,&sub,&events,&binding,&attempt,epoch.current,quiescent));
            assert(!tt_metadata_cancel_begin(TT_USB_CONTEXT,2,saved_serial,saved_epoch,
                &pub,&observer,&sub,&events,&binding,&attempt,epoch.current,h.tick,10,4));
        } else assert(sub.slot[1].phase==TT_SUBMISSION_DONE &&
                      (binding.event_serial[1] || fault==20));
        assert(h.complete==(fault==22?0x10001u:1u) && h.acks==1 && tx.writes==11);
    }
    return 0;
}
