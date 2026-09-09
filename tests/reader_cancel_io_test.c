#include <assert.h>
#include "tt-reader-cancel-io.h"
struct fixture { uint32_t regs[3],times[2]; unsigned reads,writes,ticks; int write_ok; };
static uint32_t now(void *p) {
    struct fixture *f=p; assert(f->ticks<2); return f->times[f->ticks++];
}
static uint32_t read32(void *p,uintptr_t addr) {
    struct fixture *f=p;
    assert(f->ticks==1 && f->reads<3);
    assert(addr==0x400061b0u+4*f->reads);
    return f->regs[f->reads++];
}
static int write32(void *p,uintptr_t addr,uint32_t value) {
    struct fixture *f=p;
    assert(f->ticks==2 && f->reads==3 && !f->writes);
    assert(addr==0x400061b4u && value==1);
    ++f->writes;return f->write_ok;
}
static const struct tt_cancel_io io={read32,write32,now};
int main(void) {
    struct tt_reader_cancel_timed s;
    for(unsigned bits=0;bits<8;++bits) {
        tt_cancel_begin_timed(&s,7,4,100,20);
        /* Other endpoints' bits must neither block nor be written. */
        struct fixture f={{0xfffeu|(bits&1),0xfffeu|((bits>>1)&1),0xfffeu|((bits>>2)&1)},
                          {101,102},0,0,0,1};
        enum tt_cancel_action expected=(bits&3)?TT_CANCEL_WAIT:bits?TT_CANCEL_FLUSH:TT_CANCEL_READY;
        assert(tt_cancel_io_step(&s,7,&io,&f)==expected);
        assert(f.reads==3 && f.ticks==2 && f.writes==(expected==TT_CANCEL_FLUSH));
    }
    /* Expiration during status sampling suppresses an otherwise-needed write. */
    for(unsigned pass=0;pass<2;++pass) {
        tt_cancel_begin_timed(&s,7,4,100,20);
        struct fixture f={{0,0,1},{pass?120:119,120},0,0,0,1};
        assert(tt_cancel_io_step(&s,7,&io,&f)==TT_CANCEL_FAILED);
        assert(f.writes==0 && f.reads==(pass?0:3));
    }
    tt_cancel_begin_timed(&s,7,4,100,20);
    struct fixture fail={{0,0,1},{101,102},0,0,0,0};
    assert(tt_cancel_io_step(&s,7,&io,&fail)==TT_CANCEL_FAILED && fail.writes==1);
    fail=(struct fixture){{0},{101,102},0,0,0,1};
    assert(tt_cancel_io_step(&s,7,&io,&fail)==TT_CANCEL_FAILED && !fail.ticks);
    for(unsigned generation=0;generation<9;++generation) if(generation!=7) {
        tt_cancel_begin_timed(&s,7,4,100,20);
        struct fixture f={{0},{101,102},0,0,0,1};
        assert(tt_cancel_io_step(&s,generation,&io,&f)==TT_CANCEL_FAILED);
        assert(!f.reads && !f.writes && !f.ticks);
    }
    /* Stalled clock still reaches the observation budget; READY is rechecked. */
    tt_cancel_begin_timed(&s,7,2,100,20);
    for(unsigned n=0;n<3;++n) {
        struct fixture f={{1,0,1},{101,101},0,0,0,1};
        assert(tt_cancel_io_step(&s,7,&io,&f)==(n<2?TT_CANCEL_WAIT:TT_CANCEL_FAILED));
        assert(!f.writes && f.reads==(n<2?3:0));
    }
    tt_cancel_begin_timed(&s,7,1,100,20);
    struct fixture idle={{0},{101,102},0,0,0,1};
    assert(tt_cancel_io_step(&s,7,&io,&idle)==TT_CANCEL_READY);
    struct fixture active={{0,0,1},{103,104},0,0,0,1};
    assert(tt_cancel_io_step(&s,7,&io,&active)==TT_CANCEL_FAILED && !active.writes);
    tt_cancel_begin_timed(&s,7,4,UINT32_MAX-2,10);
    const unsigned stages[4][3]={{1,0,1},{0,0,1},{0,1,1},{0,0,0}};
    const enum tt_cancel_action actions[4]={TT_CANCEL_WAIT,TT_CANCEL_FLUSH,TT_CANCEL_WAIT,TT_CANCEL_READY};
    for(unsigned i=0;i<4;++i) {
        struct fixture f={{stages[i][0],stages[i][1],stages[i][2]},
                          {UINT32_MAX-1+i,UINT32_MAX-1+i},0,0,0,1};
        assert(tt_cancel_io_step(&s,7,&io,&f)==actions[i]);
        assert(f.writes==(i==1));
    }
    assert(tt_cancel_io_step(0,7,&io,0)==TT_CANCEL_FAILED);
    tt_cancel_begin_timed(&s,7,1,0,20);
    assert(tt_cancel_io_step(&s,7,0,0)==TT_CANCEL_FAILED);
}
