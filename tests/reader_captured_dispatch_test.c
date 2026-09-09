#include <assert.h>
#include <string.h>
#include "tt-reader-captured-dispatch.h"
static unsigned calls;
static int open_call(const uint8_t *p,uint32_t n) {
    assert(p&&n==16); ++calls; return 1;
}
int main(void) {
    struct tt_reader_backend backend={.open=open_call};
    struct tt_setup_epoch epoch={1};
    struct tt_setup_capture capture={0};
    uint8_t data[16]; memset(data,0xa5,sizeof data);
    uint16_t actual=99;
    uint32_t s0=0x306940,s1=16u<<16;
    assert(tt_setup_capture_commit(&capture,&epoch,1,s0,s1,8,0,0));
    assert(tt_reader_dispatch_captured(&backend,&capture,&epoch,0,s0,s1,1,NULL,0,0,&actual)==1);
    assert(calls==0);
    assert(tt_reader_dispatch_captured(&backend,&capture,&epoch,0,s0,s1,2,data,16,16,&actual)==1);
    assert(calls==1);
    for(unsigned bit=0;bit<32;++bit) {
        struct tt_setup_capture bad=capture;
        bad.setup0^=1u<<bit;
        assert(tt_reader_dispatch_captured(&backend,&bad,&epoch,0,s0,s1,2,data,16,16,&actual)==-1);
        bad=capture; bad.setup1^=1u<<bit;
        assert(tt_reader_dispatch_captured(&backend,&bad,&epoch,0,s0,s1,2,data,16,16,&actual)==-1);
    }
    assert(tt_reader_dispatch_captured(&backend,&capture,&epoch,1,s0,s1,2,data,16,16,&actual)==-1);
    tt_setup_observe(&epoch); /* SETUP replacement or bus reset */
    assert(tt_reader_dispatch_captured(&backend,&capture,&epoch,0,s0,s1,2,data,16,16,&actual)==-1);
    assert(calls==1 && actual==0);
    /* Failed capture must destroy previous authority, not leave it usable. */
    for(unsigned copied=0;copied<10;++copied) if(copied!=8) {
        assert(tt_setup_capture_commit(&capture,&epoch,2,s0,s1,8,0,0));
        assert(!tt_setup_capture_commit(&capture,&epoch,2,s0,s1,copied,0,0));
        assert(capture.generation==0 && capture.setup0==0 && capture.setup1==0);
    }
    for(unsigned flags=1;flags<4;++flags) {
        assert(!tt_setup_capture_commit(&capture,&epoch,2,s0,s1,8,flags&1,flags>>1));
        assert(!capture.generation);
    }
    assert(!tt_setup_capture_commit(&capture,&epoch,1,s0,s1,8,0,0));
    assert(!tt_setup_capture_commit(&capture,NULL,2,s0,s1,8,0,0));
    assert(!tt_setup_capture_commit(NULL,&epoch,2,s0,s1,8,0,0));
    assert(tt_reader_dispatch_captured(&backend,NULL,&epoch,0,s0,s1,2,data,16,16,&actual)==-1);
    assert(tt_reader_dispatch_captured(&backend,&capture,NULL,0,s0,s1,2,data,16,16,NULL)==-1);
    actual=99;
    assert(tt_reader_dispatch_captured(NULL,NULL,NULL,1,0,0,0,NULL,0,0,&actual)==0);
    assert(actual==99 && calls==1);
    for(unsigned i=0;i<sizeof data;++i) assert(data[i]==0xa5);
}
