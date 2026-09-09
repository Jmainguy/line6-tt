#include <assert.h>
#include <string.h>
#include "tt-reader-owned-flush.h"
_Static_assert(sizeof(struct tt_owned_flush)==36,"owned flush state size");
struct fixture { unsigned reads,writes,clocks; uint32_t bit; };
static uint32_t read32(void *p,uintptr_t address) {
    struct fixture *f=p;
    assert(address==0x400061b4 || address==0x400061b8 || address==0x400061b0);
    ++f->reads; return 0;
}
static int write32(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p; assert(address==0x400061b4 && value==f->bit);
    ++f->writes; return 1;
}
static uint32_t now(void *p) { ++((struct fixture *)p)->clocks; return 0; }
static const struct tt_cancel_io io={read32,write32,now};
int main(void) {
    for(unsigned d=0;d<2;++d) {
        struct fixture f={.bit=1u<<(16*d)};
        struct tt_submission_state sub={0};
        struct tt_submission_token owner,replacement;
        assert(tt_submission_reserve(&sub,d,7,1,&owner));
        assert(tt_submission_arm(&sub,d,owner,7));
        struct tt_owned_flush attempt={0};
        assert(tt_owned_flush_begin(&attempt,&sub,d,owner,8,0,10,5));
        struct tt_owned_flush saved=attempt;
        assert(!tt_owned_flush_begin(&attempt,&sub,d,owner,8,0,100,500));
        assert(!memcmp(&attempt,&saved,sizeof attempt));
        /* Attempt epoch is current bus lifetime, owner epoch is old transfer. */
        assert(tt_owned_flush_step(&attempt,&sub,8,&io,&f)==TT_FLUSH_PENDING);
        assert(f.writes==1 && !f.reads);
        assert(tt_owned_flush_step(&attempt,&sub,8,&io,&f)==TT_FLUSH_DONE);
        assert(sub.slot[d].phase==TT_SUBMISSION_ARMED); /* no implicit release */
        /* Fixture supplies separate release evidence; the wrapper does not. */
        assert(tt_submission_release(&sub,d,owner,1));
        assert(tt_submission_reserve(&sub,d,7,1,&replacement));
        assert(replacement.serial!=owner.serial && replacement.epoch==owner.epoch);
        unsigned reads=f.reads,writes=f.writes,clocks=f.clocks;
        assert(tt_owned_flush_step(&attempt,&sub,8,&io,&f)==TT_FLUSH_FAILED);
        assert(f.reads==reads && f.writes==writes && f.clocks==clocks);
        assert(sub.slot[d].token.serial==replacement.serial);
        attempt=(struct tt_owned_flush){.flush={.epoch=8,.timeout=10,.remaining=5,.direction=d},.owner=replacement};
        assert(tt_owned_flush_step(&attempt,&sub,9,&io,&f)==TT_FLUSH_FAILED);
        assert(f.reads==reads && f.writes==writes && f.clocks==clocks);
        attempt=(struct tt_owned_flush){.flush={.epoch=8,.timeout=10,.remaining=5,.direction=1-d},.owner=replacement};
        assert(tt_owned_flush_step(&attempt,&sub,8,&io,&f)==TT_FLUSH_FAILED);
        assert(f.reads==reads && f.writes==writes && f.clocks==clocks);
    }
    for(unsigned d=0;d<2;++d) {
        struct tt_submission_state sub={0};
        struct tt_submission_token token,replacement;
        struct tt_owned_flush s={0},zero={0};
        assert(tt_submission_reserve(&sub,d,7,1,&token));
        const uint32_t bad_epochs[]={0,1,6,UINT32_MAX};
        for(unsigned i=0;i<4;++i)
            assert(!tt_owned_flush_begin(&s,&sub,d,token,bad_epochs[i],0,1,1));
        const uint32_t bad_timeouts[]={0,0x80000000u,UINT32_MAX};
        for(unsigned i=0;i<3;++i)
            assert(!tt_owned_flush_begin(&s,&sub,d,token,7,0,bad_timeouts[i],1));
        assert(!tt_owned_flush_begin(&s,&sub,d,token,7,0,1,0));
        assert(!tt_owned_flush_begin(&s,&sub,2,token,7,0,1,1));
        assert(!tt_owned_flush_begin(&s,&sub,1-d,token,7,0,1,1));
        assert(!memcmp(&s,&zero,sizeof s));
        assert(tt_submission_release(&sub,d,token,1));
        assert(tt_submission_reserve(&sub,d,7,1,&replacement));
        assert(!tt_owned_flush_begin(&s,&sub,d,token,7,0,1,1));
        assert(!memcmp(&s,&zero,sizeof s));
        /* Wraparound tick origins and largest valid duration remain accepted;
         * actual expiry is enforced by the existing unsigned-delta step. */
        assert(tt_owned_flush_begin(&s,&sub,d,replacement,8,UINT32_MAX,0x7fffffffu,1));
        assert(s.owner.serial==replacement.serial && s.flush.started==UINT32_MAX);
        s.flush.result=TT_FLUSH_FAILED;
        struct tt_owned_flush failed=s;
        assert(!tt_owned_flush_begin(&s,&sub,d,replacement,9,0,10,10));
        assert(!memcmp(&s,&failed,sizeof s));
    }
    assert(!tt_owned_flush_begin(0,0,0,(struct tt_submission_token){0},7,0,1,1));
    assert(tt_owned_flush_step(0,0,8,0,0)==TT_FLUSH_FAILED);
    return 0;
}
