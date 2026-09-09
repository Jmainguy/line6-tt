#include <assert.h>
#include <string.h>
#include "../firmware/tt-metadata-takeover.h"
struct model {uint32_t now,flush,active,prime;unsigned writes;};
static uint32_t read32(void *p,uintptr_t a) {
    struct model *m=p;
    switch(a){case 0x400061b4:return m->flush;case 0x400061b8:return m->active;
        case 0x400061b0:return m->prime;default:assert(0);return 0;}
}
static int write32(void *p,uintptr_t a,uint32_t v) {
    struct model *m=p;assert(a==0x400061b4 && (v==1 || v==0x10000));
    ++m->writes;return 1;
}
static uint32_t now(void *p){return ((struct model *)p)->now;}
int main(void) {
    const struct tt_cancel_io io={read32,write32,now};
    for(unsigned fault=0;fault<6;++fault) {
        struct tt_metadata_takeover s={0};struct tt_submission_state sub={0};
        struct model m={.now=100};
        assert(tt_takeover_begin(&s,&sub,9,100,10,4,1));
        assert(!tt_takeover_begin(&s,&sub,9,100,10,4,1));
        assert(tt_takeover_step(&s,9,&io,&m)==TT_TAKEOVER_FLUSH);
        assert(m.writes==2);
        if(fault==1)m.now=110;
        if(fault==2)m.prime=1;
        if(fault==3)m.flush=0x10000;
        if(fault==4)m.active=0x10001;
        unsigned result=tt_takeover_step(&s,fault==5?10:9,&io,&m);
        if(!fault) {
            assert(result==TT_TAKEOVER_DRAIN && s.phase!=0);
            assert(!memcmp(&sub,&(struct tt_submission_state){0},sizeof sub));
        } else {
            for(unsigned i=0;i<5 && result!=TT_TAKEOVER_FAILED;++i)
                result=tt_takeover_step(&s,9,&io,&m);
            assert(result==TT_TAKEOVER_FAILED && s.phase!=0);
            unsigned writes=m.writes;
            assert(tt_takeover_step(&s,9,&io,&m)==TT_TAKEOVER_FAILED);
            assert(m.writes==writes);
        }
    }
    for(int proof=0;proof<=2;proof+=2) {
        struct tt_metadata_takeover s={0};struct tt_submission_state sub={0};
        assert(!tt_takeover_begin(&s,&sub,9,100,10,4,proof));
        assert(s.phase==0);
    }
    /* Do not hide OUT reactivation while waiting for IN. */
    {
        struct tt_metadata_takeover s={0};struct tt_submission_state sub={0};
        struct model m={.now=0xfffffffcu,.prime=0x10000};
        assert(tt_takeover_begin(&s,&sub,9,m.now,10,5,1));
        assert(tt_takeover_step(&s,9,&io,&m)==TT_TAKEOVER_FLUSH);
        m.now=1;
        assert(tt_takeover_step(&s,9,&io,&m)==TT_TAKEOVER_FLUSH);
        assert(s.flush[0].result==TT_FLUSH_DONE);
        m.prime=0;m.active=1;
        assert(tt_takeover_step(&s,9,&io,&m)==TT_TAKEOVER_FAILED);
        assert(s.phase!=TT_TAKEOVER_IDLE);
    }
    /* A custom owner must use its own cancellation path, not be adopted as
     * an untracked stock transfer. Rejected initialization changes no lease. */
    for(unsigned d=0;d<2;++d) {
        struct tt_metadata_takeover s={0};struct tt_submission_state sub={0};
        struct tt_submission_token token;
        assert(tt_submission_reserve(&sub,d,9,1,&token));
        assert(!tt_takeover_begin(&s,&sub,9,100,10,4,1));
        assert(!memcmp(&s,&(struct tt_metadata_takeover){0},sizeof s));
    }
    return 0;
}
