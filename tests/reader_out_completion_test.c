#include <assert.h>
#include "tt-reader-out-completion.h"
int main(void) {
    const uint32_t sizes[]={16,24,32};
    for(unsigned n=0;n<3;++n) {
        uint32_t required=sizes[n], received=99;
        struct tt_out_observation good={required,0x8000,0,0,0,0};
        assert(tt_reader_out_received(required,&good,&good,&received));
        assert(received==required);
        for(unsigned side=0;side<2;++side) {
            for(unsigned bit=0;bit<32;++bit) {
                struct tt_out_observation bad=good;
                bad.token^=1u<<bit;
                received=99;
                assert(!tt_reader_out_received(required,side?&good:&bad,side?&bad:&good,&received));
                assert(received==99);
            }
            for(unsigned bytes=0;bytes<=64;++bytes) if(bytes!=required) {
                struct tt_out_observation bad=good;
                bad.programmed=bytes;
                assert(!tt_reader_out_received(required,side?&good:&bad,side?&bad:&good,&received));
            }
            for(unsigned flags=1;flags<16;++flags) {
                struct tt_out_observation bad=good;
                bad.prime=flags&1;bad.flush=flags&2;
                bad.active=flags&4;bad.pending_setup=flags&8;
                assert(!tt_reader_out_received(required,side?&good:&bad,side?&bad:&good,&received));
            }
            for(unsigned residual=1;residual<=required;++residual) {
                struct tt_out_observation short_packet=good;
                short_packet.token|=residual<<16;
                assert(!tt_reader_out_received(required,side?&good:&short_packet,
                                                side?&short_packet:&good,&received));
            }
        }
        assert(!tt_reader_out_received(required,0,&good,&received));
        assert(!tt_reader_out_received(required,&good,0,&received));
        assert(!tt_reader_out_received(required,&good,&good,0));
    }
    for(unsigned required=0;required<=64;++required)
        if(required!=16&&required!=24&&required!=32) {
            uint32_t received=99;
            struct tt_out_observation good={required,0x8000,0,0,0,0};
            assert(!tt_reader_out_received(required,&good,&good,&received));
            assert(received==99);
        }
}
