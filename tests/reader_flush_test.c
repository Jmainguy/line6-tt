#include <assert.h>
#include "tt-reader-flush.h"
struct fixture { uint32_t flags[3],now,bit; unsigned reads,writes; int write_ok; };
static uint32_t read32(void *p,uintptr_t address) {
    struct fixture *f=p; unsigned index=f->reads++%3;
    const uintptr_t addresses[]={0x400061b4,0x400061b8,0x400061b0};
    assert(address==addresses[index]); return f->flags[index];
}
static int write32(void *p,uintptr_t address,uint32_t value) {
    struct fixture *f=p; assert(address==0x400061b4 && value==f->bit);
    ++f->writes; return f->write_ok;
}
static uint32_t now(void *p) { return ((struct fixture *)p)->now; }
static const struct tt_cancel_io io={read32,write32,now};
int main(void) {
    for(unsigned d=0;d<2;++d) {
        struct fixture f={.bit=1u<<(16*d),.write_ok=1};
        struct tt_flush_state s={.epoch=7,.timeout=10,.remaining=20,.direction=d};
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_PENDING);
        assert(f.writes==1 && !f.reads && s.issued); /* initially quiet still commands flush */
        f.flags[0]=f.bit;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_PENDING);
        assert(f.writes==1 && f.reads==3);
        f.flags[0]=0; f.flags[1]=f.bit;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_PENDING);
        assert(f.writes==2); /* cleared flush with active endpoint must retry */
        f.flags[1]=0; f.flags[2]=f.bit;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_PENDING);
        f.flags[2]=0;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_DONE);
        f.flags[1]=f.bit;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_FAILED);
        unsigned writes=f.writes,reads=f.reads;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_FAILED);
        assert(f.writes==writes && f.reads==reads);
        s=(struct tt_flush_state){.epoch=7,.timeout=10,.remaining=2,.direction=d};
        f.now=10;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_FAILED);
        assert(f.writes==writes && f.reads==reads);
        s=(struct tt_flush_state){.epoch=7,.timeout=10,.remaining=2,.direction=d};
        f.now=0; f.write_ok=0;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_FAILED && !s.issued);
        s=(struct tt_flush_state){.epoch=7,.timeout=10,.remaining=2,.direction=d};
        writes=f.writes;
        assert(tt_flush_step(&s,d,8,&io,&f)==TT_FLUSH_FAILED && f.writes==writes);
        s=(struct tt_flush_state){.epoch=7,.timeout=10,.remaining=1,.direction=d};
        f.write_ok=1;
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_PENDING);
        assert(tt_flush_step(&s,d,7,&io,&f)==TT_FLUSH_FAILED);
        s=(struct tt_flush_state){.epoch=7,.timeout=10,.remaining=2,.direction=d};
        writes=f.writes; reads=f.reads;
        assert(tt_flush_step(&s,1-d,7,&io,&f)==TT_FLUSH_FAILED);
        assert(writes==f.writes && reads==f.reads);
    }
    assert(tt_flush_step(0,0,7,&io,0)==TT_FLUSH_FAILED);
    return 0;
}
