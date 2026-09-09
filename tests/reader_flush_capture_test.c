#include <assert.h>
#include <string.h>
#include "tt-reader-flush-capture.h"
struct fixture {
    struct tt_owned_flush attempt;
    struct tt_submission_state sub;
    struct tt_reader_events events;
    struct tt_completion_bindings binding;
    struct tt_submission_token token,other;
    unsigned d,flush_writes,ack_reads,ack_writes;
    uint32_t bits,tick;
    int write_ok;
};
static uint32_t bit(unsigned d) { return 1u<<(16*d); }
static uint32_t flush_read(void *p,uintptr_t address) {
    (void)p;
    assert(address==0x400061b4 || address==0x400061b8 || address==0x400061b0);
    return 0;
}
static int flush_write(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p;
    assert(address==0x400061b4 && value==bit(f->d));
    ++f->flush_writes; return 1;
}
static uint32_t tick(void *p) { return ((struct fixture *)p)->tick; }
static int ack_read(void *p,uintptr_t address,uint32_t *out) {
    struct fixture *f=p;
    assert(address==0x400061bc); ++f->ack_reads; *out=f->bits; return 1;
}
static int ack_write(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p;
    assert(address==0x400061bc && value==bit(f->d));
    assert(f->sub.slot[f->d].phase==TT_SUBMISSION_DONE);
    assert(f->binding.event_serial[f->d]);
    ++f->ack_writes;
    if(f->write_ok) f->bits&=~value;
    return f->write_ok;
}
static const struct tt_cancel_io flush_io={flush_read,flush_write,tick};
static const struct tt_completion_ack_ops ack_io={ack_read,ack_write,tt_completion_publish};
static struct fixture make(unsigned d) {
    struct fixture f={.d=d,.bits=bit(0)|bit(1),.write_ok=1};
    assert(tt_submission_reserve(&f.sub,d,7,1,&f.token));
    assert(tt_submission_arm(&f.sub,d,f.token,7));
    assert(tt_submission_reserve(&f.sub,1-d,7,1,&f.other));
    assert(tt_submission_arm(&f.sub,1-d,f.other,7));
    assert(tt_owned_flush_begin(&f.attempt,&f.sub,d,f.token,8,0,10,2));
    return f;
}
static void finish_flush(struct fixture *f) {
    assert(tt_owned_flush_step(&f->attempt,&f->sub,8,&flush_io,f)==TT_FLUSH_PENDING);
    assert(tt_owned_flush_step(&f->attempt,&f->sub,8,&flush_io,f)==TT_FLUSH_DONE);
    assert(!f->attempt.flush.remaining && f->flush_writes==1);
}
static enum tt_completion_ack_result capture(struct fixture *f,uint32_t epoch,int quiet) {
    return tt_owned_flush_capture(&f->attempt,&f->sub,&f->events,&f->binding,
                                  epoch,f->tick,quiet,&ack_io,f);
}
int main(void) {
    for(unsigned d=0;d<2;++d) {
        struct fixture f=make(d);
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        finish_flush(&f);
        /* No conversion of flush DONE into quiescence authorization. */
        assert(capture(&f,8,0)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        assert(capture(&f,9,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        f.tick=10;
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        f.tick=9;
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_PUBLISHED);
        assert(f.ack_reads==1 && f.ack_writes==1 && f.bits==bit(1-d));
        assert(f.sub.slot[d].token.serial==f.token.serial);
        assert(f.sub.slot[1-d].token.serial==f.other.serial);
        struct tt_reader_event event={0};
        struct tt_submission_token resolved;
        assert(tt_events_claim(&f.events,&event)==TT_EVENT_TAKEN);
        assert(event.epoch==7 && event.code==2+d);
        assert(tt_completion_resolve(&f.sub,&f.events,&f.binding,&event,&resolved));
        assert(resolved.serial==f.token.serial);
        assert(!tt_completion_retire(&f.sub,&f.events,&f.binding,&event,0));
        /* Independent final quiescence/pending-bit proof is a fixture input. */
        assert(tt_completion_retire(&f.sub,&f.events,&f.binding,&event,1));
        assert(!f.binding.event_serial[d] && f.sub.slot[d].phase==TT_SUBMISSION_IDLE);
        struct tt_submission_token replacement;
        assert(tt_submission_reserve(&f.sub,d,8,1,&replacement));
        assert(tt_submission_arm(&f.sub,d,replacement,8));
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && f.ack_reads==1);
        assert(f.sub.slot[d].token.serial==replacement.serial);

        f=make(d); finish_flush(&f); f.bits=bit(1-d);
        struct tt_submission_state saved=f.sub;
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_NONE && !f.ack_writes);
        assert(!memcmp(&saved,&f.sub,sizeof saved)); /* NONE is not release */

        f=make(d); finish_flush(&f);
        f.attempt.flush.issued=0;
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        f.attempt.flush.issued=1;
        f.attempt.flush.result=TT_FLUSH_FAILED;
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        f.attempt.flush.result=TT_FLUSH_DONE;
        f.attempt.flush.started=UINT32_MAX-4;
        f.tick=5; /* elapsed ten across tick wrap: expired */
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
        f.tick=4; /* elapsed nine across tick wrap: still valid */
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_PUBLISHED);

        f=make(d); finish_flush(&f); f.write_ok=0;
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR);
        assert(f.sub.failed && f.events.failed && f.binding.event_serial[d]);
        assert(f.events.count==1 && f.sub.slot[d].phase==TT_SUBMISSION_DONE);
        assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && f.ack_reads==1);

        for(unsigned claimed=0;claimed<2;++claimed) {
            f=make(d);
            assert(tt_owned_flush_step(&f.attempt,&f.sub,8,&flush_io,&f)==TT_FLUSH_PENDING);
            assert(tt_completion_publish(&f.sub,&f.events,&f.binding,d));
            if(claimed) assert(tt_events_claim(&f.events,&event)==TT_EVENT_TAKEN);
            assert(tt_owned_flush_step(&f.attempt,&f.sub,8,&flush_io,&f)==TT_FLUSH_DONE);
            struct tt_reader_events saved_events=f.events;
            assert(capture(&f,8,1)==TT_COMPLETION_ACK_ERROR && !f.ack_reads);
            assert(!memcmp(&saved_events,&f.events,sizeof saved_events));
            assert(f.sub.slot[d].phase==TT_SUBMISSION_DONE && f.binding.event_serial[d]);
        }
    }
    return 0;
}
