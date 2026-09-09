#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "tt-reader-session-wire.h"
int main(void) {
    const uint32_t tokens[]={1,0x10000,0xfedcba98,UINT32_MAX};
    struct tt_reader_session session={0};
    uint8_t cookie[16]; memset(cookie,0x42,sizeof cookie);
    assert(tt_session_open(&session,cookie));
    const struct tt_reader_session saved=session;
    uint8_t storage[34], *data=storage+1; /* deliberately unaligned */
    for (unsigned t=0;t<4;++t) for(unsigned s=0;s<16;++s) for(unsigned d=0;d<2;++d) {
        assert(fread(data,1,32,stdin)==32);
        struct tt_host_prepare_body out={0};
        assert(tt_session_prepare_decode(&session,data,32,&out));
        assert(out.token==tokens[t] && out.selector==s && out.timeout==(d?0x7fffffffu:1));
    }
    assert(getchar()==EOF);
    struct tt_host_prepare_body sentinel={0x11,0x22,0x33}, out=sentinel;
    for (unsigned length=0;length<=33;++length) if(length!=32) {
        assert(!tt_session_prepare_decode(&session,data,length,&out));
        assert(!memcmp(&out,&sentinel,sizeof out));
    }
    assert(!tt_session_prepare_decode(&session,NULL,32,&out));
    assert(!tt_session_prepare_decode(NULL,data,32,&out));
    assert(!tt_session_prepare_decode(&session,data,32,NULL));
    for(unsigned i=0;i<16;++i) {
        data[i]^=1;
        assert(!tt_session_prepare_decode(&session,data,32,&out));
        assert(!memcmp(&out,&sentinel,sizeof out));
        data[i]^=1;
    }
    assert(!memcmp(&session,&saved,sizeof session));
    const uint32_t phases[]={TT_SESSION_UNBOUND,TT_SESSION_CLOSED,UINT32_MAX};
    for(unsigned i=0;i<3;++i) {
        session.phase=phases[i];
        assert(!tt_session_prepare_decode(&session,data,32,&out));
        assert(!memcmp(&out,&sentinel,sizeof out));
        assert(session.phase==phases[i]);
        assert(!memcmp(session.cookie,cookie,16));
    }
    session=saved;
    const unsigned offsets[]={0,4,8,12};
    const uint32_t bad[]={0,0,16,0x80000000u};
    uint8_t original[32]; memcpy(original,data,32);
    for(unsigned i=0;i<4;++i) {
        memcpy(data,original,32);
        for(unsigned j=0;j<4;++j) data[16+offsets[i]+j]=(uint8_t)(bad[i]>>(j*8));
        assert(!tt_session_prepare_decode(&session,data,32,&out));
        assert(!memcmp(&out,&sentinel,sizeof out));
    }
    assert(!memcmp(&session,&saved,sizeof session));
    return 0;
}
