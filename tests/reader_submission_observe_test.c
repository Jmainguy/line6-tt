#include <assert.h>
#include "tt-reader-submission-observe.h"
struct fixture { uint32_t value[10]; unsigned reads,epochs; int fail; uint32_t after; };
static int read32(void *context,uintptr_t address,uint32_t *value) {
    struct fixture *f=context;
    assert(f->reads<10 && address==0x400061acu+4u*(f->reads%5));
    unsigned i=f->reads++;
    if ((int)i==f->fail) return 0;
    *value=f->value[i]; return 1;
}
static uint32_t epoch(void *context) {
    struct fixture *f=context;
    return f->epochs++?f->after:7;
}
static struct fixture fresh(void) { return (struct fixture){.fail=-1,.after=7}; }
static const struct tt_submission_observe_ops ops={read32,epoch};
int main(void) {
    for(unsigned direction=0;direction<2;++direction) {
        struct fixture f=fresh();
        assert(tt_submission_observe(direction,7,&ops,&f)==TT_SUBMISSION_OBSERVE_QUIET);
        assert(f.reads==10 && f.epochs==2);
        for(unsigned i=0;i<10;++i) {
            f=fresh(); f.value[i]=i%5==0?1u:1u<<(16*direction);
            assert(tt_submission_observe(direction,7,&ops,&f)==TT_SUBMISSION_OBSERVE_BUSY);
            assert(f.reads==10 && f.epochs==2); /* one transient sample retained */
            f=fresh(); f.fail=(int)i;
            assert(tt_submission_observe(direction,7,&ops,&f)==TT_SUBMISSION_OBSERVE_ERROR);
            assert(f.reads==i+1 && f.epochs==1);
        }
        f=fresh(); f.after=8;
        assert(tt_submission_observe(direction,7,&ops,&f)==TT_SUBMISSION_OBSERVE_ERROR);
        assert(f.reads==10 && f.epochs==2);
        f=fresh();
        for(unsigned i=0;i<10;++i) f.value[i]=i%5==0?2u:1u<<(16*(1-direction));
        assert(tt_submission_observe(direction,7,&ops,&f)==TT_SUBMISSION_OBSERVE_QUIET);
        /* QUIET concerns only this endpoint; it says nothing about others. */
    }
    struct fixture f=fresh();
    assert(tt_submission_observe(2,7,&ops,&f)==TT_SUBMISSION_OBSERVE_ERROR);
    assert(tt_submission_observe(0,1,&ops,&f)==TT_SUBMISSION_OBSERVE_ERROR);
    assert(tt_submission_observe(0,UINT32_MAX,&ops,&f)==TT_SUBMISSION_OBSERVE_ERROR);
    assert(tt_submission_observe(0,7,0,&f)==TT_SUBMISSION_OBSERVE_ERROR);
    assert(!f.reads && !f.epochs);
    assert(tt_submission_observe(0,8,&ops,&f)==TT_SUBMISSION_OBSERVE_ERROR);
    assert(!f.reads && f.epochs==1);
    return 0;
}
