#include <assert.h>
#include <string.h>
#include "tt-reader-cancel-task.h"
struct fixture {
    uint32_t mask,generation,tick,flags[3];
    unsigned reads,writes,sleeps,enters,leaves;
    int sleep_ok,replace,write_ok;
};
static uint32_t enter(void *p) {
    struct fixture *f=p; uint32_t old=f->mask;
    f->mask=1; ++f->enters; return old;
}
static void leave(void *p,uint32_t mask) {
    struct fixture *f=p; assert(f->mask==1); f->mask=mask; ++f->leaves;
}
static uint32_t generation(void *p) {
    struct fixture *f=p; assert(f->mask==1); return f->generation;
}
static uint32_t now(void *p) {
    struct fixture *f=p; assert(f->mask==1); return f->tick;
}
static uint32_t read32(void *p,uintptr_t address) {
    struct fixture *f=p; assert(f->mask==1);
    assert(address==0x400061b0u+4*(f->reads%3));
    return f->flags[f->reads++%3];
}
static int write32(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p; assert(f->mask==1);
    assert(address==0x400061b4u && value==1); ++f->writes;
    return f->write_ok;
}
static int sleep_tick(void *p,uint32_t argument) {
    struct fixture *f=p; assert(f->mask==0 && argument==1);
    assert(f->enters==f->leaves); ++f->sleeps;
    if (f->replace) ++f->generation;
    return f->sleep_ok;
}
static const struct tt_cancel_task_ops ops={
    enter,leave,generation,sleep_tick,{read32,write32,now}
};
static void init(struct fixture *f,struct tt_reader_cancel_timed *s) {
    memset(f,0,sizeof(*f)); f->generation=7; f->sleep_ok=f->write_ok=1;
    tt_cancel_begin_timed(s,7,3,0,10);
}
int main(void) {
    struct fixture f; struct tt_reader_cancel_timed s;
    for (unsigned bits=0;bits<8;++bits) {
        init(&f,&s);
        for (unsigned i=0;i<3;++i) f.flags[i]=(bits>>i)&1;
        assert(tt_cancel_task_step(&s,&ops,&f)==
               (bits?TT_CANCEL_TASK_PENDING:TT_CANCEL_TASK_READY));
        assert(f.reads==3 && f.sleeps==(bits!=0));
        assert(f.writes==(bits==4) && f.mask==0);
    }
    init(&f,&s); f.mask=1;
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(f.mask==1 && !f.reads && !f.sleeps && f.leaves==1);
    init(&f,&s); f.flags[2]=1; f.replace=1;
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_PENDING);
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(f.reads==3 && f.writes==1 && f.sleeps==1);
    init(&f,&s); f.flags[0]=1; f.sleep_ok=0;
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(f.sleeps==1 && f.reads==3);
    init(&f,&s); f.flags[2]=1; f.write_ok=0;
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(!f.sleeps && f.writes==1);
    init(&f,&s); f.flags[0]=1;
    for (unsigned i=0;i<3;++i)
        assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_PENDING);
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(f.reads==9 && f.sleeps==3); /* stopped clock, if reentered */
    init(&f,&s); f.tick=10;
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(!f.reads && !f.sleeps);
    init(&f,&s);
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_READY);
    f.flags[0]=1;
    assert(tt_cancel_task_step(&s,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(!f.sleeps);
    init(&f,&s); struct tt_cancel_task_ops bad=ops; bad.sleep=0;
    assert(tt_cancel_task_step(&s,&bad,&f)==TT_CANCEL_TASK_FAILED);
    assert(!f.enters && !f.reads);
    assert(tt_cancel_task_step(0,&ops,&f)==TT_CANCEL_TASK_FAILED);
    assert(tt_cancel_task_step(&s,0,&f)==TT_CANCEL_TASK_FAILED);
    return 0;
}
