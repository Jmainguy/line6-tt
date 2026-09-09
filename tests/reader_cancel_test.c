#include <assert.h>
#include "tt-reader-cancel.h"
int main(void) {
    struct tt_reader_cancel s;
    struct tt_reader_cancel_timed timed;
    const uint32_t starts[]={0,1,0x7fffffffu,0xfffffff0u,UINT32_MAX};
    const uint32_t limits[]={1,2,17,0x7fffffffu};
    for(unsigned i=0;i<sizeof(starts)/sizeof(starts[0]);++i)
        for(unsigned j=0;j<sizeof(limits)/sizeof(limits[0]);++j) {
            uint32_t start=starts[i], limit=limits[j];
            tt_cancel_begin_timed(&timed,7,10,start,limit);
            assert(tt_cancel_step_timed(&timed,7,start+limit-1,0,0,0)==TT_CANCEL_READY);
            assert(tt_cancel_step_timed(&timed,7,start+limit,0,0,0)==TT_CANCEL_FAILED);
            /* Failure remains sticky even if a later tick wraps to start. */
            assert(tt_cancel_step_timed(&timed,7,start,0,0,0)==TT_CANCEL_FAILED);
            for(unsigned bits=0;bits<8;++bits) {
                tt_cancel_begin_timed(&timed,7,10,start,limit);
                assert(tt_cancel_step_timed(&timed,7,start+limit,
                    bits&1,(bits>>1)&1,(bits>>2)&1)==TT_CANCEL_FAILED);
            }
        }
    const uint32_t invalid[]={0,0x80000000u,UINT32_MAX};
    for(unsigned i=0;i<3;++i) {
        tt_cancel_begin_timed(&timed,7,10,0,invalid[i]);
        assert(tt_cancel_step_timed(&timed,7,0,0,0,0)==TT_CANCEL_FAILED);
    }
    /* A stopped tick source cannot defeat the observation-count bound. */
    tt_cancel_begin_timed(&timed,7,2,100,10);
    assert(tt_cancel_step_timed(&timed,7,100,1,0,0)==TT_CANCEL_WAIT);
    assert(tt_cancel_step_timed(&timed,7,100,1,0,0)==TT_CANCEL_WAIT);
    assert(tt_cancel_step_timed(&timed,7,100,0,0,0)==TT_CANCEL_FAILED);
    /* Enumerate all three hardware flags: ready only for all-clear. */
    for (unsigned bits=0;bits<8;++bits) {
        tt_cancel_begin(&s,7,2);
        enum tt_cancel_action a=tt_cancel_step(&s,7,bits&1,(bits>>1)&1,(bits>>2)&1);
        assert(a==((bits&3)?TT_CANCEL_WAIT:bits?TT_CANCEL_FLUSH:TT_CANCEL_READY));
    }
    tt_cancel_begin(&s,7,4);
    assert(tt_cancel_step(&s,7,1,0,1)==TT_CANCEL_WAIT);
    assert(tt_cancel_step(&s,7,0,0,1)==TT_CANCEL_FLUSH);
    assert(tt_cancel_step(&s,7,0,1,1)==TT_CANCEL_WAIT);
    assert(tt_cancel_step(&s,7,0,0,0)==TT_CANCEL_READY);
    assert(tt_cancel_step(&s,8,0,0,0)==TT_CANCEL_FAILED);
    for(unsigned bits=1;bits<8;++bits) {
        tt_cancel_begin(&s,7,1);
        assert(tt_cancel_step(&s,7,0,0,0)==TT_CANCEL_READY);
        assert(tt_cancel_step(&s,7,bits&1,(bits>>1)&1,(bits>>2)&1)==TT_CANCEL_FAILED);
    }
    /* Permanent prime, flush, or active state always exhausts the budget. */
    for(unsigned bits=1;bits<8;++bits) {
        tt_cancel_begin(&s,7,3);
        for(unsigned i=0;i<3;++i)
            assert(tt_cancel_step(&s,7,bits&1,(bits>>1)&1,(bits>>2)&1)!=TT_CANCEL_READY);
        assert(tt_cancel_step(&s,7,0,0,0)==TT_CANCEL_FAILED);
        assert(tt_cancel_step(&s,7,0,0,0)==TT_CANCEL_FAILED);
    }
    for(unsigned bits=0;bits<8;++bits) {
        tt_cancel_begin(&s,7,3);
        assert(tt_cancel_step(&s,8,bits&1,(bits>>1)&1,(bits>>2)&1)==TT_CANCEL_FAILED);
    }
    tt_cancel_begin(&s,7,0);
    assert(tt_cancel_step(&s,7,0,0,0)==TT_CANCEL_FAILED);
    for(unsigned bad=0;bad<3;++bad) {
        tt_cancel_begin(&s,7,3);
        assert(tt_cancel_step(&s,7,bad==0?2:0,bad==1?2:0,bad==2?2:0)==TT_CANCEL_FAILED);
    }
}
