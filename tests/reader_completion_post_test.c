#include <assert.h>
#include "tt-reader-completion-post.h"
struct fixture {
    struct tt_submission_state sub;
    struct tt_reader_events events;
    struct tt_completion_bindings bindings;
    unsigned mask,expected_mask,signals,epoch_reads;
    int signal_ok,nest;
};
static uint32_t enter(void *p) {
    struct fixture *f=p; unsigned old=f->mask; f->mask=1; return old;
}
static void leave(void *p,uint32_t mask) {
    struct fixture *f=p; assert(f->mask==1); f->mask=mask;
}
static uint32_t epoch(void *p) {
    struct fixture *f=p; ++f->epoch_reads; return 99;
}
static const struct tt_event_pump_ops ops;
static int signal_event(void *p) {
    struct fixture *f=p;
    assert(f->mask==f->expected_mask);
    ++f->signals;
    if(!f->events.failed) {
        assert(f->events.count && f->bindings.event_serial[0]);
        assert(f->sub.slot[0].phase==TT_SUBMISSION_DONE);
    }
    if(f->nest) {
        f->nest=0;
        assert(tt_completion_post(&f->sub,&f->events,&f->bindings,1,&ops,f));
    }
    return f->signal_ok;
}
static int wait_event(void *unused) { (void)unused; assert(0); return 0; }
static const struct tt_event_pump_ops ops={enter,leave,epoch,signal_event,wait_event};
static struct fixture fresh(unsigned mask) {
    struct fixture f={.mask=mask,.expected_mask=mask,.signal_ok=1};
    for(unsigned d=0;d<2;++d) {
        struct tt_submission_token token;
        assert(tt_submission_reserve(&f.sub,d,7,1,&token));
        assert(tt_submission_arm(&f.sub,d,token,7));
    }
    return f;
}
int main(void) {
    for(unsigned mask=0;mask<2;++mask) {
        struct fixture f=fresh(mask); f.nest=1;
        assert(tt_completion_post(&f.sub,&f.events,&f.bindings,0,&ops,&f));
        assert(f.signals==2 && f.events.count==2 && f.mask==mask && !f.epoch_reads);
        assert(f.events.queue[0].epoch==7 && f.events.queue[1].epoch==7);
        assert(f.bindings.event_serial[0]!=f.bindings.event_serial[1]);
        assert(!tt_completion_post(&f.sub,&f.events,&f.bindings,0,&ops,&f));
        assert(f.signals==3 && f.events.failed && f.sub.failed && f.events.count==2);
        f=fresh(mask); f.signal_ok=0;
        assert(!tt_completion_post(&f.sub,&f.events,&f.bindings,0,&ops,&f));
        assert(f.events.failed && f.sub.failed && f.mask==mask && f.signals==1);
        assert(f.events.count==1 && f.bindings.event_serial[0]);
        f=fresh(mask);
        for(unsigned i=0;i<8;++i) assert(tt_events_push(&f.events,8,1));
        assert(!tt_completion_post(&f.sub,&f.events,&f.bindings,0,&ops,&f));
        assert(f.signals==1 && f.events.count==8 && f.sub.failed && f.events.failed);
        assert(f.mask==mask && !f.epoch_reads);
        f=fresh(mask);
        assert(!tt_completion_post(&f.sub,&f.events,&f.bindings,2,&ops,&f));
        assert(!tt_completion_post(&f.sub,&f.events,&f.bindings,0,0,&f));
        assert(!f.signals && !f.events.count && f.mask==mask);
    }
    return 0;
}
