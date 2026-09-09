#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-prime-observer.h"
struct fixture { uint32_t values[5],tick,after; unsigned reads,clocks; };
static uint32_t rd(void *p,uintptr_t address) {
    struct fixture *f=p;
    const uintptr_t expected[5]={0x400061ac,0x400061b0,0x400061b8,0x400061bc,0x400061ac};
    assert(f->reads<5 && address==expected[f->reads]);
    return f->values[f->reads++];
}
static uint32_t now(void *p) {
    struct fixture *f=p; return f->clocks++ ? f->after : f->tick;
}
static const struct tt_cancel_io io={rd,0,now};
static struct tt_submission_state armed(void) {
    struct tt_submission_state s={0}; struct tt_submission_token t;
    assert(tt_submission_reserve(&s,1,9,1,&t));
    assert(tt_submission_arm(&s,1,t,9)); return s;
}
int main(void) {
    /* Every combination of observed EP0 bits; unrelated bits do not matter. */
    for (unsigned bits=0;bits<32;++bits) for(unsigned noise=0;noise<2;++noise) {
        struct tt_submission_state sub=armed(), before=sub;
        struct tt_metadata_prime_observer s={0};
        assert(tt_metadata_prime_observer_begin(&s,&sub,sub.slot[1].token,100,10,2));
        assert(!tt_metadata_prime_observer_begin(&s,&sub,sub.slot[1].token,100,10,2));
        struct fixture f={.tick=101,.after=101};
        for(unsigned i=0;i<5;++i) {
            uint32_t mask=(i==0 || i==4)?1u:0x10000u;
            f.values[i]=((bits>>i)&1u)?mask:0;
            if(noise) f.values[i]|=~mask;
        }
        enum tt_metadata_prime_result want=TT_META_PRIME_FAILED;
        if(bits&17) want=TT_META_PRIME_CANCEL;
        else if(bits&2) want=TT_META_PRIME_WAIT;
        else if(bits&8) want=TT_META_PRIME_COMPLETION;
        else if(bits&4) want=TT_META_PRIME_ACTIVE;
        assert(tt_metadata_prime_observer_step(&s,&sub,9,&io,&f)==want);
        assert(f.reads==((bits&1)?1u:5u));
        assert(!memcmp(&sub,&before,sizeof sub));
        if(want!=TT_META_PRIME_WAIT) {
            unsigned count=f.reads;
            assert(tt_metadata_prime_observer_step(&s,&sub,10,&io,&f)==want);
            assert(f.reads==count); /* terminal results are historical only */
        }
    }
    for(unsigned fault=0;fault<9;++fault) {
        struct tt_submission_state sub=armed();
        struct tt_metadata_prime_observer s={0};
        assert(tt_metadata_prime_observer_begin(&s,&sub,sub.slot[1].token,0xfffffffc,8,2));
        struct fixture f={.values={0,0x10000,0,0,0},.tick=0,.after=0};
        uint32_t epoch=9;
        if(fault==0) f.tick=4; /* wraparound deadline reached */
        if(fault==1) f.after=4; /* deadline expires during reads */
        if(fault==2) s.remaining=1; /* final busy sample exhausts budget */
        if(fault==3) epoch=10;
        if(fault==4) ++s.owner.serial;
        if(fault==5) sub.slot[1].phase=TT_SUBMISSION_DONE;
        if(fault==6) s.timeout=0;
        if(fault==7) s.remaining=0;
        struct tt_submission_state before=sub;
        enum tt_metadata_prime_result r=tt_metadata_prime_observer_step(&s,&sub,epoch,
            fault==8?0:&io,&f);
        assert(r==(fault==3?TT_META_PRIME_CANCEL:TT_META_PRIME_FAILED));
        assert(!memcmp(&sub,&before,sizeof sub));
        assert(f.reads<=5);
    }
    /* Valid PRIME transition across separate bounded steps, same owner. */
    struct tt_submission_state sub=armed(); struct tt_metadata_prime_observer s={0};
    assert(tt_metadata_prime_observer_begin(&s,&sub,sub.slot[1].token,0,10,2));
    struct fixture f={.values={0,0x10000,0,0,0},.tick=1,.after=1};
    assert(tt_metadata_prime_observer_step(&s,&sub,9,&io,&f)==TT_META_PRIME_WAIT);
    f=(struct fixture){.values={0,0,0x10000,0,0},.tick=2,.after=2};
    assert(tt_metadata_prime_observer_step(&s,&sub,9,&io,&f)==TT_META_PRIME_ACTIVE);
    assert(sub.slot[1].phase==TT_SUBMISSION_ARMED);
    assert(tt_metadata_prime_observer_step(0,&sub,9,&io,&f)==TT_META_PRIME_FAILED);
    return 0;
}
