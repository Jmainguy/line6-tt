#include <assert.h>
#include <string.h>
#include "tt-reader-out-snapshot.h"
struct fixture { struct tt_out_sample samples[2]; unsigned calls,fail_call; };
static int sample(void *ctx,struct tt_out_sample *out) {
    struct fixture *f=ctx;
    assert(f->calls<2);
    *out=f->samples[f->calls++];
    return f->calls!=f->fail_call;
}
static void zero(const uint8_t *out) {
    for(unsigned i=0;i<32;++i) assert(out[i]==0);
}
int main(void) {
    uint8_t source[32],out[32];
    for(unsigned i=0;i<32;++i) source[i]=(uint8_t)(i+1);
    const unsigned lengths[]={16,24,32};
    for(unsigned n=0;n<3;++n) {
        unsigned length=lengths[n];
        struct tt_out_sample good={{length,0x8000,0,0,0,0},7,0x20001000,(uintptr_t)source};
        struct fixture f={{good,good},0,0};
        assert(tt_reader_out_snapshot(length,7,good.descriptor,source,sample,&f,out));
        assert(f.calls==2 && !memcmp(source,out,length));
        for(unsigned i=length;i<32;++i) assert(out[i]==0);
        /* Later DMA-buffer changes cannot modify the successful private copy. */
        source[0]=99;assert(out[0]==1);source[0]=1;
        for(unsigned side=0;side<2;++side) for(unsigned fault=0;fault<9;++fault) {
            f=(struct fixture){{good,good},0,0};
            struct tt_out_sample *s=&f.samples[side];
            switch(fault) {
            case 0: ++s->generation;break;
            case 1: ++s->descriptor;break;
            case 2: ++s->buffer;break;
            case 3: --s->completion.programmed;break;
            case 4: s->completion.token|=1u<<16;break;
            case 5: s->completion.prime=1;break;
            case 6: s->completion.flush=1;break;
            case 7: s->completion.active=1;break;
            default:s->completion.pending_setup=1;break;
            }
            memset(out,0xa5,32);
            assert(!tt_reader_out_snapshot(length,7,good.descriptor,source,sample,&f,out));
            assert(f.calls==side+1);zero(out);
        }
        for(unsigned fail=1;fail<=2;++fail) {
            f=(struct fixture){{good,good},0,fail};
            assert(!tt_reader_out_snapshot(length,7,good.descriptor,source,sample,&f,out));
            assert(f.calls==fail);zero(out);
        }
    }
    struct fixture f={0};
    assert(!tt_reader_out_snapshot(33,7,1,source,sample,&f,out));
    assert(!tt_reader_out_snapshot(16,0,1,source,sample,&f,out));
    assert(!tt_reader_out_snapshot(16,UINT32_MAX,1,source,sample,&f,out));
    assert(!tt_reader_out_snapshot(16,7,0,source,sample,&f,out));
    assert(!tt_reader_out_snapshot(16,7,1,0,sample,&f,out));
    assert(!tt_reader_out_snapshot(16,7,1,source,0,&f,out));
    assert(!tt_reader_out_snapshot(16,7,1,source,sample,&f,0));
    assert(f.calls==0);zero(out);
}
