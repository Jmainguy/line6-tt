#include <assert.h>
#include <string.h>
#include "tt-reader-dispatch.h"
static unsigned calls,last;
static int result=1;
static int open_call(const uint8_t *p,uint32_t n) { assert(p&&n==16); ++calls;last=0;return result; }
static int status_call(uint8_t *p) { assert(p);++calls;last=1;return result; }
static int prepare_call(const uint8_t *p,uint32_t n,uint32_t *id) { assert(p&&n==32&&id);++calls;last=2;*id=0x80000001;return result; }
static int receipt_call(uint8_t *p) { assert(p);++calls;last=3;return result; }
static int execute_call(const uint8_t *p,uint32_t n) { assert(p&&n==24);++calls;last=4;return result; }
static int result_call(uint8_t *p) { assert(p);++calls;last=5;return result; }
int main(void) {
    struct tt_reader_backend backend={open_call,status_call,prepare_call,receipt_call,execute_call,result_call};
    uint8_t data[64]; memset(data,0xa5,sizeof data);
    uint16_t actual=99;
    const unsigned lengths[]={16,24,32,36,24,36};
    for(unsigned op=0;op<6;++op) {
        unsigned in=op==1||op==3||op==5, n=lengths[op], phase=in?1:2;
        uint32_t setup0=((0x30+op)<<16)|0x6900|(in?0xc0:0x40), setup1=n<<16;
        result=op==4?16:1;
        unsigned before=calls;
        if(!in) {
            assert(tt_reader_dispatch(&backend,setup0,setup1,1,NULL,0,0,&actual)==1);
            assert(calls==before&&actual==0);
        }
        assert(tt_reader_dispatch(&backend,setup0,setup1,phase,data,in?0:n,64,&actual)==1);
        assert(calls==before+1&&last==op&&actual==(in?n:0));
        before=calls;
        for(unsigned capacity=0;capacity<n;++capacity)
            assert(tt_reader_dispatch(&backend,setup0,setup1,phase,data,in?0:n,capacity,&actual)==-1);
        for(unsigned received=0;received<=40;++received) if(received!=(in?0:n))
            assert(tt_reader_dispatch(&backend,setup0,setup1,phase,data,received,64,&actual)==-1);
        for(unsigned bit=0;bit<32;++bit)
            assert(tt_reader_dispatch(&backend,setup0,setup1^(1u<<bit),phase,data,in?0:n,64,&actual)==-1);
        for(unsigned bit=0;bit<8;++bit)
            assert(tt_reader_dispatch(&backend,setup0^(1u<<bit),setup1,phase,data,in?0:n,64,&actual)==-1);
        assert(tt_reader_dispatch(NULL,setup0,setup1,phase,data,in?0:n,64,&actual)==-1);
        assert(tt_reader_dispatch(&backend,setup0,setup1,phase,data,in?0:n,64,NULL)==-1);
        struct tt_reader_backend missing={0};
        assert(tt_reader_dispatch(&missing,setup0,setup1,phase,data,in?0:n,64,&actual)==-1);
        assert(tt_reader_dispatch(&backend,setup0,setup1,3,data,in?0:n,64,&actual)==-1);
        assert(tt_reader_dispatch(&backend,setup0,setup1,phase,NULL,in?0:n,64,&actual)==-1);
        assert(calls==before&&actual==0);
        result=-1;
        assert(tt_reader_dispatch(&backend,setup0,setup1,phase,data,in?0:n,64,&actual)==-1);
        assert(actual==0);
    }
    result=0;
    assert(tt_reader_dispatch(&backend,0x346940,24u<<16,2,data,24,64,&actual)==1);
    unsigned before=calls;
    actual=99;
    assert(tt_reader_dispatch(&backend,0x2969c0,36u<<16,1,data,0,64,&actual)==0);
    assert(tt_reader_dispatch(&backend,0x3068c0,16u<<16,1,data,0,64,&actual)==0);
    assert(calls==before&&actual==99);
    for(unsigned i=0;i<64;++i) assert(data[i]==0xa5);
    return 0;
}
