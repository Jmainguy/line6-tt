#include <assert.h>
#include "tt-reader-event-pump.h"
struct fixture {
    struct tt_reader_events queue;
    uint32_t mask,epoch;
    unsigned signals,waits;
    int signal_ok,wait_ok,inject;
};
static uint32_t enter(void *p) {
    struct fixture *f=p; uint32_t old=f->mask; f->mask=1; return old;
}
static void leave(void *p,uint32_t mask) {
    struct fixture *f=p; assert(f->mask==1); f->mask=mask;
}
static uint32_t epoch(void *p) {
    struct fixture *f=p; assert(f->mask==1); return f->epoch;
}
static int signal_event(void *p) {
    struct fixture *f=p;
    assert(f->queue.count || f->queue.failed); /* publication before signal */
    ++f->signals; return f->signal_ok;
}
static const struct tt_event_pump_ops ops;
static int wait_event(void *p) {
    struct fixture *f=p; assert(!f->mask); ++f->waits;
    if (f->inject) { f->inject=0; assert(tt_event_post(&f->queue,2,&ops,f)); }
    return f->wait_ok;
}
static const struct tt_event_pump_ops ops={enter,leave,epoch,signal_event,wait_event};
static struct fixture fresh(void) {
    return (struct fixture){.epoch=7,.signal_ok=1,.wait_ok=1};
}
int main(void) {
    struct fixture f=fresh(); struct tt_reader_event out={99,99,99};
    f.inject=1;
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_RETRY);
    assert(!out.serial && f.queue.count==1 && f.waits==1);
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_DISPATCH);
    assert(out.code==2 && out.epoch==7 && f.waits==1);
    uint32_t serial=out.serial;
    assert(tt_event_post(&f.queue,3,&ops,&f));
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_PENDING);
    assert(out.serial==serial && out.epoch==7 && out.code==2 && f.waits==1);
    ++f.epoch; /* reset while the original claim is still outstanding */
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_PENDING);
    assert(out.serial==serial && out.epoch==7 && out.code==2);
    assert(tt_events_retire(&f.queue,&out)); /* fixture single-threaded */
    assert(!out.serial && !out.epoch && !out.code);
    ++f.epoch;
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_STALE);
    assert(out.epoch==7 && f.queue.active.serial==out.serial);
    assert(tt_events_retire(&f.queue,&out));
    out=(struct tt_reader_event){99,99,99};
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_RETRY);
    assert(!out.serial && !out.code); /* stale signal cannot yield old event */
    f=fresh(); f.mask=1;
    assert(tt_event_post(&f.queue,1,&ops,&f)); /* nested IRQ-side publish */
    assert(f.mask==1);
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_ERROR);
    assert(f.mask==1 && !f.waits && f.queue.failed);
    f=fresh();
    for (unsigned i=0;i<8;++i) assert(tt_event_post(&f.queue,2,&ops,&f));
    assert(!tt_event_post(&f.queue,3,&ops,&f));
    assert(f.signals==9 && f.queue.failed);
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_ERROR && !f.waits);
    f=fresh(); f.signal_ok=0;
    assert(!tt_event_post(&f.queue,1,&ops,&f) && f.queue.failed);
    f=fresh(); f.wait_ok=0;
    assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_ERROR && f.queue.failed);
    assert(!tt_event_post(0,1,&ops,&f));
    assert(!tt_event_post(&f.queue,1,0,&f));
    assert(tt_event_next_step(&f.queue,0,&ops,&f)==TT_EVENT_ERROR);
    /* Queue failure and bad execution masks must not destroy the private
     * record either. Failure remains terminal, not permission to retire. */
    for(unsigned cause=0;cause<2;++cause) {
        f=fresh();
        assert(tt_event_post(&f.queue,2,&ops,&f));
        assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_DISPATCH);
        struct tt_reader_event saved=out;
        if(cause==0) f.queue.failed=1; else f.mask=1;
        assert(tt_event_next_step(&f.queue,&out,&ops,&f)==TT_EVENT_ERROR);
        assert(out.serial==saved.serial && out.epoch==saved.epoch && out.code==saved.code);
        assert(!f.waits && f.queue.failed);
    }
    return 0;
}
