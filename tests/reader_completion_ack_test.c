#include <assert.h>
#include "tt-reader-completion-ack.h"
struct fixture {
    struct tt_submission_state sub;
    struct tt_reader_events events;
    struct tt_completion_bindings binding;
    struct tt_submission_token token;
    uint32_t bits;
    unsigned d,reads,writes;
    int read_ok,write_ok;
};
static uint32_t bit(unsigned d) { return 1u<<(16*d); }
static int read32(void *p,uintptr_t address,uint32_t *value) {
    struct fixture *f=p; assert(address==0x400061bc);
    ++f->reads; *value=f->bits; return f->read_ok;
}
static int write32(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p;
    assert(address==0x400061bc && value==bit(f->d));
    /* Publication and original transfer identity MUST precede acknowledgement. */
    assert(f->sub.slot[f->d].phase==TT_SUBMISSION_DONE);
    assert(f->binding.event_serial[f->d] && f->events.count==1);
    assert(f->events.queue[f->events.head].epoch==f->token.epoch);
    ++f->writes;
    if(f->write_ok) f->bits&=~value;
    return f->write_ok;
}
static const struct tt_completion_ack_ops ops={read32,write32,tt_completion_publish};
static struct fixture make(unsigned d) {
    struct fixture f={.d=d,.bits=bit(0)|bit(1)|4,.read_ok=1,.write_ok=1};
    assert(tt_submission_reserve(&f.sub,d,7,1,&f.token));
    assert(tt_submission_arm(&f.sub,d,f.token,7)); return f;
}
static enum tt_completion_ack_result run(struct fixture *f,int quiet) {
    return tt_completion_capture_pending(&f->sub,&f->events,&f->binding,
        f->d,f->token,quiet,&ops,f);
}
int main(void) {
    for(unsigned d=0;d<2;++d) {
        struct fixture f=make(d);
        assert(run(&f,0)==TT_COMPLETION_ACK_ERROR && !f.reads && !f.writes);
        assert(run(&f,1)==TT_COMPLETION_ACK_PUBLISHED);
        assert(f.reads==1 && f.writes==1 && f.bits==(bit(1-d)|4));
        assert(run(&f,1)==TT_COMPLETION_ACK_ERROR && f.reads==1 && f.writes==1);
        assert(f.sub.slot[d].token.serial==f.token.serial); /* no release */
        f=make(d); f.bits=bit(1-d);
        assert(run(&f,1)==TT_COMPLETION_ACK_NONE && !f.writes && !f.events.count);
        assert(f.sub.slot[d].phase==TT_SUBMISSION_ARMED);
        f=make(d); ++f.token.serial;
        assert(run(&f,1)==TT_COMPLETION_ACK_ERROR && !f.reads && !f.writes);
        f=make(d); f.read_ok=0;
        assert(run(&f,1)==TT_COMPLETION_ACK_ERROR && !f.writes);
        assert(f.sub.failed && f.events.failed);
        f=make(d); f.write_ok=0;
        assert(run(&f,1)==TT_COMPLETION_ACK_ERROR && f.writes==1);
        assert(f.sub.failed && f.events.failed && f.binding.event_serial[d]);
        assert(f.events.count==1 && f.sub.slot[d].phase==TT_SUBMISSION_DONE);
        assert(run(&f,1)==TT_COMPLETION_ACK_ERROR && f.writes==1);
        f=make(d);
        for(unsigned i=0;i<TT_EVENT_CAPACITY;++i) assert(tt_events_push(&f.events,8,1));
        assert(run(&f,1)==TT_COMPLETION_ACK_ERROR && !f.writes);
        assert(f.sub.failed && f.events.failed && f.events.count==TT_EVENT_CAPACITY);
    }
    return 0;
}
